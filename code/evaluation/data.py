"""Independent, read-only view of a dataset folder for the evaluator (Track E).

Plain `sqlite3` (URI `mode=ro`) and `csv` only. No import of the agent's gateway, calc, verify,
solver or obligations packages: this is the second code path that checks the first one.
All money and rates are exact `Fraction`s; display rounding never decides a check.
"""
from __future__ import annotations

import csv
import re
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

from .oracle_v2.evidence import is_dashboard_export

TABLES = {
    "ab_tests": "ab_tests",
    "ad_limits": "ad_limits",
    "ads": "ads",
    "case_scopes": "case_scopes",
    "delivery_report": "delivery_report",
    "outcome_reports": "outcome_reports",
    "secondary_reports": "secondary_reports",
    "video_segment_metrics": "video_segment_metrics",
}

ID_PATTERN = re.compile(
    r"\b(outcome-report|secondary-report|ad-limit|ab-test|video-segment|delivery|scope|ad|case|campaign|arm)_\d+\b"
)
PARTIAL_MARKERS = ("partial export", "is incomplete")


def frac(x: Any) -> Fraction | None:
    """Exact value of a stored number (REAL read through its shortest decimal text)."""
    if x is None:
        return None
    if isinstance(x, Fraction):
        return x
    if isinstance(x, float):
        return Fraction(Decimal(repr(x)))
    return Fraction(Decimal(str(x)))


def id_num(source_id: str) -> int:
    m = re.search(r"(\d+)$", source_id or "")
    return int(m.group(1)) if m else -1


def half_up(x: Fraction, places: int = 2) -> Decimal:
    q = Decimal(1).scaleb(-places)
    return (Decimal(x.numerator) / Decimal(x.denominator)).quantize(q, rounding="ROUND_HALF_UP")


def _connect(path: Path):
    import sqlite3

    uri = path.resolve().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    return con


def read_requests(path: Path) -> list[dict[str, str]]:
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


@dataclass
class CellView:
    """Recomputed facts of one (scope, ad) population at the case cutoff."""

    scope_id: str | None
    ad_id: str | None
    delivery_ids: list[str]
    spend: Fraction
    outcome_rows: list[dict | None]  # current outcome row per delivery (None = missing)
    secondary_rows: list[dict | None]
    outcomes: int | None  # confirmed qualifying count, None unless confirmed
    outcome_status: str
    secondary_num: int | None
    secondary_den: int | None
    secondary_status: str
    secondary_rate: Fraction | None
    meets_limit: bool | None
    contested: list[str] = field(default_factory=list)
    settles_on: str | None = None

    @property
    def key(self) -> tuple[str | None, str | None]:
        return (self.scope_id, self.ad_id)


def meets(num: int, den: int, op: str, limit: Fraction) -> bool:
    """Exact cross-multiplication: 100*num vs limit*den. Equality passes."""
    lhs, rhs = 100 * num, limit * den
    if op == "<=":
        return lhs <= rhs
    if op == ">=":
        return lhs >= rhs
    raise ValueError(f"unknown operator {op!r}")


def _status(rows: list[dict | None], value_key: str) -> str:
    if not rows or all(r is None for r in rows):
        return "unavailable"
    if any(r is not None and r[value_key] is None for r in rows):
        return "pending"
    if any(r is None for r in rows):
        return "unavailable"
    return "confirmed"


