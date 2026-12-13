"""Usage meter: one record per model or advisor call; aggregates for the usage report.

Thread-safe and async-safe (a lock around plain list operations; no awaits inside).
Cached replies count as calls and cached calls, but add no tokens and no cost.
Failed calls count as calls and errors.
"""
from __future__ import annotations

import json
import math
import threading
from typing import Any

from orchestrate.contracts.llm import Usage

_TOKEN_FIELDS = ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_tokens", "image_tokens")


def _empty() -> dict[str, Any]:
    return {"calls": 0, "cached_calls": 0, "errors": 0, **{f: 0 for f in _TOKEN_FIELDS},
            "cost_usd": 0.0, "latency_s": 0.0}


def _pct(values: list[float], q: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    i = max(0, min(len(s) - 1, math.ceil(q * len(s)) - 1))  # nearest-rank
    return round(s[i], 3)


def _aggregate(records: list[dict[str, Any]]) -> dict[str, Any]:
    out = _empty()
    lat: list[float] = []
    for r in records:
        out["calls"] += 1
        out["latency_s"] += r["latency_s"]
        if r["error"]:
            out["errors"] += 1
            continue
        if r["cached"]:
            out["cached_calls"] += 1
            continue
        lat.append(r["latency_s"])
        for f in _TOKEN_FIELDS:
            out[f] += r["usage"][f]
        out["cost_usd"] += r["usage"]["cost_usd"]
    out["cost_usd"] = round(out["cost_usd"], 8)
    out["latency_s"] = round(out["latency_s"], 3)
    out["latency_p50_s"] = _pct(lat, 0.50)
    out["latency_p95_s"] = _pct(lat, 0.95)
    return out


class UsageMeter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._records: list[dict[str, Any]] = []

    @classmethod
    def from_records(cls, records: list[dict[str, Any]]) -> "UsageMeter":
        m = cls()
        m._records = [dict(r) for r in records]
        return m

    def record(self, provider: str, model: str, purpose: str, case_id: str | None, usage: Usage,
               latency_s: float, cached: bool = False) -> None:
        rec = {"provider": provider, "model": model, "purpose": purpose, "case_id": case_id,
               "usage": usage.model_dump(), "latency_s": float(latency_s), "cached": bool(cached),
               "error": None}
        with self._lock:
            self._records.append(rec)

    def record_error(self, provider: str, model: str, purpose: str, case_id: str | None,
                     error: str, latency_s: float) -> None:
        rec = {"provider": provider, "model": model, "purpose": purpose, "case_id": case_id,
               "usage": Usage().model_dump(), "latency_s": float(latency_s), "cached": False,
               "error": error[:300]}
        with self._lock:
            self._records.append(rec)

    def records(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(r) for r in self._records]

    def _select(self, key: str) -> dict[str, list[dict[str, Any]]]:
        groups: dict[str, list[dict[str, Any]]] = {}
        for r in self.records():
            k = f"{r['provider']}/{r['model']}" if key == "model" else str(r[key])
            groups.setdefault(k, []).append(r)
        return groups

    def totals(self) -> dict[str, Any]:
        return _aggregate(self.records())

    def per_case(self, case_id: str | None) -> dict[str, Any]:
        return _aggregate([r for r in self.records() if r["case_id"] == case_id])

    def per_model(self) -> dict[str, dict[str, Any]]:
        return {k: _aggregate(v) for k, v in sorted(self._select("model").items())}

    def per_purpose(self) -> dict[str, dict[str, Any]]:
        return {k: _aggregate(v) for k, v in sorted(self._select("purpose").items())}

    def to_json(self) -> dict[str, Any]:
        cases = {k: _aggregate(v) for k, v in sorted(self._select("case_id").items()) if k != "None"}
        return {"overall": self.totals(), "per_model": self.per_model(),
                "per_purpose": self.per_purpose(), "per_case": cases}

    def dumps(self) -> str:
        return json.dumps(self.to_json(), indent=1, sort_keys=True)


# ---------------------------------------------------------------- reconciliation (Phase 5.7 MEDIUM-3)
#
# The runner keeps usage records in memory and writes them (usage_records.jsonl, usage.json) only when
# the session ends. An abrupt kill keeps the accepted case files and traces but loses that session's
# usage, and a resume skips the accepted cases, so their usage is never written. Reconciliation finds
# this gap from what is on disk: every agent model call is also in the case trace ("assistant" event
# with the provider usage, "llm_error" / "llm_capability" event for a failed call), so the per-case
# agent usage can be rebuilt from the traces and compared with the persisted records.
# Advisor calls (purpose "advisor") are not in the traces; they are reported, not reconciled.

_COMPARED = ("calls", "cached_calls", "errors", *_TOKEN_FIELDS)
_COST_TOLERANCE = 1e-6


def _trace_records(path) -> list[dict[str, Any]]:
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            e = json.loads(line)
            kind = e.get("kind") or e.get("event")
            if kind == "assistant":
                u = {f: 0 for f in _TOKEN_FIELDS} | {"cost_usd": 0.0} | (e.get("usage") or {})
                out.append({"usage": u, "cached": bool(e.get("cached")), "error": None,
                            "latency_s": float(e.get("latency_s") or 0.0)})
            elif kind in ("llm_error", "llm_capability"):  # llm_capability: the forced tool_choice call failed
                out.append({"usage": Usage().model_dump(), "cached": False, "error": kind, "latency_s": 0.0})
    return out


def trace_usage(run_dir) -> dict[str, dict[str, Any]]:
    """Agent usage per case rebuilt from runs/<id>/traces/*.jsonl (all attempts)."""
    from pathlib import Path
    return {p.stem: _aggregate(_trace_records(p)) for p in sorted(Path(run_dir, "traces").glob("*.jsonl"))}


def _gap(a: dict[str, Any], b: dict[str, Any]) -> dict[str, list]:
    g = {k: [a[k], b[k]] for k in _COMPARED if a[k] != b[k]}
    if abs(a["cost_usd"] - b["cost_usd"]) > _COST_TOLERANCE:
        g["est_cost_usd"] = [a["cost_usd"], b["cost_usd"]]
    return g


def reconcile(run_dir) -> dict[str, Any]:
    """Compare the agent usage in the traces with the persisted usage records and usage.json.

    Returns {"ok", "traces", "records", "per_case_gaps" (case -> field -> [traces, records]), "problems",
    "notes"}. Token counts must match exactly; cost (an estimate from the configured price table) within
    1e-6 USD. A mismatch means the persisted usage is incomplete: use a fresh complete run."""
    from pathlib import Path
    run_dir = Path(run_dir)
    problems: list[str] = []
    notes: list[str] = []
    rec_path = run_dir / "usage_records.jsonl"
    records = ([json.loads(x) for x in rec_path.read_text(encoding="utf-8").splitlines() if x.strip()]
               if rec_path.is_file() else [])
    agent = [r for r in records if r.get("purpose") == "agent"]
    other = len(records) - len(agent)
    if other:
        notes.append(f"{other} non-agent (advisor) call record(s) are not in the traces and are not reconciled")
    from_traces = trace_usage(run_dir)
    by_case: dict[str, list] = {}
    for r in agent:
        by_case.setdefault(str(r.get("case_id")), []).append(r)
    gaps = {}
    for cid in sorted(set(from_traces) | set(by_case)):
        t = from_traces.get(cid) or _aggregate([])
        g = _gap(t, _aggregate(by_case.get(cid, [])))
        if g:
            gaps[cid] = g
    if gaps:
        problems.append(f"agent usage differs from the traces in {len(gaps)} case(s): "
                        + ", ".join(sorted(gaps)[:10]) + (" ..." if len(gaps) > 10 else ""))
    uj = run_dir / "usage.json"
    if uj.is_file():
        persisted = json.loads(uj.read_text(encoding="utf-8")).get("overall", {})
        rebuilt = _aggregate(records)
        diff = {k: [persisted.get(k), rebuilt[k]] for k in _COMPARED if persisted.get(k) != rebuilt[k]}
        if diff:
            problems.append(f"usage.json overall differs from usage_records.jsonl: {diff}")
    elif records or any(v["calls"] for v in from_traces.values()):
        problems.append("usage.json is missing")
    t_all = _aggregate([r for p in sorted(Path(run_dir, "traces").glob("*.jsonl")) for r in _trace_records(p)])
    keep = ("calls", "cached_calls", "errors", "input_tokens", "output_tokens", "cost_usd")
    summary = lambda a: {("est_cost_usd" if k == "cost_usd" else k): a[k] for k in keep}  # noqa: E731
    return {"ok": not problems, "traces": summary(t_all), "records": summary(_aggregate(agent)),
            "per_case_gaps": gaps, "problems": problems, "notes": notes}


def main(argv: list[str] | None = None) -> int:
    """python -m orchestrate.llm.usage <run_dir> ...: reconcile each run; exit 1 on any mismatch."""
    import sys
    ok = True
    for d in (argv if argv is not None else sys.argv[1:]):
        r = reconcile(d)
        ok &= r["ok"]
        print(json.dumps({"run_dir": str(d), **r}, indent=1))
        print(f"{'MATCH' if r['ok'] else 'MISMATCH'}: {d} (cost is an estimate from the configured price table)")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
