"""Track C acceptance: run orchestrator (fake solve functions)."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

import orchestrate.runner as runner_mod
from orchestrate.contracts.plan import OutputRow
from orchestrate.runner import CaseResult, IncompleteRunError, atomic_write_json, collect_rows, load_case, run_cases

CFG = "cfg-1"


def _row(cid: str) -> OutputRow:
    return OutputRow(case_id=cid, allocations_json="[]", unallocated_budget_usd="10", decision_metrics_json="[]",
                     creative_recommendations_json="[]", comparisons_json="[]", evidence_refs_json="[]",
                     rationale=f"plan for {cid} – ₹")


def _ok(cid: str, cfg: str = CFG, sb: str = "sb") -> CaseResult:
    return CaseResult(case_id=cid, status="accepted", config_digest=cfg, sandbox_digest=f"{sb}-{cid}", row=_row(cid),
                      draft={"rationale": "x"}, detail={"turns": 2})


class Meter:
    def to_json(self):
        return {"calls": 3, "per_case": {}}


def run(*a, **kw):
    return asyncio.run(run_cases(*a, **kw))


def test_success_writes_files(tmp_path):
    calls = []

    async def solve(ctx):
        calls.append(ctx.case_id)
        ctx.trace({"event": "turn", "n": 1, "text": "देवनागरी"})
        ctx.checkpoint({"turns": 1})
        return _ok(ctx.case_id)

    ids = ["case_01", "case_02", "case_03"]
    s = run(ids, solve, tmp_path / "r1", 2, 5, config_digest=CFG, meter=Meter(), run_meta={"model": "m"})
    assert s.all_accepted and s.accepted == ids and not s.failed and not s.skipped
    rj = json.loads((tmp_path / "r1" / "run.json").read_text(encoding="utf-8"))
    assert rj["run_id"] == "r1" and rj["case_ids"] == ids and rj["config_digest"] == CFG and rj["model"] == "m"
    assert rj["ended_at"] and rj["status"] == "complete" and "git_commit" in rj
    assert json.loads((tmp_path / "r1" / "usage.json").read_text())["calls"] == 3
    rec = load_case(tmp_path / "r1", "case_02")
    assert rec["status"] == "accepted" and rec["state"] == {"turns": 1} and rec["attempts"] == 1
    assert rec["row"]["case_id"] == "case_02" and rec["sandbox_digest"] == "sb-case_02"
    tr = (tmp_path / "r1" / "traces" / "case_01.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(x)["event"] for x in tr] == ["case_start", "turn", "case_end"]
    assert "देवनागरी" in tr[1]
    rows = collect_rows(tmp_path / "r1", ids)
    assert [r.case_id for r in rows] == ids and rows[0].rationale.endswith("₹")
    assert not list((tmp_path / "r1").rglob("*.tmp"))


def test_exception_timeout_and_failed_result(tmp_path):
    async def solve(ctx):
        if ctx.case_id == "boom":
            raise RuntimeError("model exploded")
        if ctx.case_id == "slow":
            await asyncio.sleep(10)
        if ctx.case_id == "refused":
            return CaseResult(case_id="refused", status="failed", config_digest=CFG, sandbox_digest="s",
                              error="VERIFY_FAILED: S3")
        if ctx.case_id == "norow":
            return CaseResult(case_id="norow", status="accepted", config_digest=CFG, sandbox_digest="s")
        return _ok(ctx.case_id)

    ids = ["good", "boom", "slow", "refused", "norow"]
    s = run(ids, solve, tmp_path / "r", 5, 0.3, config_digest=CFG)
    assert s.accepted == ["good"] and not s.all_accepted
    assert s.failed["boom"].startswith("RuntimeError") and s.failed["slow"].startswith("TIMEOUT")
    assert s.failed["refused"] == "VERIFY_FAILED: S3" and s.failed["norow"] == "ACCEPTED_WITHOUT_ROW"
    assert s.wall_s < 3
    assert load_case(tmp_path / "r", "boom")["status"] == "failed"
    tr = (tmp_path / "r" / "traces" / "boom.jsonl").read_text(encoding="utf-8")
    assert "Traceback" in tr
    with pytest.raises(IncompleteRunError) as e:
        collect_rows(tmp_path / "r", ids + ["never"])
    assert set(e.value.missing) == {"boom", "slow", "refused", "norow", "never"}
    assert json.loads((tmp_path / "r" / "run.json").read_text())["status"] == "incomplete"


def test_resume_skips_accepted_reruns_failed(tmp_path):
    rd = tmp_path / "r"
    first = {"a": "ok", "b": "raise", "c": "ok"}

    async def solve1(ctx):
        if first[ctx.case_id] == "raise":
            raise ValueError("transient")
        return _ok(ctx.case_id)

    s1 = run(["a", "b", "c"], solve1, rd, 2, 5, config_digest=CFG)
    assert s1.failed.keys() == {"b"}
    # simulate a hard kill mid-case: a `running` checkpoint left on disk
    rec = load_case(rd, "c")
    rec["status"] = "running"
    atomic_write_json(rd / "cases" / "c.json", rec)

    called = []

    async def solve2(ctx):
        called.append(ctx.case_id)
        assert ctx.previous is not None and ctx.previous["status"] in ("failed", "running")
        return _ok(ctx.case_id)

    s2 = run(["a", "b", "c"], solve2, rd, 2, 5, config_digest=CFG)
    assert sorted(called) == ["b", "c"] and s2.skipped == ["a"] and s2.all_accepted
    assert load_case(rd, "b")["attempts"] == 2
    assert [h["status"] for h in load_case(rd, "b")["history"]] == ["failed", "accepted"]
    assert len(json.loads((rd / "run.json").read_text())["sessions"]) == 2


def test_stale_digests_rerun(tmp_path):
    rd = tmp_path / "r"
    digests = {"a": "sb-a", "b": "sb-b"}

    async def solve(ctx):
        return _ok(ctx.case_id, cfg=ctx.config_digest)

    run(["a", "b"], solve, rd, 2, 5, config_digest=CFG, sandbox_digest=digests.get)
    called = []

    async def solve2(ctx):
        called.append(ctx.case_id)
        return _ok(ctx.case_id, cfg=ctx.config_digest, sb="new" if ctx.case_id == "b" else "sb")

    digests["b"] = "new-b"
    s = run(["a", "b"], solve2, rd, 2, 5, config_digest=CFG, sandbox_digest=digests.get)
    assert called == ["b"] and s.skipped == ["a"]
    called.clear()
    s = run(["a", "b"], solve2, rd, 2, 5, config_digest="cfg-2", sandbox_digest=digests.get)
    assert sorted(called) == ["a", "b"] and not s.skipped and s.all_accepted


def test_config_digest_mismatch_in_result_fails(tmp_path):
    async def solve(ctx):
        return _ok(ctx.case_id, cfg="other")

    s = run(["a"], solve, tmp_path / "r", 1, 5, config_digest=CFG)
    assert s.failed == {"a": "CONFIG_DIGEST_MISMATCH"} and load_case(tmp_path / "r", "a")["row"] is None


def test_concurrency_respected(tmp_path):
    active = 0
    peak = 0

    async def solve(ctx):
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        await asyncio.sleep(0.05)
        active -= 1
        return _ok(ctx.case_id)

    ids = [f"c{i:02d}" for i in range(12)]
    s = run(ids, solve, tmp_path / "r", 3, 5, config_digest=CFG)
    assert peak == 3 and s.all_accepted and s.accepted == ids


def test_cancellation_is_clean_and_resumable(tmp_path):
    rd = tmp_path / "r"
    gate = None

    async def solve(ctx):
        if ctx.case_id == "fast":
            return _ok("fast")
        ctx.checkpoint({"turns": 1})
        await gate.wait()
        return _ok(ctx.case_id)

    async def main():
        nonlocal gate
        gate = asyncio.Event()
        task = asyncio.create_task(run_cases(["fast", "hang1", "hang2"], solve, rd, 3, 30, config_digest=CFG))
        while load_case(rd, "fast") is None or load_case(rd, "fast")["status"] != "accepted":
            await asyncio.sleep(0.01)
        await asyncio.sleep(0.05)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(main())
    assert load_case(rd, "fast")["status"] == "accepted"
    for c in ("hang1", "hang2"):
        rec = load_case(rd, c)
        assert rec["status"] == "failed" and rec["error"] == "CANCELLED" and rec["state"] == {"turns": 1}
    rj = json.loads((rd / "run.json").read_text())
    assert rj["status"] == "cancelled" and rj["sessions"][-1]["cancelled"] is True

    called = []

    async def solve2(ctx):
        called.append(ctx.case_id)
        return _ok(ctx.case_id)

    s = run(["fast", "hang1", "hang2"], solve2, rd, 3, 5, config_digest=CFG)
    assert sorted(called) == ["hang1", "hang2"] and s.all_accepted


def test_checkpoint_is_atomic(tmp_path, monkeypatch):
    path = tmp_path / "cases" / "x.json"
    atomic_write_json(path, {"v": 1})
    real = runner_mod.os.replace

    def broken(src, dst):
        raise OSError("disk gone")

    monkeypatch.setattr(runner_mod.os, "replace", broken)
    with pytest.raises(OSError):
        atomic_write_json(path, {"v": 2, "big": "x" * 100_000})
    monkeypatch.setattr(runner_mod.os, "replace", real)
    assert json.loads(path.read_text()) == {"v": 1}
    assert [p.name for p in path.parent.iterdir()] == ["x.json"]  # no temp file left behind


def test_corrupt_case_file_reruns(tmp_path):
    rd = tmp_path / "r"
    (rd / "cases").mkdir(parents=True)
    (rd / "cases" / "a.json").write_text("{half", encoding="utf-8")

    async def solve(ctx):
        return _ok(ctx.case_id)

    s = run(["a"], solve, rd, 1, 5, config_digest=CFG)
    assert s.all_accepted and not s.skipped


def test_bad_arguments(tmp_path):
    async def solve(ctx):
        return _ok(ctx.case_id)

    with pytest.raises(ValueError):
        run(["a", "a"], solve, tmp_path / "r", 1, 5)
    with pytest.raises(ValueError):
        run(["a"], solve, tmp_path / "r", 0, 5)
    assert isinstance(Path(tmp_path), Path)


def test_usage_json_covers_every_session(tmp_path):
    from orchestrate.contracts.llm import Usage
    from orchestrate.llm.usage import UsageMeter
    from orchestrate.runner import _merged_usage

    for n in (3, 2):  # two sessions of the same run, each with its own meter
        m = UsageMeter()
        for _ in range(n):
            m.record("p", "m", "agent", "case_1", Usage(input_tokens=10, output_tokens=1, cost_usd=0.5), 1.0)
        usage = _merged_usage(tmp_path, m)
    assert usage["overall"]["calls"] == 5 and usage["overall"]["input_tokens"] == 50
