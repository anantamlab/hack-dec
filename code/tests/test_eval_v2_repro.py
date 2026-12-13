"""harness-v1 stays reproducible; harness-v2 removes its audited false positives.

`tests/data/b0_dev_subset.json` holds 15 B0 development rows (runs/b0-full-muse-01/output.csv) with their
stored harness-v1 verdicts (evaluation.json): OBJECTIVE_GAP, UNALLOCATED_WITH_HEADROOM, METRIC_UNVERIFIED,
CITATION_SUPERSEDED and clean passes. The fixture has no holdout record, and the tests evaluate a
request CSV that holds only these 15 development requests (Phase 5.5: before, this file loaded
`b0_v1_subset.json`, which had the holdout row case_642, and evaluated the full request CSV).
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from evaluation.harness import evaluate_rows
from orchestrate.contracts.plan import OUTPUT_COLUMNS

ROOT = Path(__file__).resolve().parents[2]
DS = ROOT / "dataset"
FIX = json.loads((Path(__file__).resolve().parent / "data" / "b0_dev_subset.json").read_text(encoding="utf-8"))
CASES = FIX["cases"]
SPLIT = ROOT / "analysis" / "audit_b0" / "split.json"  # ids only; not in code.zip


@pytest.fixture(scope="module")
def dev(tmp_path_factory):
    """(requests CSV, output CSV) of the fixture cases only, so the evaluator sees no other request."""
    d = tmp_path_factory.mktemp("b0")
    req, path = d / "dev_requests.csv", d / "output.csv"
    with open(DS / "marketing_requests.csv", encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["case_id"] in CASES]
    assert {r["case_id"] for r in rows} == set(CASES)
    with open(req, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=OUTPUT_COLUMNS, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow(CASES[r["case_id"]]["row"])
    return req, path


def _run(dev, version):
    req, path = dev
    res = evaluate_rows(DS, req, path, harness_version=version)
    assert {r.case_id for r in res} == set(CASES)  # nothing outside the fixture is evaluated
    return {r.case_id: r for r in res}


def test_fixtures_are_development_only():
    if not SPLIT.is_file():
        assert not (ROOT / "analysis").is_dir(), "analysis/ is here, so analysis/audit_b0/split.json must be too"
        pytest.skip("no analysis/ folder in this checkout (code.zip layout)")
    split = json.loads(SPLIT.read_text(encoding="utf-8"))
    snapshot = json.loads((Path(__file__).resolve().parent / "data" / "harness_v1_v2_snapshot.json").read_text(encoding="utf-8"))
    ids = set(CASES) | set(snapshot["dev_cases"])
    assert ids <= set(split["dev"])
    assert not ids & set(split["holdout"])


def _key(r):
    return sorted([v.code, v.path, v.message, v.expected, v.observed]
                  for v in r.mechanical_failures + r.mechanical_warnings)


def test_v1_reproduces_stored_b0_verdicts(dev):
    got = _run(dev, 1)
    for cid, exp in CASES.items():
        assert got[cid].verdict == exp["verdict"], cid
        assert _key(got[cid]) == exp["violations"], cid


def test_v2_drops_audited_false_positives(dev, monkeypatch):
    monkeypatch.delenv("AUDIT_SEALED_DIR", raising=False)
    dropped = {"OBJECTIVE_GAP", "UNALLOCATED_WITH_HEADROOM"}
    stored_v1 = {v[0] for exp in CASES.values() for v in exp["violations"]}
    assert dropped <= stored_v1  # the fixture has the v1 codes that v2 removes
    got = _run(dev, 2)
    codes = {v.code for r in got.values() for v in r.mechanical_failures + r.mechanical_warnings}
    assert not codes & dropped
    assert all(r.verdict != "fail" for r in got.values()), {c: [v.code for v in r.mechanical_failures]
                                                             for c, r in got.items() if r.verdict == "fail"}
    # dev cases are hand-reviewed: verified, zero regret
    for cid, r in got.items():
        assert r.metrics["v2_parse_status"] == "full", cid
        assert r.metrics["v2_regret"] == 0, cid


def test_v2_known_text_defects(dev):
    got = _run(dev, 2)
    codes = lambda c: {v.code for v in got[c].mechanical_warnings}  # noqa: E731
    assert "METRIC_SOURCE_DASHBOARD" in codes("case_323")
    assert "FORECAST_STATUS_CONFIRMED" in codes("case_518")
    assert "BREAKDOWN_NO_DIMENSION" in codes("case_169")
    assert "INTERNAL_LABEL_IN_TEXT" in codes("case_36")


def test_cli_flag(dev, tmp_path, monkeypatch):
    monkeypatch.delenv("AUDIT_SEALED_DIR", raising=False)
    from evaluation.harness import main

    req, path = dev

    def cli(version):
        js = tmp_path / f"e{version}.json"
        rc = main(["--requests", str(req), "--output-csv", str(path), "--dataset", str(DS),
                   "--json", str(js), "--harness-version", version])
        return rc, {r["case_id"]: r for r in json.loads(js.read_text(encoding="utf-8"))}

    def has_gap(res, cid):
        return "OBJECTIVE_GAP" in json.dumps(res[cid])

    rc1, v1 = cli("1")
    rc2, v2 = cli("2")
    assert rc1 == 0 and rc2 == 0  # no fail and no missing row among the 15 development cases
    assert set(v1) == set(v2) == set(CASES)
    assert has_gap(v1, "case_103") and not has_gap(v2, "case_103")  # the flag selects the version
    rc21, v21 = cli("2.1")  # the B0 row of case_323 reports a dashboard count: a fail under 2.1 only
    assert rc21 == 1 and v21["case_323"]["verdict"] == "fail"
    assert {c for c, r in v21.items() if r["verdict"] == "fail"} == {"case_323"}
    with pytest.raises(SystemExit):
        main(["--requests", "x", "--output-csv", "y", "--harness-version", "3"])


def test_main_py_strips_flag(monkeypatch):
    import importlib.util

    spec = importlib.util.spec_from_file_location("code_main", ROOT / "code" / "main.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.delenv("EVAL_HARNESS_VERSION", raising=False)
    assert mod._harness_version(["evaluate", "--run-id", "r", "--harness-version", "1"]) == ["evaluate", "--run-id", "r"]
    import os

    assert os.environ["EVAL_HARNESS_VERSION"] == "1"
    assert mod._harness_version(["run", "--harness-version", "1"]) == ["run", "--harness-version", "1"]
    with pytest.raises(SystemExit):
        mod._harness_version(["evaluate", "--harness-version=7"])
