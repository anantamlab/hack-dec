"""Track E: evaluation.md and usage_report.md writers."""
from __future__ import annotations

import json
from pathlib import Path

from evaluation.harness import evaluate_rows
from evaluation.report import usage_rows, write_evaluation_md, write_usage_md

DS = Path(__file__).resolve().parents[2] / "dataset"
REQ = DS / "sample_marketing_requests.csv"


def _run_dir(tmp: Path) -> Path:
    run = tmp / "run"
    (run / "cases").mkdir(parents=True)
    (run / "run.json").write_text(json.dumps({
        "run_id": "r1", "started_at": "2026-12-12T10:00:00+05:30", "ended_at": "2026-12-12T10:05:00+05:30",
        "case_ids": ["case_01", "case_02"]}), encoding="utf-8")
    (run / "usage.json").write_text(json.dumps({"by_model": [
        {"provider": "subq", "model": "subq-savant-1.4", "calls": 6, "input_tokens": 60000,
         "cached_input_tokens": 1000, "output_tokens": 9000, "reasoning_tokens": 4000, "cost_usd": 0.42},
        {"provider": "other", "model": "m2", "calls": 2, "input_tokens": 1000, "output_tokens": 100, "cost_usd": 0.08},
    ]}), encoding="utf-8")
    for cid, ok in (("case_01", True), ("case_02", False)):
        (run / "cases" / f"{cid}.json").write_text(json.dumps({
            "status": "accepted", "attempts": 1, "wall_time_s": 30.0,
            "tool_calls": [{"name": "query", "ok": True, "ms": 5}, {"name": "calc", "ok": ok, "ms": 7}]}),
            encoding="utf-8")
    return run


def test_evaluation_md_one_verdict_per_case(tmp_path):
    results = evaluate_rows(DS, REQ, DS / "sample_output.csv", oracle=False)
    path = tmp_path / "evaluation.md"
    write_evaluation_md(results, path, {"run_id": "r1"})
    text = path.read_text(encoding="utf-8")
    table = text.split("## Verdict per case", 1)[1]
    for r in results:
        assert table.count(f"| {r.case_id} | {r.verdict} |") == 1
    assert "CSV_LINE_ENDINGS" in text and "unverified" in text


def test_evaluation_md_with_run_dir_and_semantic(tmp_path):
    results = evaluate_rows(DS, REQ, DS / "sample_output.csv", oracle=False)
    results[0].semantic = {"kind": "semantic", "rubric": "fail", "failed": "rationale_grounded"}
    path = tmp_path / "evaluation.md"
    write_evaluation_md(results, path, {"run_dir": str(_run_dir(tmp_path))})
    text = path.read_text(encoding="utf-8")
    assert "semantic fail: rationale_grounded" in text
    assert "| calc | 2 | 1 | 50.0% |" in text


def test_usage_md(tmp_path):
    path = tmp_path / "usage_report.md"
    write_usage_md(_run_dir(tmp_path), path)
    text = path.read_text(encoding="utf-8")
    assert "subq-savant-1.4" in text and "m2" in text
    assert "0.5000" in text or "0.50" in text  # total cost
    assert "average model calls per request: 4.00" in text


def test_usage_rows_aliases():
    rows = usage_rows({"models": {"p/m": {"n_calls": 3, "prompt_tokens": 10, "completion_tokens": 5,
                                          "estimated_cost_usd": 0.1}}})
    assert rows == [{"provider": "p", "model": "m", "calls": 3, "input": 10, "cached": None, "output": 5,
                     "reasoning": None, "image": None, "cost": 0.1}]
    assert usage_rows(None) == [] and usage_rows({"by_model": []}) == []


def test_usage_md_without_usage(tmp_path):
    path = tmp_path / "u.md"
    write_usage_md(tmp_path / "missing", path)
    assert path.read_text(encoding="utf-8").strip()
