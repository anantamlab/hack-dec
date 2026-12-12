"""Private lookups over Sandbox fields (no dependency on Track A helper methods)."""
from __future__ import annotations

import re
from collections import defaultdict

from orchestrate.contracts.sandbox import LimitRow, OutcomeRow, Sandbox, SecondaryRow

# Dataset id forms. A well-formed id that is not in the sandbox is "not visible" (reported after
# as_of, or a row of another case); anything else is "unknown".
DATASET_ID_RE = re.compile(
    r"^(case|campaign|scope|ad|delivery|outcome-report|secondary-report|ad-limit|ab-test|video-segment)_\d+$")


class Index:
    def __init__(self, sb: Sandbox):
        self.sb = sb
        req = sb.request
        self.scopes = {s.scope_id: s for s in sb.scopes}
        self.ads = {a.ad_id: a for a in sb.ads}
        self.deliveries = {d.delivery_id: d for d in sb.deliveries}
        self.outcomes = {r.report_id: r for r in sb.outcomes}
        self.secondaries = {r.report_id: r for r in sb.secondaries}
        self.limits = {l.limit_id: l for l in sb.limits}
        self.segments = {s.segment_report_id: s for s in sb.segments}
        self.ab: dict[str, list] = defaultdict(list)
        for r in sb.ab_rows:
            self.ab[r.comparison_id].append(r)
        self.client_scopes = {s.scope_id for s in sb.scopes if not s.is_peer and s.case_id == req.case_id}
        self.client_ads = {a.ad_id for a in sb.ads if not a.is_peer and a.campaign_id == req.campaign_id}
        self.del_by_cell: dict[tuple[str, str], list[str]] = defaultdict(list)
        for d in sb.deliveries:
            self.del_by_cell[(d.scope_id, d.ad_id)].append(d.delivery_id)
        self.records: dict[str, object] = {req.case_id: req, req.campaign_id: sb.brief}
        for m in (self.scopes, self.ads, self.deliveries, self.outcomes, self.secondaries, self.limits, self.segments):
            self.records.update(m)
        for cid, rows in self.ab.items():
            self.records[cid] = rows
        self.visible = set(self.records)

    def is_client_cell(self, scope_id: str, ad_id: str) -> bool:
        return scope_id in self.client_scopes and ad_id in self.client_ads

    def in_force_limit(self, scope_id: str, ad_id: str) -> LimitRow | None:
        rows = [l for l in self.sb.limits if l.scope_id == scope_id and l.ad_id == ad_id and l.limit_class == "in_force"]
        return max(rows, key=lambda l: (l.effective_on, l.reported_on)) if rows else None

    def current_outcomes(self, delivery_id: str, event: str) -> list[OutcomeRow]:
        return [r for r in self.sb.outcomes if r.delivery_id == delivery_id and r.event == event
                and r.stage == "outcome" and r.snapshot in ("current", "contested")]

    def current_secondaries(self, delivery_id: str, metric: str) -> list[SecondaryRow]:
        return [r for r in self.sb.secondaries if r.delivery_id == delivery_id and r.metric == metric
                and r.snapshot in ("current", "contested")]

    def confirmed_outcomes(self, cell: tuple[str, str]) -> int:
        """Confirmed qualifying count of a client cell from current rows; pending rows add nothing."""
        ev = self.sb.request.success_event
        return sum(r.count for d in self.del_by_cell.get(cell, []) for r in self.current_outcomes(d, ev)
                   if r.count is not None)

    def comparison_ids_in_case(self) -> list[str]:
        """Visible comparisons with an arm delivery in a client scope of the case."""
        out = []
        for cid, rows in self.ab.items():
            if any((d := self.deliveries.get(r.delivery_id)) is not None and d.scope_id in self.client_scopes
                   for r in rows):
                out.append(cid)
        return sorted(out)
