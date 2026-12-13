"""harness-v2.1: an operational dashboard export row is not the current settled count.

v2 takes the newest visible outcome row as current, also a dashboard export (rolling count with
duplicates and pending checks). The oracle (oracle_v2.evidence) never uses such a row as the count, so
for dev case_323 no qualifying_outcomes value passed both METRIC_VALUE and METRIC_SOURCE_DASHBOARD.
v2.1 uses the oracle predicate: when a visible settled row of the same delivery and event exists, the
dashboard row is not current. Versions 1 and 2 must keep their tag verdicts
(tests/data/harness_v1_v2_snapshot.json, made from tag harness-v2 by analysis/harness_v21/snapshot_v1_v2.py).
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from evaluation import v2
from evaluation.data import DatasetView
from evaluation.fixtures.build_fixtures import M, brief, row
from evaluation.fixtures.builder import Builder
from evaluation.harness import (
    DEFAULT_HARNESS_VERSION, evaluate_case, evaluate_rows, harness_version_label, harness_version_str, main,
)
from evaluation.oracle_v2.evidence import DASHBOARD_PREFIX
from orchestrate.contracts.plan import OUTPUT_COLUMNS

ROOT = Path(__file__).resolve().parents[2]
DS = ROOT / "dataset"
DASH = DASHBOARD_PREFIX + ". Rolling 14-day request submissions at report time; includes duplicates and pending checks."
SIGNED = "Signed seven-day reconciliation. One eligible request per household."


# ------------------------------------------------------------------------------------------
# synthetic case (same shape as dev case_323: 23 -> 13 signed, then a dashboard export of 27)
# ------------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def syn(tmp_path_factory):
    b = Builder(7000)
    camp, brand = "campaign_990", "Fernhill Water"
    b.brief("fernhill-water", brief(brand, camp, "Grow eligible kit requests", "Confirmed eligible kit request", 200))
    s1 = b.scope("case_990", "Denver", 1, 300.0)
    a1 = b.ad(camp, brand, "Test your tap water at home.", "Request a kit")
    a2 = b.ad(camp, brand, "Free kit for eligible homes.", "Check eligibility")
    a3 = b.ad(camp, brand, "Clean water starts with a test.", "Learn more")
    ev, met = "confirmed_eligible_kit_request", "complaint_rate"
    d1 = b.delivery(s1, a1, "2026-03-01", 117.0)
    o_old = b.outcome(d1, ev, 23, "2026-03-02", definition=SIGNED)
    o_set = b.outcome(d1, ev, 13, "2026-03-04", definition=SIGNED)
    o_dash = b.outcome(d1, ev, 27, "2026-03-05", definition=DASH)
    r1 = b.secondary(d1, met, 1, 40, "2026-03-04")
    d2 = b.delivery(s1, a2, "2026-03-01", 90.0)
    o2 = b.outcome(d2, ev, 30, "2026-03-04", definition=SIGNED)
    r2 = b.secondary(d2, met, 1, 30, "2026-03-04")
    d3 = b.delivery(s1, a3, "2026-03-01", 50.0)  # only a dashboard export: it stays the current row
    o3 = b.outcome(d3, ev, 10, "2026-03-05", definition=DASH)
    req = b.request(
        case_id="case_990", campaign_id=camp, as_of="2026-03-06", decision_deadline="2026-03-08", budget_usd="200",
        objective="cost_per_outcome", success_event=ev, secondary_metric=met, secondary_operator="<=",
        secondary_limit_pct="10",
        question="Fernhill has $200 for Denver. Use the latest signed reconciliation for kit requests; the operational "
                 "dashboard only explains demand. Keep complaints at or below 10%.")
    root = tmp_path_factory.mktemp("v21") / "ds"
    b.write(root)
    ids = dict(a1=a1, a2=a2, a3=a3, s1=s1, d1=d1, d3=d3, o_old=o_old, o_set=o_set, o_dash=o_dash, o2=o2, o3=o3,
               r1=r1, r2=r2)
    return root, req, ids


def _row(syn, n1, ref1):
    _, req, x = syn
    # a1: 117/13 = 9.0 (settled) or 117/27 = 4.33 (dashboard); a2: 90/30 = 3.0; 1/40 = 2.5%, 1/30 = 3.33%
    metrics = [M(x["a1"], x["s1"], 117.0, n1, round(117 / n1, 2), "confirmed", 2.5, "confirmed", True),
               M(x["a2"], x["s1"], 90.0, 30, 3.0, "confirmed", 3.33, "confirmed", True)]
    refs = [(ref1, f"{n1} kit requests"), (x["r1"], "1 complaint in 40"), (x["o2"], "30 kit requests"),
            (x["r2"], "1 complaint in 30")]
    return row(req, [(x["a1"], x["s1"], 100), (x["a2"], x["s1"], 100)], metrics, refs)


def _eval(syn, r, version):
    root, req, _ = syn
    view = DatasetView(root)
    ctx = v2.V2Context(root, sealed_dir="") if version != 1 else None
    ev = evaluate_case(view, req, r, requests_by_id={req["case_id"]: req}, harness_version=version, v2ctx=ctx)
    return ev, {v.code for v in ev.mechanical_failures}, {v.code for v in ev.mechanical_warnings}


def test_current_outcome_rule(syn):
    root, req, x = syn
    view, as_of = DatasetView(root), req["as_of"]
    ev = req["success_event"]
    assert view.current_outcome(x["d1"], ev, as_of)[0]["report_id"] == x["o_dash"]  # v1/v2: newest row
    assert view.current_outcome(x["d1"], ev, as_of, settled=True)[0]["report_id"] == x["o_set"]
    # no visible settled row: the dashboard export stays current (and the oracle reports unavailable)
    assert view.current_outcome(x["d3"], ev, as_of, settled=True)[0]["report_id"] == x["o3"]
    # the settled row must be visible: before it is reported, the old signed row is current
    assert view.current_outcome(x["d1"], ev, "2026-03-03", settled=True)[0]["report_id"] == x["o_old"]


def test_settled_count_fails_v2_passes_v21(syn):
    x = syn[2]
    r = _row(syn, 13, x["o_set"])
    _, f2, w2 = _eval(syn, r, 2)
    assert {"METRIC_VALUE", "CITATION_MISSING_REQUIRED"} <= f2  # v2 wants 27 and a citation of the dashboard row
    assert "CITATION_SUPERSEDED" in w2
    ev, f21, w21 = _eval(syn, r, "2.1")
    assert not f21 & {"METRIC_VALUE", "METRIC_STATUS", "CITATION_MISSING_REQUIRED"}, ev.mechanical_failures
    assert not w21 & {"CITATION_SUPERSEDED", "METRIC_SOURCE_DASHBOARD"}
    assert ev.metrics["harness_version"] == "2.1"


def test_dashboard_count_passes_v2_fails_v21(syn):
    x = syn[2]
    r = _row(syn, 27, x["o_dash"])
    _, f2, w2 = _eval(syn, r, 2)
    assert "METRIC_VALUE" not in f2 and "METRIC_SOURCE_DASHBOARD" in w2
    ev, f21, w21 = _eval(syn, r, "2.1")
    assert {"METRIC_VALUE", "CITATION_MISSING_REQUIRED"} <= f21
    assert "METRIC_SOURCE_DASHBOARD" in w21
    # a cited dashboard export is not 'superseded' by the settled row (the count check covers it)
    assert "CITATION_SUPERSEDED" not in w21
    assert {(v.expected, v.observed) for v in ev.mechanical_failures if v.code == "METRIC_VALUE"
            and v.message == "qualifying_outcomes differs"} == {("13", "27")}


def test_old_signed_snapshot_still_superseded(syn):
    x = syn[2]
    _, _, w21 = _eval(syn, _row(syn, 13, x["o_old"]), "2.1")
    assert "CITATION_SUPERSEDED" in w21  # 23 is replaced by the signed 13


def test_v1_keeps_newest_row(syn):
    x = syn[2]
    _, f1, _ = _eval(syn, _row(syn, 13, x["o_set"]), 1)
    assert "METRIC_VALUE" in f1


# ------------------------------------------------------------------------------------------
# dev case_323 (B0 row reported the dashboard count 27; the settled count is 13)
# ------------------------------------------------------------------------------------------
# dev rows only: the tests never load or evaluate a holdout record (review P5 freeze-prep)
FIX = json.loads((Path(__file__).resolve().parent / "data" / "b0_dev_subset.json").read_text(encoding="utf-8"))
REQ = {r["case_id"]: r for r in csv.DictReader(open(DS / "marketing_requests.csv", encoding="utf-8", newline=""))}


@pytest.fixture(scope="module")
def dev_env():
    return DatasetView(DS), v2.V2Context(DS, sealed_dir="")


def _case_323(dev_env, r, version):
    view, ctx = dev_env
    ev = evaluate_case(view, REQ["case_323"], r, requests_by_id=REQ, harness_version=version, v2ctx=ctx)
    return ev, {v.code for v in ev.mechanical_failures}, ev.mechanical_warnings


def _with_count(r, n):
    dm = json.loads(r["decision_metrics_json"])
    for m in dm:
        if m.get("qualifying_outcomes") == 27:
            m["qualifying_outcomes"] = n
            m["primary"]["value"] = round(m["spend_usd"] / n, 2)
    return {**r, "decision_metrics_json": json.dumps(dm)}


def test_case_323_no_value_passed_both_on_v2(dev_env):
    b0 = FIX["cases"]["case_323"]["row"]
    _, f, w = _case_323(dev_env, b0, 2)  # dashboard 27: METRIC_VALUE passes, METRIC_SOURCE_DASHBOARD warns
    assert "METRIC_VALUE" not in f and "METRIC_SOURCE_DASHBOARD" in {v.code for v in w}
    _, f, w = _case_323(dev_env, _with_count(b0, 13), 2)  # settled 13: METRIC_VALUE fails
    assert "METRIC_VALUE" in f
    assert any(v.code == "CITATION_SUPERSEDED" and "outcome-report_2200" in v.evidence[:1] for v in w)


def test_case_323_settled_count_passes_v21(dev_env):
    b0 = FIX["cases"]["case_323"]["row"]
    _, f, w = _case_323(dev_env, _with_count(b0, 13), "2.1")
    codes = {v.code for v in w}
    assert "METRIC_VALUE" not in f and "METRIC_SOURCE_DASHBOARD" not in codes
    assert not any(v.code == "CITATION_SUPERSEDED" and "outcome-report_2200" in v.evidence[:1] for v in w)
    _, f, w = _case_323(dev_env, b0, "2.1")  # the dashboard count now fails the recomputation
    assert "METRIC_VALUE" in f and "METRIC_SOURCE_DASHBOARD" in {v.code for v in w}


# ------------------------------------------------------------------------------------------
# versions 1 and 2 are unchanged; 2.1 is selectable and the default
# ------------------------------------------------------------------------------------------
SNAP = json.loads((Path(__file__).resolve().parent / "data" / "harness_v1_v2_snapshot.json").read_text(encoding="utf-8"))


def _key(r):
    k = sorted([v.code, v.path, v.message, v.expected, v.observed] for v in r.mechanical_failures + r.mechanical_warnings)
    return json.loads(json.dumps(k, default=str))


@pytest.fixture(scope="module")
def dev_csv(tmp_path_factory):
    """(requests CSV, output CSV) of the snapshot dev cases only, so evaluate_rows sees no other request."""
    d = tmp_path_factory.mktemp("snap")
    path, req = d / "dev.csv", d / "dev_requests.csv"
    ids = [cid for cid in REQ if cid in SNAP["dev_cases"]]
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=OUTPUT_COLUMNS, lineterminator="\n")
        w.writeheader()
        for cid in ids:
            w.writerow(FIX["cases"][cid]["row"])
    with open(req, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(REQ[ids[0]]), lineterminator="\n")
        w.writeheader()
        w.writerows(REQ[cid] for cid in ids)
    return req, path


@pytest.mark.parametrize("version", [1, 2])
def test_v1_v2_match_tag_snapshot(version, dev_csv, monkeypatch):
    monkeypatch.delenv("AUDIT_SEALED_DIR", raising=False)
    view = DatasetView(DS)
    dev_req, dev_out = dev_csv
    got = {r.case_id: r for r in evaluate_rows(DS, dev_req, dev_out, view=view,
                                               harness_version=version) if r.case_id in SNAP["dev_cases"]}
    # the snapshot saw CRLF sample_output.csv; checkouts differ (autocrlf), so use a fixed CRLF copy
    raw = (DS / "sample_output.csv").read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    sample_out = dev_out.parent / "sample_output_crlf.csv"
    sample_out.write_bytes(raw)
    got.update({r.case_id: r for r in evaluate_rows(DS, DS / "sample_marketing_requests.csv",
                                                    sample_out, view=view, harness_version=version)})
    exp = SNAP["versions"][str(version)]
    assert set(got) == set(exp)
    for cid, e in exp.items():
        assert got[cid].verdict == e["verdict"], cid
        assert _key(got[cid]) == e["violations"], cid


def test_version_values():
    assert DEFAULT_HARNESS_VERSION == "2.1"
    assert [harness_version_str(v) for v in (1, 2, "2", "2.1", 2.1)] == ["1", "2", "2", "2.1", "2.1"]
    assert [harness_version_label(v) for v in ("1", "2", "2.1")] == [1, 2, "2.1"]
    for bad in (3, "2.0", 2.0, "v2"):
        with pytest.raises(ValueError):
            harness_version_str(bad)


def test_cli_records_v21(tmp_path, monkeypatch):
    monkeypatch.delenv("EVAL_HARNESS_VERSION", raising=False)
    js, md = tmp_path / "e.json", tmp_path / "e.md"
    main(["--requests", str(DS / "sample_marketing_requests.csv"), "--output-csv", str(DS / "sample_output.csv"),
          "--json", str(js), "--report", str(md)])
    assert {r["metrics"]["harness_version"] for r in json.loads(js.read_text(encoding="utf-8"))} == {"2.1"}
    assert "harness_version" in md.read_text(encoding="utf-8") and "2.1" in md.read_text(encoding="utf-8")
    monkeypatch.setenv("EVAL_HARNESS_VERSION", "2")
    main(["--requests", str(DS / "sample_marketing_requests.csv"), "--output-csv", str(DS / "sample_output.csv"),
          "--json", str(js)])
    assert {r["metrics"]["harness_version"] for r in json.loads(js.read_text(encoding="utf-8"))} == {2}


def test_main_py_accepts_21(monkeypatch):
    import importlib.util
    import os

    spec = importlib.util.spec_from_file_location("code_main_v21", ROOT / "code" / "main.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.delenv("EVAL_HARNESS_VERSION", raising=False)
    assert mod._harness_version(["evaluate", "--harness-version=2.1", "--run-id", "r"]) == ["evaluate", "--run-id", "r"]
    assert os.environ["EVAL_HARNESS_VERSION"] == "2.1"
    with pytest.raises(SystemExit):
        mod._harness_version(["evaluate", "--harness-version", "2.0"])


def test_v21_records_its_version_without_the_oracle():
    """Review P5 freeze-prep: --no-oracle runs of 2.1 also record the version; 1 and 2 keep their tagged output."""
    view = DatasetView(DS)
    rows = evaluate_rows(DS, DS / "sample_marketing_requests.csv", DS / "sample_output.csv", view=view,
                         harness_version="2.1", oracle=False)
    assert rows and all(r.metrics.get("harness_version") == "2.1" for r in rows)
    rows = evaluate_rows(DS, DS / "sample_marketing_requests.csv", DS / "sample_output.csv", view=view,
                         harness_version=2, oracle=False)
    assert all("harness_version" not in r.metrics for r in rows)
