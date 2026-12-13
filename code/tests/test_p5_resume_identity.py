"""P5-13: resume reuses an accepted row only when build, config, evidence and visible media are unchanged."""
from __future__ import annotations

import asyncio
import shutil
from pathlib import Path
from types import SimpleNamespace

from orchestrate.contracts.plan import OutputRow
from orchestrate.media import MediaService
from orchestrate.pipeline import build_digest, media_identity
from orchestrate.runner import CaseResult, load_case, run_cases

PKG = Path(__file__).resolve().parents[1] / "orchestrate"
CFG = "cfg-1"


def _row(cid: str) -> OutputRow:
    return OutputRow(case_id=cid, allocations_json="[]", unallocated_budget_usd="10", decision_metrics_json="[]",
                     creative_recommendations_json="[]", comparisons_json="[]", evidence_refs_json="[]",
                     rationale=f"plan for {cid}")


def _sb(*paths: str):
    return SimpleNamespace(digest="ev", ads=[SimpleNamespace(media=[SimpleNamespace(path=p) for p in paths])])


def test_build_digest_tracks_source_bytes_not_bytecode(tmp_path):
    src = tmp_path / "orchestrate"
    shutil.copytree(PKG, src, ignore=shutil.ignore_patterns("__pycache__"))
    d0 = build_digest(src)
    assert d0 == build_digest(src) and len(d0) == 16
    (src / "__pycache__").mkdir(exist_ok=True)
    (src / "__pycache__" / "x.cpython-312.pyc").write_bytes(b"junk")
    assert build_digest(src) == d0
    f = src / "media" / "__init__.py"
    f.write_bytes(f.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))  # line endings only
    assert build_digest(src) == d0
    f.write_bytes(f.read_bytes() + b"\n# changed\n")
    assert build_digest(src) != d0


def test_run_kill_resume_then_media_and_build_changes(tmp_path):
    data = tmp_path / "data"
    (data / "media").mkdir(parents=True)
    (data / "media" / "a.jpg").write_bytes(b"asset-a-v1")
    (data / "media" / "b.jpg").write_bytes(b"asset-b-v1")
    sandboxes = {"c1": _sb("media/a.jpg"), "c2": _sb("media/b.jpg"), "c3": _sb("media/a.jpg", "media/b.jpg"),
                 "c4": _sb()}
    ids = list(sandboxes)
    build = {"v": "build-1"}
    rd = tmp_path / "run"

    def runs(solve):
        media = MediaService(data, tmp_path / "cache")  # a fresh process per session: no in-memory hash cache
        try:
            ident = lambda c: {"build": build["v"], "config": CFG, "evidence": "ev", **media_identity(sandboxes[c], media)}  # noqa: E731
            return asyncio.run(run_cases(ids, solve, rd, 2, 5, config_digest=CFG, sandbox_digest=lambda c: "ev",
                                         case_identity=ident))
        finally:
            media.close()

    called: list[str] = []

    def solver(fail: set[str]):
        async def solve(ctx):
            called.append(ctx.case_id)
            if ctx.case_id in fail:
                raise RuntimeError("killed")
            return CaseResult(case_id=ctx.case_id, status="accepted", config_digest=CFG, sandbox_digest="ev",
                              row=_row(ctx.case_id))
        return solve

    s = runs(solver({"c2"}))  # c2 interrupted
    assert s.failed.keys() == {"c2"}
    called.clear()
    s = runs(solver(set()))  # resume: only the unfinished case
    assert called == ["c2"] and s.all_accepted and sorted(s.skipped) == ["c1", "c3", "c4"]
    assert load_case(rd, "c2")["rerun_reason"] == "previous status failed"
    called.clear()
    s = runs(solver(set()))  # unchanged: nothing reruns
    assert called == [] and sorted(s.skipped) == ids
    (data / "media" / "a.jpg").write_bytes(b"asset-a-v2")  # same path, new bytes
    s = runs(solver(set()))
    assert sorted(called) == ["c1", "c3"] and sorted(s.skipped) == ["c2", "c4"]
    rec = load_case(rd, "c1")
    assert rec["rerun_reason"].startswith("identity changed: media")
    assert rec["previous_identity"]["media_files"]["media/a.jpg"] != rec["identity"]["media_files"]["media/a.jpg"]
    called.clear()
    build["v"] = "build-2"  # a source file changed
    s = runs(solver(set()))
    assert sorted(called) == ids and not s.skipped
    assert load_case(rd, "c4")["rerun_reason"] == "identity changed: build"


def test_record_without_identity_reruns(tmp_path):
    rd = tmp_path / "r"
    called = []

    async def solve(ctx):
        called.append(ctx.case_id)
        return CaseResult(case_id=ctx.case_id, status="accepted", config_digest=CFG, sandbox_digest="ev",
                          row=_row(ctx.case_id))

    asyncio.run(run_cases(["a"], solve, rd, 1, 5, config_digest=CFG))  # old-style checkpoint, no identity
    asyncio.run(run_cases(["a"], solve, rd, 1, 5, config_digest=CFG, case_identity=lambda c: {"build": "b"}))
    assert called == ["a", "a"] and load_case(rd, "a")["rerun_reason"] == "no identity stored"
