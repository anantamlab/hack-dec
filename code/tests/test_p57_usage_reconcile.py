"""Phase 5.7 MEDIUM-3: usage reconciliation finds usage lost by an abrupt stop (fake model, no live calls)."""
from __future__ import annotations

import asyncio
import json

import pytest

import orchestrate.runner as runner_mod
from orchestrate.contracts.llm import Usage
from orchestrate.llm.usage import UsageMeter, main, reconcile
from orchestrate.runner import run_cases
from tests.test_c_runner import CFG, _ok


class FakeModel:
    """Stands in for the model client: records each call in the meter, like the adapter does."""

    def __init__(self, meter: UsageMeter) -> None:
        self.meter = meter

    def complete(self, case_id: str, n: int) -> Usage:
        u = Usage(input_tokens=1000 + n, output_tokens=50 + n, cached_input_tokens=400, cost_usd=0.001 * (n + 1))
        self.meter.record("fake", "fake-model", "agent", case_id, u, 0.5)
        return u


def _solver(model: FakeModel, fail_first: set[str] = frozenset()):
    async def solve(ctx):
        if ctx.case_id in fail_first:  # one failed call, as the loop traces it
            model.meter.record_error("fake", "fake-model", "agent", ctx.case_id, "LLMUnavailableError: 429", 0.1)
            ctx.trace({"kind": "llm_error", "error": "LLMUnavailableError: 429", "transient": True, "wait_s": 1})
        for n in range(2):
            u = model.complete(ctx.case_id, n)
            ctx.trace({"kind": "assistant", "finish": "tool_calls", "latency_s": 0.5, "usage": u.model_dump(),
                       "cached": False})
            ctx.checkpoint({"turns": n + 1})
        return _ok(ctx.case_id)
    return solve


def _session(ids, run_dir, fail_first=frozenset()):
    meter = UsageMeter()
    return asyncio.run(run_cases(ids, _solver(FakeModel(meter), set(fail_first)), run_dir, 2, 5,
                                 config_digest=CFG, meter=meter))


class Killed(BaseException):
    pass


def test_complete_run_reconciles(tmp_path):
    _session(["case_a", "case_b"], tmp_path, fail_first={"case_b"})
    r = reconcile(tmp_path)
    assert r["ok"], r
    assert r["traces"] == r["records"] and r["records"]["calls"] == 5 and r["records"]["errors"] == 1


def test_interrupted_then_resumed_run_is_detected(tmp_path, monkeypatch, capsys):
    ids = ["case_a", "case_b", "case_c"]

    def killed(run_dir, meter):  # the process dies after the checkpoints, before usage is written
        raise Killed()

    monkeypatch.setattr(runner_mod, "_merged_usage", killed)
    with pytest.raises(Killed):
        _session(ids[:2], tmp_path)
    assert all(json.loads((tmp_path / "cases" / f"{c}.json").read_text("utf-8"))["status"] == "accepted"
               for c in ids[:2])
    monkeypatch.undo()

    s = _session(ids, tmp_path)  # resume: the accepted cases are skipped, their usage is never written
    assert s.skipped == ["case_a", "case_b"] and s.accepted == ids  # skipped cases count as accepted
    r = reconcile(tmp_path)
    assert not r["ok"]
    assert set(r["per_case_gaps"]) == {"case_a", "case_b"}
    assert r["per_case_gaps"]["case_a"]["calls"] == [2, 0]
    assert r["per_case_gaps"]["case_a"]["input_tokens"] == [2001, 0]
    assert r["traces"]["calls"] == 6 and r["records"]["calls"] == 2
    assert main([str(tmp_path)]) == 1
    assert "MISMATCH" in capsys.readouterr().out

    # the accepted answer: a fresh complete run reconciles
    fresh = tmp_path / "fresh"
    _session(ids, fresh)
    assert reconcile(fresh)["ok"]


def test_stage_submission_fails_on_a_usage_mismatch(tmp_path):
    from tests.test_submission_archive import stage_submission

    _session(["case_a"], tmp_path)
    assert stage_submission.usage_problems(tmp_path) == []
    rec = tmp_path / "usage_records.jsonl"
    rec.write_text("", encoding="utf-8")  # the session's usage was lost
    probs = stage_submission.usage_problems(tmp_path)
    assert probs and "fresh complete run" in probs[0]
