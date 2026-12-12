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