class DatasetView:
    """All eight tables, loaded once, read-only."""

    def __init__(self, root: Path):
        self.root = Path(root)
        data: dict[str, list[dict]] = {}
        for name, table in TABLES.items():
            con = _connect(self.root / f"{name}.sqlite")
            try:
                data[name] = [dict(r) for r in con.execute(f"select * from {table}")]
            finally:
                con.close()
        self.raw = data
        self.ads = {r["ad_id"]: r for r in data["ads"]}
        self.scopes = {r["scope_id"]: r for r in data["case_scopes"]}
        self.deliveries = {r["delivery_id"]: r for r in data["delivery_report"]}
        self.outcomes = {r["report_id"]: r for r in data["outcome_reports"]}
        self.secondaries = {r["report_id"]: r for r in data["secondary_reports"]}
        self.limits = {r["limit_id"]: r for r in data["ad_limits"]}
        self.segments = {r["segment_report_id"]: r for r in data["video_segment_metrics"]}
        self.ab_rows: dict[str, list[dict]] = defaultdict(list)
        for r in data["ab_tests"]:
            self.ab_rows[r["comparison_id"]].append(r)
        self.scopes_of_case: dict[str, list[str]] = defaultdict(list)
        for s in data["case_scopes"]:
            if s["case_id"] is not None:
                self.scopes_of_case[s["case_id"]].append(s["scope_id"])
        self.deliveries_of_scope: dict[str, list[str]] = defaultdict(list)
        for d in sorted(data["delivery_report"], key=lambda d: (d["delivery_date"], id_num(d["delivery_id"]))):
            self.deliveries_of_scope[d["scope_id"]].append(d["delivery_id"])
        self.outcomes_of: dict[str, list[dict]] = defaultdict(list)
        for r in data["outcome_reports"]:
            self.outcomes_of[r["delivery_id"]].append(r)
        self.secondaries_of: dict[str, list[dict]] = defaultdict(list)
        for r in data["secondary_reports"]:
            self.secondaries_of[r["delivery_id"]].append(r)
        self.limits_of: dict[tuple[str, str], list[dict]] = defaultdict(list)
        for r in data["ad_limits"]:
            self.limits_of[(r["scope_id"], r["ad_id"])].append(r)
        self.segments_of: dict[str, list[dict]] = defaultdict(list)
        for r in data["video_segment_metrics"]:
            self.segments_of[r["delivery_id"]].append(r)
        briefs = self.root / "campaign_briefs"
        self.brief_names = {p.stem for p in briefs.glob("*.md")} if briefs.is_dir() else set()

    # ---- case membership -------------------------------------------------------------------
    def case_scope_ids(self, case_id: str) -> list[str]:
        return list(self.scopes_of_case.get(case_id, []))

    def case_delivery_ids(self, request: dict) -> set[str]:
        """Deliveries of the case scopes plus peer deliveries of the campaign (scope without case)."""
        cid, camp = request["case_id"], request["campaign_id"]
        out: set[str] = set()
        for sid in self.case_scope_ids(cid):
            out.update(self.deliveries_of_scope.get(sid, []))
        for d in self.deliveries.values():
            s = self.scopes.get(d["scope_id"])
            ad = self.ads.get(d["ad_id"])
            if s is not None and s["case_id"] is None and ad is not None and ad["campaign_id"] == camp:
                out.add(d["delivery_id"])
        return out

    def source_date(self, source_id: str) -> str | None:
        """Publication date of a row (None for timeless ids such as scope, ad, case)."""
        if source_id in self.outcomes:
            return self.outcomes[source_id]["reported_on"]
        if source_id in self.secondaries:
            return self.secondaries[source_id]["reported_on"]
        if source_id in self.limits:
            return self.limits[source_id]["reported_on"]
        if source_id in self.segments:
            return self.segments[source_id]["reported_on"]
        if source_id in self.deliveries:
            return self.deliveries[source_id]["delivery_date"]
        if source_id in self.ab_rows:
            return max(r["reported_on"] for r in self.ab_rows[source_id])
        return None

    def exists(self, source_id: str, requests_by_id: dict[str, dict] | None = None) -> bool:
        if source_id in self.outcomes or source_id in self.secondaries or source_id in self.limits:
            return True
        if source_id in self.segments or source_id in self.deliveries or source_id in self.ab_rows:
            return True
        if source_id in self.scopes or source_id in self.ads:
            return True
        if requests_by_id is not None and source_id in requests_by_id:
            return True
        if source_id.startswith("campaign_") and any(a["campaign_id"] == source_id for a in self.ads.values()):
            return True
        return source_id in self.brief_names

    def belongs(self, source_id: str, request: dict, case_deliveries: set[str]) -> bool:
        """True when the row is part of this case's evidence."""
        cid, camp = request["case_id"], request["campaign_id"]
        if source_id == cid or source_id == camp:
            return True
        if source_id in self.brief_names:
            return True
        if source_id in self.scopes:
            s = self.scopes[source_id]
            if s["case_id"] == cid:
                return True
            return s["case_id"] is None and any(
                d in case_deliveries for d in self.deliveries_of_scope.get(source_id, [])
            )
        if source_id in self.ads:
            return self.ads[source_id]["campaign_id"] == camp
        if source_id in self.deliveries:
            return source_id in case_deliveries
        for table in (self.outcomes, self.secondaries, self.segments):
            if source_id in table:
                return table[source_id]["delivery_id"] in case_deliveries
        if source_id in self.limits:
            return self.scopes.get(self.limits[source_id]["scope_id"], {}).get("case_id") == cid
        if source_id in self.ab_rows:
            return any(r["delivery_id"] in case_deliveries for r in self.ab_rows[source_id])
        return False

    # ---- snapshots -------------------------------------------------------------------------
    @staticmethod
    def current(rows: list[dict], as_of: str) -> tuple[dict | None, bool]:
        """Latest visible snapshot (reported_on <= as_of). Returns (row, contested)."""
        vis = [r for r in rows if r["reported_on"] <= as_of]
        if not vis:
            return None, False
        top = max(r["reported_on"] for r in vis)
        same = [r for r in vis if r["reported_on"] == top]
        same.sort(key=lambda r: id_num(r["report_id"]))
        vals = {tuple((k, r[k]) for k in ("count", "numerator", "denominator") if k in r) for r in same}
        return same[-1], len(vals) > 1

    @staticmethod
    def settled_first(rows: list[dict], as_of: str) -> list[dict]:
        """harness-v2.1 rule (same predicate as the oracle, oracle_v2.evidence): an operational
        dashboard export row is not the current count when a visible settled row is in `rows`."""
        if any(r["reported_on"] <= as_of and not is_dashboard_export(r) for r in rows):
            return [r for r in rows if not is_dashboard_export(r)]
        return rows

    def current_outcome(self, delivery_id: str, event: str, as_of: str,
                        settled: bool = False) -> tuple[dict | None, bool]:
        """settled=False: newest visible row (harness v1/v2); True: harness-v2.1 settled_first rule."""
        rows = [r for r in self.outcomes_of.get(delivery_id, []) if r["event"] == event and r["stage"] == "outcome"]
        return self.current(self.settled_first(rows, as_of) if settled else rows, as_of)

    def current_secondary(self, delivery_id: str, metric: str, as_of: str, window_days: int | None = None):
        rows = [r for r in self.secondaries_of.get(delivery_id, []) if r["metric"] == metric]
        if window_days is not None:
            rows = [r for r in rows if r["window_days"] == window_days]
        return self.current(rows, as_of)

    def in_force_limit(self, scope_id: str, ad_id: str, as_of: str) -> dict | None:
        rows = [
            r for r in self.limits_of.get((scope_id, ad_id), [])
            if r["reported_on"] <= as_of and r["effective_on"] <= as_of
        ]
        if not rows:
            return None
        return max(rows, key=lambda r: (r["effective_on"], r["reported_on"], id_num(r["limit_id"])))

    def announced_limits(self, scope_id: str, ad_id: str, as_of: str) -> list[dict]:
        """Visible but not yet in force (reported_on <= as_of < effective_on)."""
        return [
            r for r in self.limits_of.get((scope_id, ad_id), [])
            if r["reported_on"] <= as_of < r["effective_on"]
        ]

    # ---- cells ---------------------------------------------------------------------------
    def cell_deliveries(self, scope_id: str, ad_id: str, as_of: str) -> list[str]:
        return [
            d for d in self.deliveries_of_scope.get(scope_id, [])
            if self.deliveries[d]["ad_id"] == ad_id and self.deliveries[d]["delivery_date"] <= as_of
        ]

    def case_cells(self, request: dict) -> list[tuple[str, str]]:
        as_of = request["as_of"]
        cells: list[tuple[str, str]] = []
        for sid in self.case_scope_ids(request["case_id"]):
            for d in self.deliveries_of_scope.get(sid, []):
                row = self.deliveries[d]
                key = (sid, row["ad_id"])
                if row["delivery_date"] <= as_of and key not in cells:
                    cells.append(key)
        return cells

    def population(
        self,
        request: dict,
        delivery_ids: list[str],
        scope_id: str | None = None,
        ad_id: str | None = None,
        metric: str | None = None,
        operator: str | None = None,
        limit: Fraction | None = None,
        window_days: int | None = None,
        settled: bool = False,
    ) -> CellView:
        as_of = request["as_of"]
        metric = metric or request["secondary_metric"]
        operator = operator or request["secondary_operator"]
        limit = frac(request["secondary_limit_pct"]) if limit is None else limit
        spend = sum((frac(self.deliveries[d]["spend_usd"]) for d in delivery_ids), Fraction(0))
        outs, secs, contested, settles = [], [], [], []
        for d in delivery_ids:
            o, c1 = self.current_outcome(d, request["success_event"], as_of, settled)
            s, c2 = self.current_secondary(d, metric, as_of, window_days)
            outs.append(o)
            secs.append(s)
            if c1:
                contested.append(o["report_id"])
            if c2:
                contested.append(s["report_id"])
            for r in (o, s):
                if r is not None and r.get("settles_on") and (r.get("count", 0) is None or r.get("numerator", 0) is None):
                    settles.append(r["settles_on"])
        ostat = _status(outs, "count")
        n = sum(o["count"] for o in outs) if ostat == "confirmed" else None
        sstat = _status(secs, "numerator")
        num = den = None
        rate = None
        ok = None
        if sstat == "confirmed":
            num = sum(s["numerator"] for s in secs)
            den = sum(s["denominator"] for s in secs)
            if den == 0:
                sstat = "unavailable"
            else:
                rate = Fraction(100 * num, den)
                ok = meets(num, den, operator, limit)
        return CellView(
            scope_id=scope_id, ad_id=ad_id, delivery_ids=list(delivery_ids), spend=spend,
            outcome_rows=outs, secondary_rows=secs, outcomes=n, outcome_status=ostat,
            secondary_num=num, secondary_den=den, secondary_status=sstat, secondary_rate=rate,
            meets_limit=ok, contested=contested, settles_on=min(settles) if settles else None,
        )

    def cell(self, request: dict, scope_id: str, ad_id: str, **kw) -> CellView:
        return self.population(request, self.cell_deliveries(scope_id, ad_id, request["as_of"]), scope_id, ad_id, **kw)

    def partial_window(self, cell: CellView) -> bool:
        for r in cell.outcome_rows:
            text = ((r or {}).get("measurement_definition") or "").lower()
            if any(m in text for m in PARTIAL_MARKERS):
                return True
        return False

    def visible_comparisons(self, request: dict, case_deliveries: set[str]) -> list[str]:
        as_of = request["as_of"]
        out = []
        for cid, rows in self.ab_rows.items():
            if any(r["delivery_id"] in case_deliveries for r in rows) and all(r["reported_on"] <= as_of for r in rows):
                out.append(cid)
        return sorted(out, key=id_num)

    def rows_after(self, request: dict, case_deliveries: set[str]) -> set[str]:
        """Ids of case rows published after the cutoff (leakage targets)."""
        as_of = request["as_of"]
        out: set[str] = set()
        for table in (self.outcomes, self.secondaries, self.segments):
            for rid, r in table.items():
                if r["delivery_id"] in case_deliveries and r["reported_on"] > as_of:
                    out.add(rid)
        case_scopes = set(self.case_scope_ids(request["case_id"]))
        for rid, r in self.limits.items():
            if r["scope_id"] in case_scopes and r["reported_on"] > as_of:
                out.add(rid)
        for d in case_deliveries:
            if self.deliveries[d]["delivery_date"] > as_of:
                out.add(d)
        for cid, rows in self.ab_rows.items():
            if any(r["delivery_id"] in case_deliveries for r in rows) and any(r["reported_on"] > as_of for r in rows):
                out.add(cid)
        return out
