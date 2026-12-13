"""Run orchestrator: bounded concurrency, per-case time-out, atomic checkpoints, resume.

Run directory (CONTRACTS.md section 5):
    runs/<run_id>/run.json, usage.json, cases/<case_id>.json, traces/<case_id>.jsonl, output.csv

The runner never makes a plan row itself: a case is `accepted` only when `solve` returns an
accepted result that carries a row. `output.csv` is written by the caller with `collect_rows`
(which raises while any case is not accepted).
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import threading
import time
import traceback
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel

from orchestrate.contracts.plan import OutputRow

__all__ = ["CaseContext", "CaseResult", "RunSummary", "IncompleteRunError", "run_cases", "collect_rows",
           "load_case", "atomic_write_json", "git_commit"]


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


def _jsonable(x: Any) -> Any:
    if isinstance(x, BaseModel):
        return x.model_dump(mode="json")
    return x


def atomic_write_json(path: Path, obj: Any) -> None:
    """Write JSON to a temporary file in the same directory, fsync, then os.replace."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")
    data = json.dumps(obj, ensure_ascii=False, indent=1, default=str)
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        for attempt in range(6):  # Windows: a reader or scanner may hold the target briefly
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if attempt == 5:
                    raise
                time.sleep(0.05 * (attempt + 1))
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


def git_commit(cwd: Path | None = None) -> str | None:
    try:
        out = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(cwd or Path(__file__).resolve().parent),
                             capture_output=True, text=True, timeout=10)
        return out.stdout.strip() or None if out.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


@dataclass
class CaseResult:
    """What `solve` returns. `row` is the assembled OutputRow of an accepted plan (never code-made)."""

    case_id: str
    status: Literal["accepted", "failed"]
    config_digest: str
    sandbox_digest: str
    row: OutputRow | dict | None = None
    draft: Any = None  # accepted PlanDraft (model or dict)
    error: str | None = None
    detail: dict = field(default_factory=dict)  # verdict history, surfaced ids, tool calls, turns, usage


@dataclass
class RunSummary:
    run_id: str
    run_dir: Path
    case_ids: list[str]
    accepted: list[str]
    failed: dict[str, str]  # case_id -> error (resumable)
    skipped: list[str]  # accepted in an earlier session with matching digests
    cancelled: bool
    wall_s: float

    @property
    def all_accepted(self) -> bool:
        return not self.failed and set(self.accepted) == set(self.case_ids)

    def to_dict(self) -> dict:
        return {"run_id": self.run_id, "run_dir": str(self.run_dir), "case_ids": self.case_ids,
                "accepted": self.accepted, "failed": self.failed, "skipped": self.skipped,
                "cancelled": self.cancelled, "wall_s": round(self.wall_s, 3), "all_accepted": self.all_accepted}


class IncompleteRunError(RuntimeError):
    def __init__(self, missing: dict[str, str]) -> None:
        super().__init__("cases not accepted: " + ", ".join(f"{k} ({v})" for k, v in missing.items()))
        self.missing = missing


def _case_path(run_dir: Path, case_id: str) -> Path:
    return Path(run_dir) / "cases" / f"{case_id}.json"


def load_case(run_dir: Path, case_id: str) -> dict | None:
    p = _case_path(run_dir, case_id)
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        return {"case_id": case_id, "status": "corrupt"}


class CaseContext:
    """Handed to `solve`. Thread-safe: `checkpoint` and `trace` may be called from worker threads."""

    def __init__(self, case_id: str, run_dir: Path, attempt: int, config_digest: str,
                 previous: dict | None, record: dict) -> None:
        self.case_id = case_id
        self.run_dir = Path(run_dir)
        self.attempt = attempt
        self.config_digest = config_digest
        self.previous = previous  # checkpoint of the earlier session (failed / interrupted), if any
        self._record = record
        self._lock = threading.Lock()
        self._trace_path = self.run_dir / "traces" / f"{case_id}.jsonl"
        self._trace_path.parent.mkdir(parents=True, exist_ok=True)

    def checkpoint(self, data: dict) -> None:
        """Merge `data` into the case state and write the case file atomically (status `running`)."""
        with self._lock:
            self._record.setdefault("state", {}).update(json.loads(json.dumps(data, default=str)))
            self._record["updated_at"] = _now()
            atomic_write_json(_case_path(self.run_dir, self.case_id), self._record)

    def trace(self, event: dict) -> None:
        line = json.dumps({"ts": _now(), "attempt": self.attempt, **event}, ensure_ascii=False, default=str)
        with self._lock, open(self._trace_path, "a", encoding="utf-8", newline="") as f:
            f.write(line + "\n")

    def _write(self, **update: Any) -> None:
        with self._lock:
            self._record.update(update)
            self._record["updated_at"] = _now()
            atomic_write_json(_case_path(self.run_dir, self.case_id), self._record)


