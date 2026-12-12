"""Per-case evidence ledger (append-only).

Entries:
- surface: source ids the model has seen, with who surfaced them ("dossier" or a tool call id)
- D<n>: DerivedValue (computed by code)
- M<n>: media observation (dict from the media tool)
- J<n>: Judgment (recorded by the model)

Nothing is ever removed or changed. `to_jsonl` writes every entry in append order.
"""
from __future__ import annotations

import json
import threading
from collections.abc import Iterable
from typing import Any

from orchestrate.contracts.metrics import DerivedValue
from orchestrate.contracts.obligations import Judgment

__all__ = ["Ledger", "LedgerError"]


class LedgerError(KeyError):
    """Unknown ledger id."""


class Ledger:
    def __init__(self, case_id: str | None = None) -> None:
        self.case_id = case_id
        self._lock = threading.Lock()
        self._entries: list[dict[str, Any]] = []
        self._surfaced: dict[str, list[str]] = {}  # source_id -> who surfaced it (first first)
        self._values: dict[str, DerivedValue] = {}
        self._observations: dict[str, dict] = {}
        self._judgments: dict[str, Judgment] = {}

    # ---- surfaced source ids -------------------------------------------------
    def surface(self, source_ids: Iterable[str], by: str) -> None:
        ids = [s for s in dict.fromkeys(source_ids) if s]
        if not ids:
            return
        with self._lock:
            for sid in ids:
                who = self._surfaced.setdefault(sid, [])
                if by not in who:
                    who.append(by)
            self._entries.append({"kind": "surface", "by": by, "source_ids": ids})

    def surfaced(self) -> set[str]:
        with self._lock:
            return set(self._surfaced)

    def surfaced_by(self, source_id: str) -> list[str]:
        with self._lock:
            return list(self._surfaced.get(source_id, []))

    # ---- derived values ------------------------------------------------------
    def add_value(self, v: DerivedValue) -> str:
        with self._lock:
            vid = f"D{len(self._values) + 1}"
            stored = v.model_copy(update={"value_id": vid}, deep=True)
            self._values[vid] = stored
            self._entries.append({"kind": "value", "id": vid, "value": stored.model_dump(mode="json")})
            return vid

    def value(self, value_id: str) -> DerivedValue:
        with self._lock:
            try:
                return self._values[value_id].model_copy(deep=True)
            except KeyError:
                raise LedgerError(value_id) from None

    def values(self) -> list[DerivedValue]:
        with self._lock:
            return [v.model_copy(deep=True) for v in self._values.values()]

    # ---- media observations --------------------------------------------------
    def add_observation(self, obs: dict) -> str:
        with self._lock:
            mid = f"M{len(self._observations) + 1}"
            stored = json.loads(json.dumps(obs, default=str))  # detached, JSON-safe copy
            self._observations[mid] = stored
            self._entries.append({"kind": "observation", "id": mid, "observation": stored})
            return mid

    def observation(self, obs_id: str) -> dict:
        with self._lock:
            try:
                return json.loads(json.dumps(self._observations[obs_id]))
            except KeyError:
                raise LedgerError(obs_id) from None

    # ---- judgments -----------------------------------------------------------
    def add_judgment(self, j: Judgment) -> str:
        with self._lock:
            jid = f"J{len(self._judgments) + 1}"
            stored = j.model_copy(update={"judgment_id": jid}, deep=True)
            self._judgments[jid] = stored
            self._entries.append({"kind": "judgment", "id": jid, "judgment": stored.model_dump(mode="json")})
            return jid

    def judgments(self) -> list[Judgment]:
        with self._lock:
            return [j.model_copy(deep=True) for j in self._judgments.values()]

    # ---- ids and export ------------------------------------------------------
    def has(self, ledger_id: str) -> bool:
        with self._lock:
            return ledger_id in self._values or ledger_id in self._observations or ledger_id in self._judgments

    def ids(self) -> set[str]:
        with self._lock:
            return set(self._values) | set(self._observations) | set(self._judgments)

    def to_jsonl(self) -> str:
        with self._lock:
            lines = [json.dumps(e, ensure_ascii=False, separators=(",", ":"), sort_keys=False) for e in self._entries]
        return "".join(line + "\n" for line in lines)
