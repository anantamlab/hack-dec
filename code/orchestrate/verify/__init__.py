"""Legality verifier (Track D).

A legal plan is accepted unchanged. An illegal plan is rejected with precise violations (field
path, rule, evidence ids, expected bound, observed value, and what to change). Code never edits
a plan. Codes are exactly those of `orchestrate.contracts.verdict`.

`verify(sb, draft, register, ledger, metrics, row=None, max_total_fn=None)`:
- `metrics`: dict[(scope_id, ad_id)] -> CellMetrics (Track A `calc.metrics.cell_metrics`).
- `ledger`: anything with `surfaced()`, `value(id)`, `judgments()` and optionally `values()`.
- `max_total_fn`: `solver.max_total` signature; imported lazily from `orchestrate.solver` when None.
  Needed only for `RolloutTarget` (error when missing) and the headroom advisory (skipped when missing).

Interpretation notes:
- The request (case id) and the brief (campaign id) count as surfaced: the model always sees them.
- `notices` lists only unanswered notices, so `accepted` = no hard violation and no notice.
- A citation that is a well-formed dataset id but not in the sandbox is `CITATION_NOT_VISIBLE`
  (reported after as_of or a row of another case); any other unresolved id is `CITATION_UNKNOWN`.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from typing import Any, Callable, Protocol

from orchestrate.contracts.metrics import CellMetrics, DerivedValue
from orchestrate.contracts.obligations import (
    AtMostK, BoundedAudit, CellExclusion, CellRef, Deliverable, GroupCap, IndivisibleBlock, Judgment,
    LinearAllocationConstraint, MinConfirmedOutcomes, PlacementRequirement, PositiveNetValueRequired,
    RegisteredObligation, RolloutTarget, TestTerms, UnitEconomics,
)
from orchestrate.contracts.plan import OUTPUT_COLUMNS, OutputRow, PlanDraft
from orchestrate.contracts.sandbox import Sandbox
from orchestrate.contracts.verdict import ADVISORY_CODES, HARD_CODES, NOTICE_CODES, Verdict, Violation
from orchestrate.obligations import Register, cell_refs
from orchestrate.verify._index import DATASET_ID_RE, Index
from orchestrate.verify.prose import (CALC_FORMULAS, BoundSet, id_tokens, internal_ids, pair_closure, record_numbers, unbound_numbers,
                                      value_numbers)

__all__ = ["verify", "LedgerView", "parse_timestamps"]

Cell = tuple[str, str]
_TS_RE = re.compile(r"\b\d{1,2}:\d{2}\b")
# mm:ss, mm:ss.mmm or h:mm:ss on the original-video timeline (ms from the video start)
_TS_PARSE_RE = re.compile(r"(?<![\d:.,])(?:(\d{1,2}):)?(\d{1,2}):(\d{2})(?:[.,](\d{1,3}))?(?![\d:])(?!\s*[AaPp]\.?[Mm]\b)")
_LEDGER_ID_RE = re.compile(r"^[MDJ]\d+$")
_AD_ID_RE = re.compile(r"\bad_\d+\b")
_CLAUSE_END_RE = re.compile(r"[;\n]|[.!?](?:\s|$)")
_RANGE_SEP_RE = re.compile(r"\s*(?:-|\u2013|\u2014|to|until|through)\s*")
_WORD_RE = re.compile(r"[A-Za-z0-9_']+")


def _bindings(text: str, stamps, mentions) -> list[set[str]]:
    """Ad ids each timestamp is bound to (empty: unbound).

    A mention can bind a timestamp when they are in the same clause, at most three words apart (ad ids and
    timestamps in between do not count as words) and no other timestamp lies between them. The nearest such
    mentions bind the timestamp (a tie binds all of them: "ad_13/ad_12 at 00:14"). The two ends of a range
    ("00:08-00:14") share their bindings."""
    group = list(range(len(stamps)))
    for i in range(1, len(stamps)):
        if _RANGE_SEP_RE.fullmatch(text[stamps[i - 1][4]:stamps[i][3]]):
            group[i] = group[i - 1]
    own: list[set[str]] = []
    for i, st in enumerate(stamps):
        best, ads = 4, set()
        for ad, m0, m1 in mentions:
            lo, hi = (m1, st[3]) if m1 <= st[3] else (st[4], m0)
            gap = text[lo:hi]
            if _CLAUSE_END_RE.search(gap) or any(lo <= o[3] < hi and group[j] != group[i] for j, o in enumerate(stamps)):
                continue
            words = len(_WORD_RE.findall(_AD_ID_RE.sub(" ", _TS_PARSE_RE.sub(" ", gap))))
            if words < best:
                best, ads = words, {ad}
            elif words == best:
                ads.add(ad)
        own.append(ads)
    shared: dict[int, set[str]] = defaultdict(set)
    for i, ads in enumerate(own):
        shared[group[i]] |= ads
    return [shared[group[i]] for i in range(len(stamps))]
_DELIVERABLE_KINDS = {"completed_test_report", "proposed_test", "test_cost_and_timing", "creative_brief",
                      "timestamp_citation", "reference_disposition", "bounds", "other"}


class LedgerView(Protocol):
    def surfaced(self) -> set[str]: ...
    def value(self, value_id: str) -> DerivedValue: ...
    def judgments(self) -> list[Judgment]: ...


def parse_timestamps(text: str | None) -> list[tuple[int, int]]:
    """(ms from the start of the original video, rounding slack in ms) of each timestamp in `text`.

    The slack is the precision of the written time: 1000 ms for whole seconds, 100 ms for one decimal."""
    return [(t, slack) for _, t, slack in _stamps(text)]


def _stamps(text: str | None) -> list[tuple[str, int, int]]:
    return [(txt, ms, slack) for txt, ms, slack, _, _ in _stamp_spans(text)]


def _stamp_spans(text: str | None) -> list[tuple[str, int, int, int, int]]:
    """(text, ms, slack, start, end) of each valid timestamp in `text`."""
    out = []
    for m in _TS_PARSE_RE.finditer(text or ""):
        h, mm, sec, frac = m.groups()
        frac = frac or ""
        if int(sec) >= 60 or (h and int(mm) >= 60):
            continue
        ms = ((int(h or 0) * 60 + int(mm)) * 60 + int(sec)) * 1000 + (int(frac.ljust(3, "0")) if frac else 0)
        out.append((m.group(0), ms, 10 ** (3 - len(frac)) if frac else 1000, m.start(), m.end()))
    return out


def _key(c: Cell) -> str:
    return f"{c[0]}|{c[1]}"


def _money(x) -> str:
    return format(Decimal(str(x)).normalize(), "f")


def _ledger_values(ledger) -> dict[str, DerivedValue]:
    v = getattr(ledger, "values", None)
    if callable(v):
        v = v()
    if isinstance(v, dict):
        return dict(v)
    if isinstance(v, (list, tuple)):  # orchestrate.ledger.Ledger.values() returns a list of DerivedValue
        return {x.value_id: x for x in v if getattr(x, "value_id", None)}
    return {}


def _covered(cells, alloc: dict[Cell, Decimal], universe: list[Cell]) -> list[Cell]:
    if cells == "all":
        return list(universe)
    return [(c.scope_id, c.ad_id) for c in cells]


class _Verifier:
    def __init__(self, sb, draft, register, ledger, metrics, max_total_fn, media_durations=None):
        self.sb, self.d, self.reg, self.ledger, self.metrics = sb, draft, register, ledger, metrics
        self.durations: dict[str, float] = dict(media_durations or {})  # ad id -> longest video duration (ms)
        self.req = sb.request
        self.ix = Index(sb)
        self.fn = max_total_fn
        self.hard: list[Violation] = []
        self.notices: list[Violation] = []
        self.adv: list[Violation] = []
        self.binding: list[RegisteredObligation] = register.binding() if register is not None else []
        self.all_obs: list[RegisteredObligation] = register.all() if register is not None else []
        self.judgments = list(ledger.judgments()) if ledger is not None else []
        self.surfaced = (set(ledger.surfaced()) if ledger is not None else set()) | {self.req.case_id, self.req.campaign_id}
        self.alloc: dict[Cell, Decimal] = defaultdict(Decimal)
        self.alloc_path: dict[Cell, str] = {}
        for i, a in enumerate(draft.allocations):
            c = (a.scope_id, a.ad_variant_id)
            self.alloc[c] += Decimal(a.allocation_usd)
            self.alloc_path.setdefault(c, f"allocations[{i}]")
        self.funded = [c for c, v in self.alloc.items() if v > 0]
        self.total = sum(self.alloc.values(), Decimal(0))

    # ---------- helpers ----------
    def v(self, code, path, message, expected=None, observed=None, evidence=(), severity=None):
        sev = severity or ("hard" if code in HARD_CODES else "notice" if code in NOTICE_CODES else "advisory")
        assert code in HARD_CODES | NOTICE_CODES | ADVISORY_CODES, code
        item = Violation(code=code, severity=sev, path=path, message=message,
                         expected=None if expected is None else str(expected),
                         observed=None if observed is None else str(observed), evidence=list(evidence))
        {"hard": self.hard, "notice": self.notices, "advisory": self.adv}[sev].append(item)

    def _fn(self):
        if self.fn is None:
            from orchestrate.solver import max_total  # lazy: Track A
            self.fn = max_total
        return self.fn

    def _ob_evidence(self, r: RegisteredObligation) -> list[str]:
        return [r.obligation_id] + sorted({s.source for s in r.body.spans})

    def a(self, c: Cell) -> Decimal:
        return self.alloc.get(c, Decimal(0))

    # ---------- S1-S7 ----------
    def structural(self):
        ix, req = self.ix, self.req
        seen: set[Cell] = set()
        per_scope: dict[str, Decimal] = defaultdict(Decimal)
        for i, a in enumerate(self.d.allocations):
            p = f"allocations[{i}]"
            c = (a.scope_id, a.ad_variant_id)
            amt = Decimal(a.allocation_usd)
            if c in seen:
                self.v("S1_DUPLICATE_CELL", p, f"Cell {_key(c)} appears more than once; give one entry per cell.",
                       observed=_key(c))
            seen.add(c)
            if a.scope_id not in ix.scopes or a.ad_variant_id not in ix.ads:
                unknown = [x for x in (a.scope_id, a.ad_variant_id) if x not in ix.scopes and x not in ix.ads]
                self.v("S1_UNKNOWN_ID", p, f"{unknown} is not a scope or ad id of this case; use ids from the evidence.",
                       observed=",".join(unknown))
            else:
                ad = ix.ads[a.ad_variant_id]
                if ad.is_peer or ad.campaign_id != req.campaign_id:
                    self.v("S1_NOT_CLIENT_AD", p, f"{a.ad_variant_id} is a peer ad, not a client ad of "
                           f"{req.campaign_id}; peer ads are never funded.", evidence=[a.ad_variant_id],
                           observed=ad.ad_source)
                sc = ix.scopes[a.scope_id]
                if sc.is_peer or sc.case_id != req.case_id or sc.eligible is not True:
                    self.v("S2_INELIGIBLE_SCOPE", p, f"Scope {a.scope_id} is not an eligible client scope of "
                           f"{req.case_id} (eligible={sc.eligible}); remove this allocation.",
                           expected="eligible=1", observed=f"eligible={sc.eligible}", evidence=[a.scope_id])
            if amt <= 0 or amt != amt.quantize(Decimal("0.01")):
                self.v("S3_AMOUNT_FORMAT", f"{p}.allocation_usd", "Amounts must be positive with at most 2 decimals.",
                       expected="> 0, at most 2 decimals", observed=str(amt))
            per_scope[a.scope_id] += amt
        if self.total > req.budget_usd:
            self.v("S3_OVER_BUDGET", "allocations", f"Allocations sum to {_money(self.total)}, above the budget "
                   f"{_money(req.budget_usd)}; reduce them by {_money(self.total - req.budget_usd)}.",
                   expected=f"<= {_money(req.budget_usd)}", observed=_money(self.total), evidence=[req.case_id])
        for sid, tot in per_scope.items():
            sc = ix.scopes.get(sid)
            if sc is None or sc.max_spend_usd is None:
                continue
            if tot > sc.max_spend_usd:
                self.v("S4_SCOPE_CAP", f"allocations[scope_id={sid}]",
                       f"Scope {sid} total {_money(tot)} exceeds its cap {_money(sc.max_spend_usd)}; the cap is "
                       f"shared by every ad in the scope.", expected=f"<= {_money(sc.max_spend_usd)}",
                       observed=_money(tot), evidence=[sid])
        for c in self.funded:
            if not ix.is_client_cell(*c):
                continue  # already S1/S2; no further noise for a cell that cannot be funded
            p = self.alloc_path[c]
            lim = ix.in_force_limit(*c)
            if lim is not None:
                if lim.max_spend_usd is not None and self.a(c) > lim.max_spend_usd:
                    self.v("S5_AD_LIMIT", f"{p}.allocation_usd",
                           f"{_key(c)} is limited to {_money(lim.max_spend_usd)} by the in-force limit {lim.limit_id} "
                           f"(effective {lim.effective_on.isoformat()}); later or announced limits do not apply yet.",
                           expected=f"<= {_money(lim.max_spend_usd)}", observed=_money(self.a(c)), evidence=[lim.limit_id])
                if lim.remaining_capacity == 0:
                    self.v("S6_ZERO_CAPACITY", p, f"{_key(c)} has remaining_capacity 0 in {lim.limit_id}; it cannot "
                           f"be funded (capacity cannot be transferred).", expected="0", observed=_money(self.a(c)),
                           evidence=[lim.limit_id])
            self._s7(c, p)

    def _s7(self, c: Cell, p: str):
        m: CellMetrics | None = self.metrics.get(c)
        sec = m.secondary if m else None
        if sec is not None and sec.value.status == "confirmed" and sec.meets_limit is True:
            return
        ok, why, ev = self._audit_proof(c)
        if ok:
            return
        if sec is None:
            obs = "no metrics (no visible delivery)"
        elif sec.value.status == "confirmed":
            obs = f"{sec.value.display}% {sec.operator} {sec.limit}% fails"
        else:
            obs = f"status {sec.value.status}" + (f", settles {sec.value.settles_on}" if sec.value.settles_on else "")
        self.v("S7_SECONDARY_NOT_PROVED", p,
               f"{_key(c)}: {self.req.secondary_metric} {self.req.secondary_operator} {self.req.secondary_limit_pct}% is "
               f"not proved ({why}). Fund only cells whose secondary is confirmed and passing, or register a "
               f"request-authorized BoundedAudit whose worst case passes.",
               expected=f"confirmed {self.req.secondary_operator} {self.req.secondary_limit_pct}%", observed=obs,
               evidence=ev or (sec.value.source_ids if sec else []))

    def _audit_proof(self, c: Cell) -> tuple[bool, str, list[str]]:
        """Second proof of S7: binding BoundedAudit(s) cover the pending rows; pooled worst case passes."""
        metric, op, lim = self.req.secondary_metric, self.req.secondary_operator, Fraction(self.req.secondary_limit_pct)
        audits = [r for r in self.binding if isinstance(r.body, BoundedAudit)]
        dids = self.ix.del_by_cell.get(c, [])
        if not dids:
            return False, "no visible delivery", []
        if not audits:
            return False, "no confirmed passing value and no BoundedAudit", []
        num = den = 0
        ev: list[str] = []
        used = False
        for did in dids:
            rows = self.ix.current_secondaries(did, metric)
            if not rows:
                return False, f"{did} has no visible {metric} report", ev
            for r in rows:
                ev.append(r.report_id)
                if r.numerator is not None:
                    num += r.numerator
                    den += r.denominator or 0
                    continue
                cand = [a for a in audits if a.body.report_id == r.report_id]
                if not cand:
                    stale = [a.obligation_id for a in audits if a.body.delivery_id == did]
                    extra = f"; BoundedAudit {stale} names an older report, not the latest {r.report_id}" if stale else ""
                    return False, f"{r.report_id} is pending and no BoundedAudit covers it{extra}", ev
                a = cand[-1]
                b: BoundedAudit = a.body
                ev.append(a.obligation_id)
                if b.metric != metric or b.delivery_id != did:
                    return False, f"{a.obligation_id} names {b.delivery_id}/{b.metric}, not {did}/{metric}", ev
                if r.denominator is None or r.denominator != b.denominator:
                    return False, (f"{a.obligation_id} denominator {b.denominator} differs from {r.report_id} "
                                   f"denominator {r.denominator}"), ev
                if b.adjudicated is not None and b.adjudicated + b.unresolved != b.denominator:
                    return False, (f"{a.obligation_id}: adjudicated {b.adjudicated} + unresolved {b.unresolved} "
                                   f"!= denominator {b.denominator}"), ev
                worst = b.known_events + b.unresolved * b.max_added_per_unresolved if op == "<=" else b.known_events
                num += worst
                den += b.denominator
                used = True
        if not used:
            return False, "no pending row is covered by a BoundedAudit", ev
        if den == 0:
            return False, "zero denominator", ev
        passes = 100 * num <= lim * den if op == "<=" else 100 * num >= lim * den
        if not passes:
            return False, f"worst case {num}/{den} = {float(Fraction(100 * num, den)):.2f}% fails {op} {lim}%", ev
        return True, "", ev

    # ---------- obligations ----------
    def obligations(self):
        universe = sorted(set(self.funded) | {c for c in self.ix.del_by_cell if self.ix.is_client_cell(*c)})
        fam_best: dict[str, RegisteredObligation] = {}
        for r in self.binding:
            b = r.body
            if isinstance(b, GroupCap) and b.family:
                cur = fam_best.get(b.family)
                if b.effective_on is None or b.effective_on <= self.req.as_of:
                    if cur is None or (b.effective_on or self.req.as_of.min) >= (cur.body.effective_on or self.req.as_of.min):
                        fam_best[b.family] = r
        for r in self.binding:
            b = r.body
            ev = self._ob_evidence(r)
            oid = r.obligation_id
            if isinstance(b, GroupCap):
                if b.family and fam_best.get(b.family) is not r:
                    continue
                if b.effective_on is not None and b.effective_on > self.req.as_of:
                    continue
                cells = [(x.scope_id, x.ad_id) for x in b.members]
                tot = sum((self.a(c) for c in cells), Decimal(0))
                if tot > b.cap_usd:
                    self.v("OBL_GROUP_CAP", "allocations", f"{oid}: cells {[_key(c) for c in cells]} share a cap of "
                           f"{_money(b.cap_usd)}; their total is {_money(tot)}. Reduce them by {_money(tot - b.cap_usd)}.",
                           expected=f"<= {_money(b.cap_usd)}", observed=_money(tot), evidence=ev)
            elif isinstance(b, IndivisibleBlock):
                c = (b.cell.scope_id, b.cell.ad_id)
                amt = self.a(c)
                if amt not in (0, b.price_usd):
                    self.v("OBL_BLOCK", self.alloc_path.get(c, "allocations"), f"{oid}: {_key(c)} is an indivisible "
                           f"block; allocate exactly {_money(b.price_usd)} or nothing.",
                           expected=f"0 or {_money(b.price_usd)}", observed=_money(amt), evidence=ev)
            elif isinstance(b, AtMostK):
                cells = [(x.scope_id, x.ad_id) for x in b.members]
                f = [c for c in cells if self.a(c) > 0]
                if len(f) > b.k:
                    self.v("OBL_AT_MOST_K", "allocations", f"{oid}: at most {b.k} of {[_key(c) for c in cells]} may be "
                           f"funded; {len(f)} are funded ({[_key(c) for c in f]}).", expected=f"<= {b.k}",
                           observed=str(len(f)), evidence=ev)
            elif isinstance(b, MinConfirmedOutcomes):
                for c in _covered(b.cells, self.alloc, universe):
                    if self.a(c) > 0:
                        n = self.ix.confirmed_outcomes(c)
                        if n < b.n:
                            self.v("OBL_MIN_OUTCOMES", self.alloc_path[c], f"{oid}: {_key(c)} needs at least {b.n} "
                                   f"confirmed qualifying outcomes (pending rows do not count); it has {n}.",
                                   expected=f">= {b.n}", observed=str(n), evidence=ev)
            elif isinstance(b, CellExclusion):
                for x in b.cells:
                    c = (x.scope_id, x.ad_id)
                    if self.a(c) > 0:
                        self.v("OBL_EXCLUDED", self.alloc_path[c], f"{oid}: {_key(c)} is excluded ({b.kind}); remove "
                               f"its allocation.", expected="0", observed=_money(self.a(c)), evidence=ev)
            elif isinstance(b, PlacementRequirement):
                for x in b.cells:
                    c = (x.scope_id, x.ad_id)
                    if self.a(c) <= 0:
                        continue
                    js = [j for j in self.judgments if j.kind == "creative_compliance" and j.subject == _key(c)]
                    verdict = js[-1].verdict if js else None
                    if verdict != "compliant":
                        self.v("OBL_PLACEMENT_COMPLIANCE", self.alloc_path[c],
                               f"{oid}: funded {_key(c)} needs a creative_compliance judgment 'compliant' against "
                               f"'{b.requirement}'. Inspect the creative and record the verdict, or remove the allocation.",
                               expected="compliant", observed=verdict or "no judgment",
                               evidence=ev + ([js[-1].judgment_id] if js else []))
                    elif why := self._compliance_evidence_gap(c, js[-1]):
                        self.v("OBL_PLACEMENT_COMPLIANCE", self.alloc_path[c],
                               f"{oid}: the compliant judgment {js[-1].judgment_id} on funded {_key(c)} {why}. Record a "
                               f"new judgment with that evidence, or remove the allocation.",
                               expected="compliant judgment with evidence of the creative",
                               observed=",".join(js[-1].evidence_refs) or "no evidence refs",
                               evidence=ev + [js[-1].judgment_id])
            elif isinstance(b, PositiveNetValueRequired):
                for c in _covered(b.cells, self.alloc, universe):
                    if self.a(c) <= 0:
                        continue
                    nv, why = self._net_value(c)
                    if nv is None or nv <= 0:
                        self.v("OBL_NET_VALUE", self.alloc_path[c], f"{oid}: funded {_key(c)} needs a net value above 0"
                               f" ({why}).", expected="> 0", observed="unknown" if nv is None else f"{float(nv):.2f}",
                               evidence=ev)
            elif isinstance(b, LinearAllocationConstraint):
                lhs = sum((t.coeff * self.a((t.cell.scope_id, t.cell.ad_id)) for t in b.terms), Decimal(0))
                ok = {"<=": lhs <= b.bound_usd, ">=": lhs >= b.bound_usd, "=": lhs == b.bound_usd}[b.operator]
                if not ok:
                    self.v("OBL_LINEAR", "allocations", f"{oid}: {' + '.join(f'{t.coeff}*{_key((t.cell.scope_id, t.cell.ad_id))}' for t in b.terms)}"
                           f" must be {b.operator} {_money(b.bound_usd)}; it is {_money(lhs)}.",
                           expected=f"{b.operator} {_money(b.bound_usd)}", observed=_money(lhs), evidence=ev)
            elif isinstance(b, RolloutTarget):
                self._rollout(r)
            elif isinstance(b, Deliverable):
                self._deliverable(r)

    def _compliance_evidence_gap(self, c: Cell, j: Judgment) -> str | None:
        """Why a compliant judgment does not show the cell's creative, or None.

        Ledger ids (M/D/J) must exist. A creative with media needs an inspect_media observation (M id) of that
        ad; the copy of a text-only ad is shown by its source row, so any resolving ref is enough there."""
        has = getattr(self.ledger, "has", None)
        observation = getattr(self.ledger, "observation", None)
        refs = list(j.evidence_refs)
        if has is not None:
            missing = [r for r in refs if _LEDGER_ID_RE.match(r) and not has(r)]
            if missing:
                return f"cites {missing}, which are not in the ledger"
        ad = self.ix.ads.get(c[1])
        if ad is None or not ad.media or has is None or observation is None:
            return None
        paths = {m.path for m in ad.media}  # an observation of the same media file shows the same creative
        seen = [r for r in refs if r.startswith("M") and _LEDGER_ID_RE.match(r) and has(r)
                and (observation(r).get("ad_id") == c[1] or observation(r).get("path") in paths)]
        if not seen:
            return (f"cites no inspect_media observation (M id) of {c[1]}; inspect the creative of {c[1]} and cite "
                    f"the observation id")
        return None

    def _net_value(self, c: Cell) -> tuple[Fraction | None, str]:
        m = self.metrics.get(c)
        if m is None:
            return None, "no metrics"
        if self.req.objective == "net_value" and m.primary.status == "confirmed" and m.primary.exact:
            return Fraction(*m.primary.exact), "net value from metrics"
        ues = [r.body for r in self.binding if isinstance(r.body, UnitEconomics)
               and (r.body.cells == "all" or any((x.scope_id, x.ad_id) == c for x in r.body.cells))
               and (r.body.effective_on is None or r.body.effective_on <= self.req.as_of)]
        if ues:
            ue = max(ues, key=lambda u: u.effective_on or self.req.as_of.min)
            val, inc = Fraction(ue.value_per_outcome_usd), Fraction(ue.incentive_per_outcome_usd)
        elif self.req.outcome_value_usd is not None:
            val, inc = Fraction(self.req.outcome_value_usd), Fraction(self.req.incentive_cost_usd or 0)
        else:
            return None, "no unit value: register UnitEconomics"
        n = self.ix.confirmed_outcomes(c)
        return n * (val - inc) - Fraction(m.spend_usd), f"{n} outcomes x ({float(val)} - {float(inc)}) - spend {m.spend_usd}"

    def _rollout(self, r: RegisteredObligation):
        b: RolloutTarget = r.body
        cells = [(x.scope_id, x.ad_id) for x in b.cells]
        tot = sum((self.a(c) for c in cells), Decimal(0))
        if isinstance(b.target, str):
            others = [o for o in self.binding if o is not r]
            t_star = Decimal(str(self._fn()(self.sb, self.metrics, others, list(b.cells), self.req.budget_usd,
                                            judgments=self.judgments)))
            basis = "the maximum that budget, scope caps, in-force ad limits, secondary limits and obligations permit"
        else:
            t_star, basis, others = Decimal(b.target), "the stated amount", []
        if tot != t_star:
            ix = self.ix
            binds = []
            for c in cells:
                sc = ix.scopes.get(c[0])
                if sc is not None and sc.max_spend_usd is not None:
                    binds.append(f"{c[0]} cap {_money(sc.max_spend_usd)}")
                lim = ix.in_force_limit(*c)
                if lim is not None and lim.max_spend_usd is not None:
                    binds.append(f"{lim.limit_id} {_money(lim.max_spend_usd)}")
            touch = {c for c in cells}
            binds += [o.obligation_id + " " + o.body.type for o in others
                      if {(x.scope_id, x.ad_id) for x in cell_refs(o.body)} & touch]
            self.v("OBL_ROLLOUT_TARGET", "allocations",
                   f"{r.obligation_id}: the total on {[_key(c) for c in cells]} must equal T* = {_money(t_star)} "
                   f"({basis}; binding: {', '.join(dict.fromkeys(binds)) or 'budget'}); it is {_money(tot)}. Any split "
                   f"with that total passes.", expected=_money(t_star), observed=_money(tot),
                   evidence=self._ob_evidence(r))

    def _deliverable(self, r: RegisteredObligation):
        b: Deliverable = r.body
        d = self.d
        k = b.kind
        if k == "proposed_test":
            ok = any(c.status == "proposed" for c in d.comparisons)
            need = "a proposed comparison (status 'proposed', null comparison_id, decision_rule)"
        elif k == "completed_test_report":
            ok = any(c.status == "analyzed" and (b.subject is None or c.comparison_id == b.subject) for c in d.comparisons)
            need = f"an analyzed comparison{' of ' + b.subject if b.subject else ''}"
        elif k == "test_cost_and_timing":
            ok = any(c.status == "proposed" and c.test_terms_id for c in d.comparisons)
            need = "a proposed comparison with test_terms_id set to the TestTerms obligation id"
        elif k == "creative_brief":
            ok = bool(d.creative_recommendations)
            need = "a creative recommendation"
        elif k == "timestamp_citation":
            ok = any(_stamps(c.reference) and not self._beyond_video(c)
                     for c in d.creative_recommendations)
            need = ("a creative recommendation whose reference holds an mm:ss timestamp inside the video "
                    "(ms from the start of the original video)")
        elif k == "reference_disposition":
            ok = any(x.item == b.subject for x in d.inventory_dispositions) if b.subject else bool(d.inventory_dispositions)
            need = f"an inventory disposition for {b.subject or 'the named reference'}"
        elif k == "bounds":
            ok = any(c.extra_value_ids for c in d.reported_cells) or any(isinstance(o.body, BoundedAudit) for o in self.binding)
            need = "a reported cell with extra_value_ids (bounds) or a BoundedAudit"
        else:
            ok = any(j.subject == r.obligation_id and j.verdict == "satisfied" for j in self.judgments)
            need = f"a judgment with subject {r.obligation_id} and verdict 'satisfied'"
        if not ok:
            self.v("DELIVERABLE_MISSING", "plan", f"{r.obligation_id} ({k}: {b.description}) needs {need}.",
                   expected=k, observed="missing", evidence=self._ob_evidence(r))

    # ---------- coverage ----------
    def coverage(self):
        units = [f"Q{i}" for i in range(1, len(self.req.sentences) + 1)]
        ob_ids = {r.obligation_id for r in self.all_obs if r.status != "rejected"}
        jmap = {j.judgment_id: j for j in self.judgments if j.judgment_id}
        limit_ids = {l.limit_id for l in self.sb.limits}
        present = set()
        for i, item in enumerate(self.d.coverage_map):
            p = f"coverage_map[{i}]"
            if item.unit not in units and item.unit not in limit_ids:
                self.v("COVERAGE_INCOMPLETE", f"{p}.unit", f"Unit '{item.unit}' is not a request sentence id "
                       f"({units[0] if units else 'Q1'}..{units[-1] if units else ''}) or a limit id.", observed=item.unit)
            present.add(item.unit)
            for j, m in enumerate(item.maps_to):
                ok = (m in ob_ids or m in jmap or m in ("definition", "context")
                      or (m.startswith("deliverable:") and m.split(":", 1)[1] in _DELIVERABLE_KINDS))
                if not ok:
                    self.v("COVERAGE_INCOMPLETE", f"{p}.maps_to[{j}]", f"'{m}' is not a registered O id, a J id, "
                           "'deliverable:<kind>', 'definition' or 'context'.", observed=m)
                elif m in jmap and jmap[m].kind == "binding_unrepresented" and jmap[m].verdict != "satisfied":
                    self.v("UNREPRESENTED_NOT_SATISFIED", f"{p}.maps_to[{j}]", f"{item.unit} binds but no type states "
                           f"it; judgment {m} must be 'satisfied' (change the plan until it is).",
                           expected="satisfied", observed=jmap[m].verdict, evidence=[m] + jmap[m].evidence_refs)
        missing = [u for u in units if u not in present]
        if missing:
            self.v("COVERAGE_INCOMPLETE", "coverage_map", f"Request units {missing} are not in coverage_map; map each "
                   f"to obligations, judgments, a deliverable, 'definition' or 'context'.",
                   expected=",".join(units), observed=",".join(sorted(present)), evidence=[self.req.case_id])

    # ---------- inventory ----------
    def inventory(self):
        disp = {}
        for x in self.d.inventory_dispositions:
            disp[x.item] = x.disposition
        for cid in self.ix.comparison_ids_in_case():
            if cid not in disp:
                self.v("INVENTORY_MISSING", "inventory_dispositions", f"Comparison {cid} has an arm in this case; "
                       f"give it a disposition ('used', or 'excluded' with a reason).", expected=cid, observed="missing",
                       evidence=[cid])
        for i, c in enumerate(self.d.comparisons):
            if c.status == "analyzed" and c.comparison_id and disp.get(c.comparison_id) != "used":
                self.v("INVENTORY_MISSING", f"comparisons[{i}]", f"Comparison {c.comparison_id} is analyzed, so its "
                       f"disposition must be 'used'.", expected="used", observed=disp.get(c.comparison_id, "missing"),
                       evidence=[c.comparison_id])

    # ---------- citations ----------
    def citations(self):
        cited = []
        for i, e in enumerate(self.d.evidence_refs):
            cited.append((f"evidence_refs[{i}].source_id", e.source_id))
        for i, c in enumerate(self.d.creative_recommendations):
            for j, s in enumerate(c.source_ids):
                cited.append((f"creative_recommendations[{i}].source_ids[{j}]", s))
        for p, sid in cited:
            if sid in self.ix.visible:
                if sid not in self.surfaced:
                    self.v("CITATION_NOT_SURFACED", p, f"{sid} was never shown to you; fetch it with a tool before "
                           f"citing it.", observed=sid, evidence=[sid])
            elif DATASET_ID_RE.match(sid):
                self.v("CITATION_NOT_VISIBLE", p, f"{sid} is not visible in this case at as_of "
                       f"{self.req.as_of.isoformat()} (reported later or not part of this case); remove it.",
                       observed=sid, evidence=[sid])
            else:
                self.v("CITATION_UNKNOWN", p, f"'{sid}' is not a source id of this case; cite dataset ids only.",
                       observed=sid)
        have = {s for _, s in cited}
        for c in self.funded:
            if not self.ix.is_client_cell(*c):
                continue
            need = []
            for did in self.ix.del_by_cell.get(c, []):
                need += [r.report_id for r in self.ix.current_outcomes(did, self.req.success_event)]
                need += [r.report_id for r in self.ix.current_secondaries(did, self.req.secondary_metric)]
            lim = self.ix.in_force_limit(*c)
            if lim is not None:
                need.append(lim.limit_id)
            miss = [x for x in need if x not in have]
            if miss:
                self.v("CITATION_MISSING_REQUIRED", "evidence_refs", f"Funded {_key(c)}: cite {miss} (current outcome "
                       f"and secondary reports and the in-force limit) in evidence_refs.", expected=",".join(need),
                       observed=",".join(x for x in need if x in have), evidence=miss)

    # ---------- creative timestamps ----------
    def _beyond_video(self, rec) -> list[str]:
        """Timestamps of the reference that lie past the end of the video they belong to (hard)."""
        return [txt for txt, _, _ in self._late_stamps(rec)[0]]

    def _late_stamps(self, rec) -> tuple[list[tuple[str, list[str], int]], list[tuple[str, list[str]]]]:
        """(hard, advisory) out-of-video timestamps of a recommendation reference.

        A timestamp bound to named ads (an ad id within three words in the same clause, no other timestamp
        between: "ad_13 at 00:14", "00:14 in ad_13", "ad_13's 00:14") belongs to those ads: past the longest
        of them is hard; past only some of them is an advisory. An unbound timestamp may belong to any video
        the recommendation can refer to (review P5 blocker 2: a scene borrowed from a longer cited video), so
        only a time past all of them is hard. Known durations only; an unknown duration disables the check."""
        text = rec.reference or ""
        stamps = _stamp_spans(text)
        if not stamps:
            return [], []
        fallback = self._candidate_ads(rec)
        fb_bound = self._video_bound(fallback) if fallback and all(a in self.durations for a in fallback) else None
        mentions = [(m.group(0), m.start(), m.end()) for m in _AD_ID_RE.finditer(text)]
        hard, soft = [], []
        for (txt, t, slack, _, _), bound in zip(stamps, _bindings(text, stamps, mentions)):
            bound_ads = sorted(bound)
            if bound_ads:
                if any(x not in self.durations for x in bound_ads):
                    continue
                lens = {x: self._video_bound({x}) for x in bound_ads}
                if t > max(lens.values()) + slack - 1:
                    hard.append((txt, bound_ads, max(lens.values())))
                elif any(t > n + slack - 1 for n in lens.values()):
                    soft.append((txt, [x for x, n in lens.items() if t > n + slack - 1]))
            elif fb_bound is not None and t > fb_bound + slack - 1:
                hard.append((txt, sorted(fallback), fb_bound))
        return hard, soft

    def _candidate_ads(self, rec) -> set[str]:
        """The recommendation ad, the ads of its cited segments and deliveries, cited and named ad ids."""
        ix = self.ix
        ads = {rec.ad_variant_id} if rec.ad_variant_id else set()
        for s in rec.source_ids or []:
            if s in ix.segments and ix.segments[s].delivery_id in ix.deliveries:
                ads.add(ix.deliveries[ix.segments[s].delivery_id].ad_id)
            elif s in ix.deliveries:
                ads.add(ix.deliveries[s].ad_id)
            elif s.startswith("ad_"):
                ads.add(s)
        ads |= set(_AD_ID_RE.findall(rec.reference or ""))
        return ads

    def _video_bound(self, ads: set[str]) -> int:
        """Longest known length (ms) among the videos of these ads, including segment rows that end later."""
        dids = {d for d, x in self.ix.deliveries.items() if x.ad_id in ads}
        return max([self.durations[a] for a in ads if a in self.durations]
                   + [g.end_ms for g in self.sb.segments if g.delivery_id in dids])

    def creative_timestamps(self):
        """Cited times use the original-video timeline. A time past the end of the video it belongs to is a hard
        violation (`_late_stamps`: the named ad when the text binds one, else every video the recommendation can
        refer to). A time outside the played windows of the cited segments, or segments of another ad
        only, are advisories: recorded plans use both legitimately (proposed edits on the whole master video,
        an element borrowed from another ad's video), so they must not cost a correction round."""
        ix = self.ix
        for i, rec in enumerate(self.d.creative_recommendations):
            stamps = _stamps(rec.reference)
            if not stamps:
                continue
            p = f"creative_recommendations[{i}].reference"
            hard, soft = self._late_stamps(rec)
            for txt, ads, bound in hard:
                self.v("CITATION_UNKNOWN", p, f"{txt} lies after the end of the video it belongs to ({', '.join(ads)}: "
                       f"{bound} ms); timestamps are mm:ss from the start of the original video. Name the ad whose "
                       f"video the time is in.", expected=f"<= {bound} ms", observed=txt, evidence=ads)
            for txt, ads in soft:
                self.v("CITATION_UNKNOWN", p, f"{txt} lies after the end of {', '.join(ads)}, which the reference names "
                       f"next to it; check which video the time is in.", expected="a time inside the named video",
                       observed=txt, evidence=ads, severity="advisory")
            if not rec.ad_variant_id:  # a new idea: only the video-length check applies
                continue
            segs = [ix.segments[s] for s in rec.source_ids if s in ix.segments]
            if not segs:
                continue
            own = [g for g in segs if ix.deliveries.get(g.delivery_id) and ix.deliveries[g.delivery_id].ad_id == rec.ad_variant_id]
            if not own:
                ads = sorted({ix.deliveries[g.delivery_id].ad_id for g in segs if g.delivery_id in ix.deliveries})
                self.v("CITATION_UNKNOWN", p, f"The timestamp is attached to {rec.ad_variant_id}, but every cited "
                       f"segment ({[g.segment_report_id for g in segs]}) belongs to {ads}. Check that ad_variant_id is the "
                       f"ad the change is for and that the reference names the video the time is in.",
                       expected=rec.ad_variant_id, observed=",".join(ads), evidence=[g.segment_report_id for g in segs],
                       severity="advisory")
                continue
            dids = {g.delivery_id for g in segs}
            window = sorted((g.start_ms, g.end_ms) for g in self.sb.segments if g.delivery_id in dids)
            outside = [txt for txt, t, slack in stamps if not any(a <= t + slack - 1 and t - slack + 1 <= b for a, b in window)]
            if outside:
                self.v("CITATION_NOT_VISIBLE", p, f"{outside} lie outside the played window {window} ms of "
                       f"{sorted(dids)}, which the cited segments report. If the reference claims what played, cite a "
                       f"time inside it; a whole-video reference (a proposed edit) is fine.",
                       expected=str(window), observed=",".join(outside), evidence=[g.segment_report_id for g in segs],
                       severity="advisory")

    # ---------- prose numbers ----------
    def bound_set(self) -> BoundSet:
        vals: list[Decimal] = [Decimal(0), Decimal(100)]
        for sid in self.surfaced:
            rec = self.ix.records.get(sid)
            if rec is not None:
                vals += record_numbers(rec)
        vals += record_numbers(self.sb.request) + record_numbers(self.sb.brief)
        for dv in _ledger_values(self.ledger).values():
            vals += value_numbers(dv, operands=dv.formula not in CALC_FORMULAS)
        for m in self.metrics.values():
            for dv in (m.primary, m.secondary.value, m.qualifying_outcomes):
                if set(dv.source_ids) & self.surfaced or not dv.source_ids:
                    vals += value_numbers(dv)
        allocs = [Decimal(a.allocation_usd) for a in self.d.allocations]
        unalloc = self.req.budget_usd - self.total
        base = [self.req.budget_usd, unalloc, self.total] + allocs
        base += [s.max_spend_usd for s in self.sb.scopes if s.max_spend_usd is not None]
        base += [l.max_spend_usd for l in self.sb.limits if l.max_spend_usd is not None]
        for r in self.binding:
            b = r.body
            if isinstance(b, IndivisibleBlock):
                base.append(b.price_usd)
            for k in ("cap_usd", "bound_usd", "media_per_arm_usd", "total_media_usd", "setup_fee_usd"):
                if getattr(b, k, None) is not None:
                    base.append(Decimal(getattr(b, k)))
        vals += list(pair_closure(base))
        return BoundSet(vals)

    def prose(self):
        bs = self.bound_set()
        texts = [("rationale", self.d.rationale)]
        for i, c in enumerate(self.d.comparisons):
            texts += [(f"comparisons[{i}].finding", c.finding), (f"comparisons[{i}].decision_rule", c.decision_rule)]
        for i, c in enumerate(self.d.creative_recommendations):
            texts += [(f"creative_recommendations[{i}].reason", c.reason),
                      (f"creative_recommendations[{i}].proposed_change", c.proposed_change)]
        for i, e in enumerate(self.d.evidence_refs):
            texts.append((f"evidence_refs[{i}].detail", e.detail))
        for p, t in texts:
            for tok, val, places in unbound_numbers(t or "", bs):
                self.v("PROSE_NUMBER_UNBOUND", p, f"'{tok}' in {p} matches no value of the evidence, the ledger, the "
                       f"request or the plan. Use a computed value (calc) or remove the number. Write the number "
                       f"itself, never an internal id (D3) in its place.",
                       expected=f"one of nearest bound values {bs.nearest(val)}", observed=tok)

    def client_texts(self) -> list[tuple[str, str]]:
        """Draft text the client reads in the output row (rationale, comparisons, creative recommendations)."""
        out = [("rationale", self.d.rationale)]
        for i, c in enumerate(self.d.comparisons):
            p = f"comparisons[{i}]"
            out += [(f"{p}.arms[{j}]", x) for j, x in enumerate(c.arms)]
            out += [(f"{p}.varied[{j}]", x) for j, x in enumerate(c.varied)]
            out += [(f"{p}.held_fixed[{j}]", x) for j, x in enumerate(c.held_fixed)]
            out += [(f"{p}.finding", c.finding), (f"{p}.decision_rule", c.decision_rule)]
        for i, c in enumerate(self.d.creative_recommendations):
            p = f"creative_recommendations[{i}]"
            out += [(f"{p}.element", c.element), (f"{p}.proposed_change", c.proposed_change),
                    (f"{p}.reference", c.reference), (f"{p}.reason", c.reason)]
        return [(p, t) for p, t in out if t]

    def labels(self, severity: str = "hard"):
        """Internal ids (D, M, J, O, Q) in client text: the client cannot read them. The message gives the value
        of a D id so the model can write the number; code never rewrites the text."""
        allowed = id_tokens([self.req.question, self.sb.brief.text] +
                            [t for a in self.sb.ads for t in (a.ad_copy, a.cta) if t])
        values = _ledger_values(self.ledger)
        for p, t in self.client_texts():
            toks = list(dict.fromkeys(internal_ids(t, allowed)))
            if not toks:
                continue
            hints = []
            for tok in toks:
                dv = values.get(tok)
                if tok.startswith("D") and dv is not None and dv.display is not None:
                    unit = {"USD": "$", "percent": "%"}.get(dv.unit, "")
                    val = f"${dv.display}" if unit == "$" else f"{dv.display}{unit}"
                    hints.append(f"{tok} = {val} ({dv.name}, {dv.status})")
                elif tok.startswith("D"):
                    hints.append(f"{tok}: write the number or the status in words")
                else:
                    hints.append(f"{tok}: say it in plain words")
            self.v("PROSE_INTERNAL_LABEL", p, f"{', '.join(toks)} in {p} are internal ids that the client cannot "
                   f"read. Write the value itself (a number from the ledger, with its unit) or plain words, and "
                   f"keep source ids in evidence_refs. " + "; ".join(hints) + ".",
                   expected="numbers and words, no internal ids", observed=",".join(toks), severity=severity)

    # ---------- comparisons ----------
    def comparisons(self):
        for i, c in enumerate(self.d.comparisons):
            p = f"comparisons[{i}]"
            if c.status == "analyzed":
                if not c.comparison_id:
                    self.v("COMPARISON_STATUS_KEYS", f"{p}.comparison_id", "An analyzed comparison needs its recorded "
                           "comparison_id.", expected="recorded id", observed="null")
                elif c.comparison_id not in self.ix.ab:
                    self.v("COMPARISON_ID_UNKNOWN", f"{p}.comparison_id", f"{c.comparison_id} is not a visible recorded "
                           f"comparison; use a recorded id or mark the item 'proposed' with a null id.",
                           expected=",".join(sorted(self.ix.ab)) or "none", observed=c.comparison_id)
                else:
                    arms = sorted({r.arm_id for r in self.ix.ab[c.comparison_id]})
                    if sorted(set(c.arms)) != arms:
                        self.v("COMPARISON_ARMS_WRONG", f"{p}.arms", f"{c.comparison_id} has arms {arms}; report "
                               f"exactly those recorded arm ids.", expected=",".join(arms), observed=",".join(c.arms),
                               evidence=[c.comparison_id])
                if not (c.finding or "").strip():
                    self.v("COMPARISON_STATUS_KEYS", f"{p}.finding", "An analyzed comparison needs a finding.",
                           expected="finding", observed="missing")
            else:
                if c.comparison_id is not None:
                    self.v("COMPARISON_STATUS_KEYS", f"{p}.comparison_id", "A proposed comparison has a null "
                           "comparison_id.", expected="null", observed=c.comparison_id)
                if not (c.decision_rule or "").strip():
                    self.v("COMPARISON_STATUS_KEYS", f"{p}.decision_rule", "A proposed comparison needs a "
                           "decision_rule (the result that would change the plan).", expected="decision_rule",
                           observed="missing")
            if c.test_terms_id is not None:
                r = self.reg.get(c.test_terms_id) if hasattr(self.reg, "get") else None
                if r is None or r.status != "binding" or not isinstance(r.body, TestTerms):
                    self.v("COMPARISON_STATUS_KEYS", f"{p}.test_terms_id", f"{c.test_terms_id} is not a binding "
                           f"TestTerms obligation id.", expected="binding TestTerms O id", observed=c.test_terms_id)

    # ---------- reported cells ----------
    def reported(self):
        roles = defaultdict(set)
        for i, rc in enumerate(self.d.reported_cells):
            c = (rc.scope_id, rc.ad_variant_id)
            roles[c].add(rc.role)
            if not (self.ix.is_client_cell(*c) or c in self.ix.del_by_cell):
                self.v("REPORTED_CELL_UNKNOWN", f"reported_cells[{i}]", f"{_key(c)} is not a cell of this case "
                       f"(client scope x client ad, or a delivered peer cell).", observed=_key(c))
        for c in self.funded:
            if "funded" not in roles.get(c, set()):
                self.v("FUNDED_CELL_NOT_REPORTED", self.alloc_path[c], f"Funded {_key(c)} must appear in reported_cells "
                       f"with role 'funded'.", expected="funded", observed=",".join(sorted(roles.get(c, []))) or "missing")

    # ---------- notices ----------
    def unsupported_primary(self):
        answers = {(n.code, n.subject) for n in self.d.notice_answers if n.answer.strip()}
        basis = {(rc.scope_id, rc.ad_variant_id) for rc in self.d.reported_cells
                 if rc.role == "funded" and (rc.funding_basis or "").strip()}
        for c in self.funded:
            m = self.metrics.get(c)
            why = None
            if not self.ix.del_by_cell.get(c):
                why = "no visible delivery"
            elif m is None:
                why = "no metrics"
            elif m.primary.status != "confirmed":
                why = f"primary {m.primary.name} is {m.primary.status}"
            elif self.ix.confirmed_outcomes(c) == 0:
                why = "0 confirmed qualifying outcomes"
            if why is None:
                continue
            if ("UNSUPPORTED_PRIMARY", _key(c)) in answers and c in basis:
                continue
            self.v("UNSUPPORTED_PRIMARY", self.alloc_path[c], f"Funded {_key(c)} has no confirmed primary support "
                   f"({why}). Remove the allocation, or answer this notice (notice_answers code UNSUPPORTED_PRIMARY, "
                   f"subject '{_key(c)}') and set funding_basis on the funded reported cell.",
                   expected="confirmed positive primary or funding_basis", observed=why,
                   evidence=list(m.primary.source_ids) if m else [])

    # ---------- advisory ----------
    def headroom(self):
        unalloc = self.req.budget_usd - self.total
        if unalloc <= 0:
            return
        try:
            fn = self._fn()
        except ImportError:
            return
        legal = []
        for c, m in self.metrics.items():
            if not self.ix.is_client_cell(*c):
                continue
            sc = self.ix.scopes.get(c[0])
            lim = self.ix.in_force_limit(*c)
            if sc is None or sc.eligible is not True or sc.max_spend_usd == 0:
                continue
            if lim is not None and (lim.max_spend_usd == 0 or lim.remaining_capacity == 0):
                continue
            if m.secondary.meets_limit is True and m.primary.status == "confirmed" and self.ix.confirmed_outcomes(c) > 0:
                legal.append(CellRef(scope_id=c[0], ad_id=c[1]))
        if not legal:
            return
        try:
            t = Decimal(str(fn(self.sb, self.metrics, self.binding, legal, self.req.budget_usd, judgments=self.judgments)))
        except Exception:  # advisory only: never block on a solver failure
            return
        if t > self.total:
            self.v("UNALLOCATED_WITH_HEADROOM", "unallocated_budget_usd", f"{_money(unalloc)} is unallocated while legal "
                   f"passing cells could take {_money(t - self.total)} more (max legal total {_money(t)}). State why "
                   f"it stays unallocated, or fund it.", expected=_money(t), observed=_money(self.total))

    # ---------- output contract ----------
    def output(self, row: OutputRow):
        def bad(path, msg, expected=None, observed=None):
            self.v("OUTPUT_CONTRACT", path, msg, expected=expected, observed=observed)

        if row.case_id != self.req.case_id:
            bad("case_id", "case_id differs from the request.", self.req.case_id, row.case_id)
        parsed: dict[str, Any] = {}
        for col in OUTPUT_COLUMNS:
            if col.endswith("_json"):
                try:
                    val = json.loads(getattr(row, col))
                except (json.JSONDecodeError, TypeError) as e:
                    bad(col, f"not valid JSON: {e}")
                    continue
                if not isinstance(val, list) or not all(isinstance(x, dict) for x in val):
                    bad(col, "must be a JSON array of objects.")
                    continue
                parsed[col] = val
        if not (row.rationale or "").strip():
            bad("rationale", "rationale is empty.")
        allocs = parsed.get("allocations_json", [])
        tot = Decimal(0)
        for i, a in enumerate(allocs):
            p = f"allocations_json[{i}]"
            if set(a) != {"ad_variant_id", "scope", "allocation_usd"} or not isinstance(a.get("scope"), dict) \
                    or set(a["scope"]) != {"scope_id"}:
                bad(p, "keys must be ad_variant_id, scope {scope_id}, allocation_usd.", observed=",".join(sorted(a)))
                continue
            x = a["allocation_usd"]
            if isinstance(x, bool) or not isinstance(x, (int, float)):
                bad(f"{p}.allocation_usd", "allocation_usd must be a JSON number.", observed=repr(x))
                continue
            tot += Decimal(str(x))
        want = sorted((a.scope_id, a.ad_variant_id, Decimal(a.allocation_usd)) for a in self.d.allocations)
        got = sorted((a.get("scope", {}).get("scope_id"), a.get("ad_variant_id"), Decimal(str(a.get("allocation_usd", 0))))
                     for a in allocs if isinstance(a.get("scope"), dict) and isinstance(a.get("allocation_usd"), (int, float)))
        if "allocations_json" in parsed and want != got:
            bad("allocations_json", "allocations differ from the accepted plan.")
        try:
            un = Decimal(row.unallocated_budget_usd)
            if un != self.req.budget_usd - tot:
                bad("unallocated_budget_usd", "must equal budget minus the sum of allocations.",
                    _money(self.req.budget_usd - tot), row.unallocated_budget_usd)
        except (InvalidOperation, TypeError):
            bad("unallocated_budget_usd", "not a number.", observed=row.unallocated_budget_usd)
        statuses = {"confirmed", "pending", "unavailable", "partial_window", "projected"}
        for i, m in enumerate(parsed.get("decision_metrics_json", [])):
            p = f"decision_metrics_json[{i}]"
            for k in ("ad_variant_id", "scope", "primary", "secondary"):
                if k not in m:
                    bad(p, f"missing key {k}.")
            for k in ("primary", "secondary"):
                x = m.get(k)
                if not isinstance(x, dict):
                    continue
                need = {"name", "value", "unit", "status"} | ({"operator", "limit", "meets_limit"} if k == "secondary" else set())
                if not need <= set(x):
                    bad(f"{p}.{k}", f"missing keys {sorted(need - set(x))}.")
                if x.get("status") not in statuses:
                    bad(f"{p}.{k}.status", "status not in the allowed set.", observed=x.get("status"))
                if x.get("status") == "pending" and x.get("value") is not None:
                    bad(f"{p}.{k}.value", "a pending value is null.", observed=x.get("value"))
            sec = m.get("secondary") if isinstance(m.get("secondary"), dict) else {}
            if sec.get("meets_limit") not in (True, False, None):
                bad(f"{p}.secondary.meets_limit", "meets_limit is true, false or null.")
        for i, c in enumerate(parsed.get("comparisons_json", [])):
            p = f"comparisons_json[{i}]"
            for k in ("status", "comparison_id", "arms", "varied", "held_fixed"):
                if k not in c:
                    bad(p, f"missing key {k}.")
            for k in ("arms", "varied", "held_fixed"):
                if k in c and (not isinstance(c[k], list) or not all(isinstance(s, str) for s in c[k])):
                    bad(f"{p}.{k}", "must be a list of strings.")
            if c.get("status") == "proposed" and c.get("comparison_id") is not None:
                bad(f"{p}.comparison_id", "proposed needs a null comparison_id.")
            if c.get("status") == "analyzed" and c.get("comparison_id") not in self.ix.ab:
                bad(f"{p}.comparison_id", "analyzed needs a recorded comparison id.", observed=c.get("comparison_id"))
            if c.get("status") not in ("analyzed", "proposed"):
                bad(f"{p}.status", "status is 'analyzed' or 'proposed'.", observed=c.get("status"))
        for i, e in enumerate(parsed.get("evidence_refs_json", [])):
            if not isinstance(e.get("source_id"), str) or not isinstance(e.get("detail"), str):
                bad(f"evidence_refs_json[{i}]", "needs string source_id and detail.")
        for i, c in enumerate(parsed.get("creative_recommendations_json", [])):
            for k in ("ad_variant_id", "element", "proposed_change"):
                if k not in c:
                    bad(f"creative_recommendations_json[{i}]", f"missing key {k}.")


def verify(sb: Sandbox, draft: PlanDraft, register: Register, ledger: LedgerView,
           metrics: dict[Cell, CellMetrics], row: OutputRow | None = None,
           max_total_fn: Callable[..., Decimal] | None = None, labels: str = "hard",
           media_durations: dict[str, float] | None = None) -> Verdict:
    """Check a draft against every hard rule, binding obligation, coverage, inventory, citation and prose rule.

    `labels`: severity of internal ids in client text ("hard" rejects, "advisory" only reports, "off" skips).
    `media_durations`: ad id -> video duration in ms; timestamps past the end are checked only when given."""
    v = _Verifier(sb, draft, register, ledger, metrics, max_total_fn, media_durations)
    v.structural()
    v.obligations()
    v.coverage()
    v.inventory()
    v.citations()
    v.creative_timestamps()
    v.prose()
    if labels != "off":
        v.labels(labels)
    v.comparisons()
    v.reported()
    v.unsupported_primary()
    v.headroom()
    if row is not None:
        v.output(row)
    return Verdict(accepted=not v.hard and not v.notices, violations=v.hard, notices=v.notices, advisories=v.adv)
