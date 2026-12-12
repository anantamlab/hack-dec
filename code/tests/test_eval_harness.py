"""Track E: harness regression on the 37 worked plans and unit checks of the independent path."""
from __future__ import annotations

import ast
import csv
import json
from fractions import Fraction
from pathlib import Path

import pytest

from evaluation import codes
from evaluation.data import DatasetView, meets
from evaluation.harness import (
    CaseFacts, allocation_match, bounded_audit, evaluate_case, evaluate_rows, projection_floor, read_output, summarize,
)
from orchestrate.contracts.plan import OUTPUT_COLUMNS

DS = Path(__file__).resolve().parents[2] / "dataset"
CRLF = b"\r\n" in (DS / "sample_output.csv").read_bytes()  # depends on the checkout (core.autocrlf)
EVAL = Path(__file__).resolve().parents[1] / "evaluation"


@pytest.fixture(scope="module")
def view():
    return DatasetView(DS)


@pytest.fixture(scope="module")
def sample_results(view):
    return evaluate_rows(DS, DS / "sample_marketing_requests.csv", DS / "sample_output.csv",
                         reference_csv=DS / "sample_output.csv", view=view, harness_version=1)


@pytest.fixture(scope="module")
def sample_results_v2(view):
    return evaluate_rows(DS, DS / "sample_marketing_requests.csv", DS / "sample_output.csv",
                         reference_csv=DS / "sample_output.csv", view=view, harness_version=2)


def test_worked_plans_v2_no_false_alarm(sample_results_v2):
    """harness-v2 on the 37 worked plans: no failure, no case-level warning, zero regret where verified."""
    assert all(r.verdict != "fail" for r in sample_results_v2)
    assert {v.code for r in sample_results_v2 for v in r.mechanical_warnings} <= {"CSV_LINE_ENDINGS"}
    assert all(r.metrics["harness_version"] == 2 for r in sample_results_v2)
    assert all(r.metrics.get("v2_regret") in (0, 0.0, None) for r in sample_results_v2)


def _req(cid):
    with open(DS / "sample_marketing_requests.csv", encoding="utf-8", newline="") as f:
        return next(r for r in csv.DictReader(f) if r["case_id"] == cid)


def _rows():
    _, rows, _ = read_output(DS / "sample_output.csv")
    return {r["case_id"]: r for r in rows}


def _write(path: Path, rows: list[dict], header=OUTPUT_COLUMNS):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=header, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


