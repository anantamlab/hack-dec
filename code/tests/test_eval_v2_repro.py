"""harness-v1 stays reproducible; harness-v2 removes its audited false positives.

`tests/data/b0_v1_subset.json` holds 16 B0 rows (runs/b0-full-muse-01/output.csv) with their stored
harness-v1 verdicts (evaluation.json): the only v1 fail (case_642), OBJECTIVE_GAP,
UNALLOCATED_WITH_HEADROOM, METRIC_UNVERIFIED, CITATION_SUPERSEDED and clean passes.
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
FIX = json.loads((Path(__file__).resolve().parent / "data" / "b0_v1_subset.json").read_text(encoding="utf-8"))
CASES = FIX["cases"]


@pytest.fixture(scope="module")
def out_csv(tmp_path_factory):
    path = tmp_path_factory.mktemp("b0") / "output.csv"
    order = [r["case_id"] for r in csv.DictReader(open(DS / "marketing_requests.csv", encoding="utf-8", newline=""))]
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=OUTPUT_COLUMNS, lineterminator="\n")
        w.writeheader()
        for cid in order:
            if cid in CASES:
                w.writerow(CASES[cid]["row"])
    return path


def _run(out_csv, version):
    res = evaluate_rows(DS, DS / "marketing_requests.csv", out_csv, harness_version=version)
    return {r.case_id: r for r in res if r.case_id in CASES}


def _key(r):
    return sorted([v.code, v.path, v.message, v.expected, v.observed]
                  for v in r.mechanical_failures + r.mechanical_warnings)


def test_v1_reproduces_stored_b0_verdicts(out_csv):
    got = _run(out_csv, 1)
    assert set(got) == set(CASES)
    for cid, exp in CASES.items():
        assert got[cid].verdict == exp["verdict"], cid
        assert _key(got[cid]) == exp["violations"], cid


def test_v2_drops_audited_false_positives(out_csv, monkeypatch):
    monkeypatch.delenv("AUDIT_SEALED_DIR", raising=False)
    got = _run(out_csv, 2)
    codes = {v.code for r in got.values() for v in r.mechanical_failures + r.mechanical_warnings}
    assert not codes & {"OBJECTIVE_GAP", "UNALLOCATED_WITH_HEADROOM"}
    assert all(r.verdict != "fail" for r in got.values()), {c: [v.code for v in r.mechanical_failures]
                                                             for c, r in got.items() if r.verdict == "fail"}
    # case_642: request text authorizes a worst-case check; without its sealed annotation v2 must not fail it
    w642 = {v.code for v in got["case_642"].mechanical_warnings}
    assert "SECONDARY_PROOF_UNVERIFIED" in w642 and "ORACLE_UNVERIFIED" in w642
    # dev cases are hand-reviewed: verified, zero regret
    for cid, r in got.items():
        if cid != "case_642":
            assert r.metrics["v2_parse_status"] == "full", cid
            assert r.metrics["v2_regret"] == 0, cid


def test_v2_known_text_defects(out_csv):
    got = _run(out_csv, 2)
    codes = lambda c: {v.code for v in got[c].mechanical_warnings}  # noqa: E731
    assert "METRIC_SOURCE_DASHBOARD" in codes("case_323")
    assert "FORECAST_STATUS_CONFIRMED" in codes("case_518")
    assert "BREAKDOWN_NO_DIMENSION" in codes("case_169")
    assert "INTERNAL_LABEL_IN_TEXT" in codes("case_36")


def test_cli_flag(out_csv, tmp_path, monkeypatch):
    from evaluation.harness import main

    js = tmp_path / "e.json"
    rc = main(["--requests", str(DS / "marketing_requests.csv"), "--output-csv", str(out_csv),
               "--json", str(js), "--harness-version", "1"])
    assert rc == 1  # case_642 fails under v1 (and absent rows are 'missing')
    v1 = {r["case_id"]: r for r in json.loads(js.read_text(encoding="utf-8"))}
    assert v1["case_642"]["verdict"] == "fail"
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
