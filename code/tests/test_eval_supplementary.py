"""Phase 5.7 supplementary verification layer (HIGH-2, MEDIUM-2).

Fixture: three development rows of runs/p5f-2-d with the retrieval lines of their traces
(`tests/data/p57_supplementary_rows.json`, built by
`analysis/p57_corrections/agent2_evaluator/build_fixture.py`). No model call; no holdout label.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from evaluation import harness as h
from evaluation import supplementary as S
from evaluation.v2 import V2Context

ROOT = Path(__file__).resolve().parents[2]
DS = ROOT / "dataset"
FIX = json.loads((Path(__file__).resolve().parent / "data" / "p57_supplementary_rows.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def data():
    return S.load_data(DS)


@pytest.fixture(scope="module")
def reqs():
    with open(DS / "marketing_requests.csv", encoding="utf-8", newline="") as fh:
        return {r["case_id"]: r for r in csv.DictReader(fh)}


@pytest.fixture(scope="module")
def v2ctx():
    return V2Context(DS, sealed_dir="")


@pytest.fixture(scope="module")
def traces(tmp_path_factory):
    d = tmp_path_factory.mktemp("traces")
    for cid, lines in FIX["traces"].items():
        n = max(i for i, _ in lines)
        body = ["{}"] * n
        for i, obj in lines:
            body[i - 1] = json.dumps(obj, ensure_ascii=False)
        (d / f"{cid}.jsonl").write_text("\n".join(body) + "\n", encoding="utf-8")
    (d / "empty.jsonl").write_text("", encoding="utf-8")
    return d


def _row(cid: str, col: str | None = None, fn=None) -> dict:
    r = dict(FIX["rows"][cid])
    if col:
        v = json.loads(r[col])
        fn(v)
        r[col] = json.dumps(v)
    return r


def _run(data, reqs, traces, cid, row, trace="case"):
    tp = traces / (f"{cid}.jsonl" if trace == "case" else trace)
    return S.verify_case(data, reqs[cid], row, tp, True)


def _bad(res):
    return [x for x in res["claims"] if x["status"] == S.INCORRECT]


# ---- unmutated rows: no incorrect claim, reasons and steps present ----

@pytest.mark.parametrize("cid", ["case_36", "case_41", "case_50"])
def test_real_rows_have_no_incorrect_claim(data, reqs, traces, cid):
    res = _run(data, reqs, traces, cid, _row(cid))
    assert not _bad(res), _bad(res)
    assert res["counts"][S.VERIFIED] > 10
    ev = [x for x in res["claims"] if x["claim"].startswith("evidence ") and x["status"] == S.VERIFIED]
    assert ev and all(x["steps"] and x["steps"][0].startswith("trace line ") for x in ev)
    assert all(x["reason"] for x in res["claims"])


def test_case41_direction_and_arm_values_verified(data, reqs, traces):
    res = _run(data, reqs, traces, "case_41", _row("case_41"))
    st = {x["claim"]: x["status"] for x in res["claims"]}
    assert st["comparisons[0] ab-test_41 direction"] == S.VERIFIED
    assert st["comparisons[0] ab-test_41 arm_02 outcomes 175"] == S.VERIFIED


def test_medium2_case50_flags_control_base_as_warning(data, reqs, traces):
    res = _run(data, reqs, traces, "case_50", _row("case_50"))
    warn = [x for x in res["claims"] if x["reason"].startswith("WARNING")]
    assert warn and all(x["status"] == S.UNVERIFIED for x in warn)
    assert "ad_05" in warn[0]["reason"] and "ad_01" in warn[0]["reason"]
    assert res["verdict"] == "pass_with_unverified"


# ---- the nine HIGH-2 mutations ----

def _reverse(cs):
    a = next(c for c in cs if c["status"] == "analyzed")
    x, y = a["arm_results"][0], a["arm_results"][1]
    for k in ("qualifying_outcomes", "primary", "secondary"):
        x[k], y[k] = y[k], x[k]


def _arm_count(cs):
    next(c for c in cs if c["status"] == "analyzed")["arm_results"][0]["qualifying_outcomes"] = 999999


def _forecast(ms):
    m = next(m for m in ms if m.get("forecasts"))
    next(f for f in m["forecasts"] if f.get("unit") == "count")["value"] = 99999


def _numerator(ms):
    ms[0]["secondary"]["numerator"] += 7


def _drop_test(cs):
    cs[:] = [c for c in cs if c["status"] != "proposed"]


def _drop_timing(cs):
    p = next(c for c in cs if c["status"] == "proposed")
    p.pop("result_date")
    p.pop("delivery_days")


def _bad_date(cs):
    next(c for c in cs if c["status"] == "proposed")["result_date"] = "2026-01-20"


def _invent_copy(rs):
    rs[0]["reference"] = '"Order today and get free same-day delivery on every kit."'


MUTATIONS = [
    ("reverse", "case_41", "comparisons_json", _reverse, "direction"),
    ("invent_copy", "case_50", "creative_recommendations_json", _invent_copy, "creative[0] ad_01 reference"),
    ("arm_count", "case_41", "comparisons_json", _arm_count, "arm_01 outcomes 999999"),
    ("forecast", "case_36", "decision_metrics_json", _forecast, "forecast[0]"),
    ("numerator", "case_50", "decision_metrics_json", _numerator, "metrics[0] ad_01@scope_287 secondary 11/48"),
    ("drop_test", "case_50", "comparisons_json", _drop_test, "requested test present"),
    ("drop_timing", "case_50", "comparisons_json", _drop_timing, "timing fields"),
    ("bad_date", "case_50", "comparisons_json", _bad_date, "result_date"),
    ("empty_trace", "case_50", None, None, "trace"),
]


@pytest.mark.parametrize("name,cid,col,fn,claim", MUTATIONS, ids=[m[0] for m in MUTATIONS])
def test_mutation_is_incorrect(data, reqs, traces, name, cid, col, fn, claim):
    row = _row(cid, col, fn)
    res = _run(data, reqs, traces, cid, row, "empty.jsonl" if name == "empty_trace" else "case")
    assert res["verdict"] == "fail"
    bad = _bad(res)
    assert any(claim in x["claim"] for x in bad), [x["claim"] for x in bad]
    assert all(x["reason"] for x in bad)


@pytest.mark.parametrize("name,cid,col,fn,claim", MUTATIONS, ids=[m[0] for m in MUTATIONS])
def test_frozen_harness_21_still_passes_the_mutation(reqs, v2ctx, name, cid, col, fn, claim):
    """Documents HIGH-2: the frozen harness 2.1 verdict is unchanged; the gap is covered by the supplementary layer."""
    view = h.DatasetView(DS)
    ev = h.evaluate_case(view, reqs[cid], _row(cid, col, fn), requests_by_id=reqs,
                         trace_ids=set() if name == "empty_trace" else None, run_dir_given=False,
                         harness_version="2.1", v2ctx=v2ctx)
    assert ev.verdict in ("pass", "pass_with_warnings")


# ---- unit checks ----

def test_sums_pick_one_snapshot_per_delivery():
    assert S._sums([{1, 2}, {10}], False) == {11, 12}
    assert S._sums([{1}, {10}], True) == {0, 1, 10, 11}
    assert S._sums([{(1, 5)}, {(2, 6)}], False) == {(3, 11)}


def test_result_date_not_a_calendar_date(data, reqs, traces):
    def f(cs):
        next(c for c in cs if c["status"] == "proposed")["result_date"] = "2026-02-30"
    bad = _bad(_run(data, reqs, traces, "case_50", _row("case_50", "comparisons_json", f)))
    assert any("not a calendar date" in x["reason"] for x in bad)


def test_rounded_intermediate_is_not_incorrect(data, reqs, traces):
    def f(ms):
        ms[0]["primary"]["value"] = round(ms[0]["primary"]["value"] + 0.01, 2)  # LOW-1 tolerance
    assert not _bad(_run(data, reqs, traces, "case_50", _row("case_50", "decision_metrics_json", f)))


def test_image_description_reference_is_unverified(data, reqs, traces):
    def f(rs):
        rs[1]["reference"] = "dresser image on a white background with a family"
    res = _run(data, reqs, traces, "case_50", _row("case_50", "creative_recommendations_json", f))
    c = next(x for x in res["claims"] if x["claim"].startswith("creative[1]"))
    assert c["status"] == S.UNVERIFIED


def test_labelled_copy_quote_is_verified(data, reqs, traces):
    def f(rs):
        rs[0]["reference"] = "Current copy: 'Check your model and request the free anchoring kit.' Image: a dresser."
    res = _run(data, reqs, traces, "case_50", _row("case_50", "creative_recommendations_json", f))
    c = next(x for x in res["claims"] if x["claim"].startswith("creative[0]"))
    assert c["status"] == S.VERIFIED, c


def test_missing_trace_and_no_run_dir(data, reqs, traces):
    res = S.verify_case(data, reqs["case_50"], _row("case_50"), traces / "nope.jsonl", True)
    assert any(x["claim"] == "trace" and x["status"] == S.INCORRECT for x in res["claims"])
    res = S.verify_case(data, reqs["case_50"], _row("case_50"))
    assert next(x for x in res["claims"] if x["claim"] == "trace")["status"] == S.UNVERIFIED


def test_cli_appends_separate_section(tmp_path, reqs, traces):
    req = tmp_path / "req.csv"
    out = tmp_path / "out.csv"
    with open(req, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(reqs["case_50"].keys()))
        w.writeheader()
        w.writerow(reqs["case_50"])
    with open(out, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(FIX["rows"]["case_50"].keys()))
        w.writeheader()
        w.writerow(FIX["rows"]["case_50"])
    run = tmp_path / "run"
    (run / "traces").mkdir(parents=True)
    (run / "traces" / "case_50.jsonl").write_text((traces / "case_50.jsonl").read_text(encoding="utf-8"), encoding="utf-8")
    md = tmp_path / "evaluation.md"
    md.write_text("# Evaluation report\n\n| case_50 | pass |\n", encoding="utf-8")
    assert S.main(["--requests", str(req), "--output-csv", str(out), "--dataset", str(DS), "--run-dir", str(run),
                   "--append-report", str(md)]) == 0
    text = md.read_text(encoding="utf-8")
    assert text.startswith("# Evaluation report\n\n| case_50 | pass |")
    assert "## Supplementary verification (separate from the harness verdict)" in text
    assert "| case_50 | pass_with_unverified |" in text