def _resumable_ok(prev: dict | None, config_digest: str, sandbox_digest: Callable[[str], str] | None,
                  case_id: str, identity: dict | None = None, check_identity: bool = False) -> tuple[bool, str | None]:
    """(reuse the accepted row?, why not). `identity` = this run's identity of the case (build,
    config, evidence, media); with `check_identity`, the stored identity must be equal."""
    if not prev:
        return False, None
    if prev.get("status") != "accepted" or prev.get("row") is None:
        return False, f"previous status {prev.get('status')}"
    if prev.get("config_digest") != config_digest:
        return False, "identity changed: config"
    if check_identity:
        old = prev.get("identity")
        if identity is None:
            return False, "identity not computable"
        if not isinstance(old, dict):
            return False, "no identity stored"
        changed = sorted(k for k in set(old) | set(identity) if old.get(k) != identity.get(k))
        if changed:
            return False, "identity changed: " + ", ".join(changed)
    if sandbox_digest is not None:
        try:
            if prev.get("sandbox_digest") != sandbox_digest(case_id):
                return False, "identity changed: evidence"
        except Exception:  # noqa: BLE001 - cannot confirm: re-run
            return False, "evidence digest not computable"
    return True, None


async def run_cases(case_ids: list[str], solve: Callable[[CaseContext], Awaitable[CaseResult]], run_dir: Path,
                    concurrency: int, case_timeout_s: float, *, config_digest: str = "",
                    sandbox_digest: Callable[[str], str] | None = None, meter: Any = None,
                    run_meta: dict | None = None,
                    case_identity: Callable[[str], dict] | None = None) -> RunSummary:
    """Solve every case with at most `concurrency` in flight and a wall-clock limit per case.

    Resume: a case whose file is `accepted` with the same config digest (and the same sandbox digest,
    when `sandbox_digest(case_id)` is given, and the same identity dict when `case_identity(case_id)`
    is given) is skipped. Failed, interrupted, stale or corrupt cases run again; the case file keeps
    the new `identity` and, on a rerun, `rerun_reason` (which identity keys changed) and
    `previous_identity`. On cancellation (KeyboardInterrupt under asyncio.run) in-flight cases are recorded as
    failed (`CANCELLED`), run.json and usage.json are written, and the cancellation propagates.
    """
    if len(set(case_ids)) != len(case_ids):
        raise ValueError("duplicate case ids")
    if concurrency < 1 or case_timeout_s <= 0:
        raise ValueError("concurrency must be >= 1 and case_timeout_s > 0")
    run_dir = Path(run_dir)
    (run_dir / "cases").mkdir(parents=True, exist_ok=True)
    (run_dir / "traces").mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    started = _now()

    run_json_path = run_dir / "run.json"
    try:
        run_info = json.loads(run_json_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        run_info = {}
    run_info.update({"run_id": run_dir.name, "git_commit": git_commit(), "config_digest": config_digest,
                     "case_ids": list(case_ids), "concurrency": concurrency, "case_timeout_s": case_timeout_s,
                     **(run_meta or {})})
    run_info.setdefault("started_at", started)
    run_info["ended_at"] = None
    sessions = run_info.setdefault("sessions", [])
    session = {"started_at": started, "ended_at": None, "cancelled": False}
    sessions.append(session)
    atomic_write_json(run_json_path, run_info)

    sem = asyncio.Semaphore(concurrency)
    accepted: list[str] = []
    failed: dict[str, str] = {}
    skipped: list[str] = []

    async def one(case_id: str) -> None:
        prev = load_case(run_dir, case_id)
        identity = None
        if case_identity is not None:
            try:
                identity = case_identity(case_id)
            except Exception:  # noqa: BLE001 - cannot confirm: re-run
                identity = None
        ok, why = _resumable_ok(prev, config_digest, sandbox_digest, case_id, identity, case_identity is not None)
        if ok:
            skipped.append(case_id)
            accepted.append(case_id)
            return
        async with sem:
            attempt = int((prev or {}).get("attempts", 0)) + 1
            history = list((prev or {}).get("history", []))
            record = {"case_id": case_id, "status": "running", "attempts": attempt, "config_digest": config_digest,
                      "sandbox_digest": None, "started_at": _now(), "ended_at": None, "wall_s": None,
                      "error": None, "row": None, "draft": None, "detail": {}, "state": {}, "history": history,
                      "identity": identity, "rerun_reason": why,
                      "previous_identity": (prev or {}).get("identity") if why else None}
            ctx = CaseContext(case_id, run_dir, attempt, config_digest,
                              prev if prev and prev.get("status") != "accepted" else None, record)
            ctx._write()
            ctx.trace({"event": "case_start", "attempt": attempt})
            c0 = time.monotonic()
            status, error, result = "failed", None, None
            try:
                result = await asyncio.wait_for(solve(ctx), timeout=case_timeout_s)
                if not isinstance(result, CaseResult) or result.case_id != case_id:
                    error = "BAD_RESULT: solve returned no CaseResult for this case"
                elif result.config_digest != config_digest:
                    error = "CONFIG_DIGEST_MISMATCH"
                elif result.status == "accepted" and result.row is None:
                    error = "ACCEPTED_WITHOUT_ROW"
                elif result.status == "accepted":
                    status = "accepted"
                else:
                    error = result.error or "FAILED"
            except asyncio.TimeoutError:
                error = f"TIMEOUT after {case_timeout_s}s"
            except asyncio.CancelledError:
                _finish(ctx, record, "failed", "CANCELLED", None, c0)
                ctx.trace({"event": "case_cancelled"})
                raise
            except Exception as e:  # noqa: BLE001 - a case failure never stops the run
                error = f"{type(e).__name__}: {e}"
                ctx.trace({"event": "case_exception", "error": error, "traceback": traceback.format_exc()})
            _finish(ctx, record, status, error, result, c0)
            ctx.trace({"event": "case_end", "status": status, "error": error})
            if status == "accepted":
                accepted.append(case_id)
            else:
                failed[case_id] = error or "FAILED"

    tasks = [asyncio.create_task(one(cid), name=f"case:{cid}") for cid in case_ids]
    cancelled = False
    try:
        await asyncio.gather(*tasks)
    except (asyncio.CancelledError, KeyboardInterrupt):
        cancelled = True
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        raise
    finally:
        session["ended_at"] = run_info["ended_at"] = _now()
        session["cancelled"] = cancelled
        run_info["status"] = "cancelled" if cancelled else (
            "complete" if set(accepted) == set(case_ids) else "incomplete")
        atomic_write_json(run_json_path, run_info)
        if meter is not None:
            usage = _merged_usage(run_dir, meter)
            atomic_write_json(run_dir / "usage.json", usage)
    order = {c: i for i, c in enumerate(case_ids)}
    return RunSummary(run_id=run_dir.name, run_dir=run_dir, case_ids=list(case_ids),
                      accepted=sorted(accepted, key=order.__getitem__),
                      failed={c: failed[c] for c in sorted(failed, key=order.__getitem__)},
                      skipped=sorted(skipped, key=order.__getitem__), cancelled=False,
                      wall_s=time.monotonic() - t0)


def _finish(ctx: CaseContext, record: dict, status: str, error: str | None, result: CaseResult | None,
            c0: float) -> None:
    upd: dict[str, Any] = {"status": status, "error": error, "ended_at": _now(), "wall_s": round(time.monotonic() - c0, 3)}
    if result is not None and isinstance(result, CaseResult):
        upd.update({"sandbox_digest": result.sandbox_digest, "detail": _jsonable(result.detail) or {}})
        if status == "accepted":
            upd["row"] = _jsonable(result.row)
            upd["draft"] = _jsonable(result.draft)
    record["history"] = list(record.get("history", [])) + [
        {"attempt": record["attempts"], "status": upd["status"], "error": upd["error"],
         "started_at": record["started_at"], "ended_at": upd["ended_at"]}]
    ctx._write(**upd)


def _merged_usage(run_dir: Path, meter: Any) -> dict:
    """usage.json covers every session of the run: this session's raw records are appended to
    usage_records.jsonl (append-only) and the totals are rebuilt from all records."""
    if not hasattr(meter, "records"):
        usage = meter.to_json()
        return json.loads(usage) if isinstance(usage, str) else usage
    path = run_dir / "usage_records.jsonl"
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        for r in meter.records():
            f.write(json.dumps(r, default=str) + "\n")
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return type(meter).from_records(records).to_json()


def collect_rows(run_dir: Path, case_ids: list[str]) -> list[OutputRow]:
    """Accepted rows in request order; raises IncompleteRunError listing every case not accepted."""
    rows: list[OutputRow] = []
    missing: dict[str, str] = {}
    for cid in case_ids:
        rec = load_case(run_dir, cid)
        if rec is None:
            missing[cid] = "not run"
        elif rec.get("status") != "accepted" or not rec.get("row"):
            missing[cid] = f"{rec.get('status')}: {rec.get('error')}"
        else:
            rows.append(OutputRow(**rec["row"]))
    if missing:
        raise IncompleteRunError(missing)
    return rows