def _write_requests(path: Path, reqs: list[dict]):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(reqs[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(reqs)


def test_independence_no_forbidden_imports():
    forbidden = ("orchestrate.gateway", "orchestrate.calc", "orchestrate.verify", "orchestrate.solver",
                 "orchestrate.obligations")
    for py in EVAL.rglob("*.py"):
        tree = ast.parse(py.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            for n in names:
                assert not n.startswith(forbidden), f"{py.name} imports {n}"
                if n.startswith("orchestrate"):
                    assert n.startswith("orchestrate.contracts"), f"{py.name} imports {n}"


def test_worked_plans_pass_every_hard_check(sample_results):
    assert len(sample_results) == 37
    bad = {r.case_id: [v.code for v in r.mechanical_failures] for r in sample_results if r.mechanical_failures}
    assert bad == {}
    assert all(r.verdict in ("pass", "pass_with_warnings") for r in sample_results)


def test_worked_plans_only_file_level_warning(sample_results):
    # dataset/sample_output.csv has CRLF; no case-level warning is expected (oracle equals every worked plan)
    assert {v.code for r in sample_results for v in r.mechanical_warnings} <= {"CSV_LINE_ENDINGS"}


def test_worked_plans_allocation_match_and_oracle(sample_results):
    assert sum(r.metrics["allocation_match"] == "exact" for r in sample_results) == 37
    assert all(r.metrics.get("objective_gap", 0) == 0 for r in sample_results)
    assert all(r.metrics["plan_total_usd"] == r.metrics["oracle_total_usd"] for r in sample_results)


def test_every_code_is_registered(sample_results):
    for r in sample_results:
        for v in r.mechanical_failures + r.mechanical_warnings:
            assert v.code in codes.ALL


def test_scored_requests_header_and_coverage_only(view, tmp_path):
    # The only use of the scored file: a header-only output gives one 'missing' verdict per request.
    out = tmp_path / "output.csv"
    out.write_text(",".join(OUTPUT_COLUMNS) + "\n", encoding="utf-8", newline="")
    res = evaluate_rows(DS, DS / "marketing_requests.csv", out, view=view, oracle=False)
    assert len(res) == 500
    assert {r.verdict for r in res} == {"missing"}
    assert {r.mechanical_failures[0].code for r in res} == {"CASE_MISSING"}


def test_file_level_checks(view, tmp_path):
    rows = _rows()
    req = tmp_path / "req.csv"
    _write_requests(req, [_req("case_01"), _req("case_02"), _req("case_03")])
    out = tmp_path / "o.csv"
    _write(out, [rows["case_02"], rows["case_01"], rows["case_01"], rows["case_06"]])
    by = {r.case_id: r for r in evaluate_rows(DS, req, out, view=view, oracle=False)}
    assert by["case_03"].verdict == "missing"
    assert "CASE_DUPLICATE" in [v.code for v in by["case_01"].mechanical_failures]
    assert "CASE_ORDER" in [v.code for v in by["case_02"].mechanical_warnings]
    assert [v.code for v in by["case_06"].mechanical_failures] == ["CASE_UNKNOWN"]
    _write(out, [rows["case_01"], rows["case_02"], rows["case_03"]], header=OUTPUT_COLUMNS[:-1] + ["notes"])
    res = evaluate_rows(DS, req, out, view=view, oracle=False)
    assert all("CSV_HEADER" in [v.code for v in r.mechanical_failures] for r in res)


@pytest.mark.parametrize("col,value,code", [
    ("allocations_json", "not json", "JSON_INVALID"),
    ("allocations_json", '{"a":1}', "JSON_INVALID"),
    ("allocations_json", '[{"ad_variant_id":"ad_12","allocation_usd":55}]', "JSON_KEYS"),
    ("decision_metrics_json", '[{"ad_variant_id":"ad_12","scope":{"scope_id":"scope_110"},"primary":{"name":'
     '"cost_per_outcome","value":9,"unit":"USD","status":"done"},"secondary":{}}]', "JSON_KEYS"),
    ("comparisons_json", '[{"status":"proposed","comparison_id":null,"arms":"a","varied":[],"held_fixed":[],'
     '"decision_rule":"x"}]', "JSON_KEYS"),
    ("evidence_refs_json", '[{"source_id":"case_01"}]', "JSON_KEYS"),
    ("rationale", "  ", "RATIONALE_EMPTY"),
])
def test_contract_checks(view, col, value, code):
    row = dict(_rows()["case_01"])
    row[col] = value
    ev = evaluate_case(view, _req("case_01"), row, oracle=False)
    assert code in [v.code for v in ev.mechanical_failures]


def test_exact_cross_multiplication():
    assert meets(1, 10, "<=", Fraction(10))  # equality passes
    assert meets(1, 10, ">=", Fraction(10))
    assert not meets(1, 16, "<=", Fraction(6))  # 6.25% fails a 6% limit (whole-number rounding would pass)
    assert not meets(93, 100, ">=", Fraction(94))


def test_bounded_audit_recipe():
    ok = bounded_audit(0, 2, 1, 100, "<=", Fraction(2))
    assert (ok["best_case_pct"], ok["worst_case_pct"], ok["tolerated_additional"]) == (0, 2, 2)
    assert ok["passes"] and ok["zero_slack"]
    bad = bounded_audit(1, 2, 1, 100, "<=", Fraction(2))
    assert (bad["best_case_pct"], bad["worst_case_pct"], bad["tolerated_additional"]) == (1, 3, 1)
    assert not bad["passes"]


def test_projection_floor():
    assert projection_floor(Fraction(150), Fraction(1400), 108) == 11
    assert projection_floor(Fraction(150), Fraction(1400), 228) == 24


def test_allocation_match(view):
    facts = CaseFacts(view, _req("case_01"))
    a = {("scope_110", "ad_12"): Fraction(55), ("scope_29", "ad_13"): Fraction(110)}
    assert allocation_match(facts, a, dict(a)) == "exact"
    assert allocation_match(facts, {("scope_29", "ad_13"): Fraction(110)}, a) == "different"


def test_trace_leak_detection(view, tmp_path):
    req = _req("case_01")
    facts = CaseFacts(view, req)
    late = sorted(view.rows_after(req, facts.case_deliveries))
    assert late, "case_01 has rows after its cutoff"
    run = tmp_path / "run"
    (run / "traces").mkdir(parents=True)
    trace = run / "traces" / "case_01.jsonl"
    trace.write_text(json.dumps({"role": "tool", "content": f"row {late[0]}"}) + "\n", encoding="utf-8")
    req_csv = tmp_path / "r.csv"
    _write_requests(req_csv, [req])
    out = tmp_path / "o.csv"
    _write(out, [_rows()["case_01"]])
    ev = evaluate_rows(DS, req_csv, out, run, view=view, oracle=False)[0]
    assert "LEAK_TRACE" in [v.code for v in ev.mechanical_failures]
    trace.write_text('{"content": "outcome-report_02 only"}\n', encoding="utf-8")
    ev = evaluate_rows(DS, req_csv, out, run, view=view, oracle=False)[0]
    assert ev.mechanical_failures == []
    trace.unlink()
    ev = evaluate_rows(DS, req_csv, out, run, view=view, oracle=False)[0]
    assert "TRACE_MISSING" in [v.code for v in ev.mechanical_warnings]


def test_cli_runs(tmp_path, capsys):
    from evaluation.harness import main

    rc = main(["--requests", str(DS / "sample_marketing_requests.csv"), "--output-csv", str(DS / "sample_output.csv"),
               "--report", str(tmp_path / "evaluation.md"), "--no-oracle"])
    assert rc == 0
    s = json.loads(capsys.readouterr().out)
    assert s["cases"] == 37 and s["by_verdict"] == ({"pass_with_warnings": 37} if CRLF else {"pass": 37})
    assert (tmp_path / "evaluation.md").read_text(encoding="utf-8").count("| case_") >= 37


def test_summary_counts(sample_results):
    s = summarize(sample_results)
    assert s["cases"] == 37 and s["by_code"] == ({"CSV_LINE_ENDINGS": 37} if CRLF else {})


def test_crlf_output_warns_only(tmp_path):
    """The sample file is CRLF or LF depending on the checkout; both line endings are checked here."""
    raw = (DS / "sample_output.csv").read_bytes().replace(b"\r\n", b"\n")
    for name, data, warn in (("lf.csv", raw, False), ("crlf.csv", raw.replace(b"\n", b"\r\n"), True)):
        (tmp_path / name).write_bytes(data)
        res = evaluate_rows(DS, DS / "sample_marketing_requests.csv", tmp_path / name, oracle=False)
        assert all(not r.mechanical_failures for r in res)
        codes = {v.code for r in res for v in r.mechanical_warnings}
        assert codes == ({"CSV_LINE_ENDINGS"} if warn else set())
