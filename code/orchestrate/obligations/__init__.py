"""Obligation register with grounding (Track D).

The model writes obligations from text. Code checks the grounding and the dates, assigns ids
(O1, O2, ...), and keeps every version. Code never invents or edits an obligation.

Grounding (`ground`):
- every span is a verbatim substring of its source after `text.normalize` (whitespace, quotes,
  dashes); sources: `request.question`, `brief`, a limit id (its `reason`), an ab-test id (its
  assignment_method / changed_element / held_fixed texts), or a field pointer `request.<field>`
  (then the span text must equal that field);
- every numeric parameter appears as a number in at least one span (`$`, `,`, `%` removed;
  110 matches "$110" and "110.00"; small counts may be written as words: "one", "two");
- every date parameter (effective_on, start_date, result_deadline) appears in a span as an ISO
  date or a month-name date; a date without a year is anchored to the year of `as_of`, or to the
  next year when it would fall more than 180 days before `as_of` (`text.anchor_year`);
- every cell reference is a client cell of the case (client scope of the case x campaign ad);
- AMBIGUOUS_PAIRING: a span holding two or more ad ids and two or more money values cannot pair
  one ad with one value, unless another span holds that ad id and value without the ambiguity.

Status after grounding (`Register.add`): `rejected` (with the reason) when grounding fails;
`context` when the obligation takes effect after `as_of`, or when a span quotes a limit row that
is not `in_force`; else `binding`. Among `GroupCap` versions of one `family`, only the latest
effective version binds; the others are `superseded`.
"""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import date
from decimal import Decimal

from pydantic import TypeAdapter

from orchestrate.contracts.obligations import (
    AtMostK, BoundedAudit, CellRef, GroupCap, IndivisibleBlock, LinearAllocationConstraint,
    MinConfirmedOutcomes, Obligation, RegisteredObligation, RolloutTarget, TestTerms, UnitEconomics,
)
from orchestrate.contracts.sandbox import Sandbox
from orchestrate.obligations.text import NUM_RE, dates_in, normalize, numbers_in, to_decimal

__all__ = ["Register", "ground", "cell_refs", "client_cells_ok"]

_OB_ADAPTER = TypeAdapter(Obligation)
_AD_RE = re.compile(r"\bad_\d+\b")


# ---------- source texts ----------

def _source_texts(sb: Sandbox, source: str) -> tuple[list[str] | None, str]:
    """Texts a span may quote. Returns (texts, error)."""
    req = sb.request
    if source == "request.question":
        return [req.question], ""
    if source == "brief":
        return [sb.brief.text], ""
    if source.startswith("request."):
        field = source.split(".", 1)[1]
        if field not in type(req).model_fields or field == "sentences":
            return None, f"unknown request field '{field}'"
        v = getattr(req, field)
        return ["" if v is None else str(v)], ""
    lim = next((l for l in sb.limits if l.limit_id == source), None)
    if lim is not None:
        return [lim.reason or ""], ""
    rows = [r for r in sb.ab_rows if r.comparison_id == source]
    if rows:
        return [t for r in rows for t in (r.assignment_method, r.changed_element, r.held_fixed) if t], ""
    return None, (f"span source '{source}' is not 'request.question', 'brief', 'request.<field>', "
                  "a visible limit id or a visible ab-test id")


def _field_equal(span_text: str, value) -> bool:
    if value is None:
        return normalize(span_text).lower() in ("", "null", "none")
    if isinstance(value, (Decimal, int, float)):
        d = to_decimal(normalize(span_text))
        return d is not None and Decimal(d) == Decimal(str(value))
    return normalize(span_text) == normalize(str(value))


# ---------- parameters ----------

def _numeric_params(ob) -> list[tuple[str, Decimal]]:
    p: list[tuple[str, Decimal | int | None]] = []
    if isinstance(ob, GroupCap):
        p = [("cap_usd", ob.cap_usd)]
    elif isinstance(ob, IndivisibleBlock):
        p = [("price_usd", ob.price_usd)]
    elif isinstance(ob, AtMostK):
        p = [("k", ob.k)]
    elif isinstance(ob, MinConfirmedOutcomes):
        p = [("n", ob.n)]
    elif isinstance(ob, UnitEconomics):
        p = [("value_per_outcome_usd", ob.value_per_outcome_usd)]
        if ob.incentive_per_outcome_usd:
            p.append(("incentive_per_outcome_usd", ob.incentive_per_outcome_usd))
    elif isinstance(ob, TestTerms):
        p = [("media_per_arm_usd", ob.media_per_arm_usd), ("total_media_usd", ob.total_media_usd)]
        if ob.setup_fee_usd:
            p.append(("setup_fee_usd", ob.setup_fee_usd))
        if ob.arms != 2:
            p.append(("arms", ob.arms))
        p += [(k, getattr(ob, k)) for k in ("required_per_arm", "available_per_arm",
                                            "assignable_per_day_per_arm", "review_days")]
    elif isinstance(ob, RolloutTarget):
        if not isinstance(ob.target, str):
            p = [("target", ob.target)]
    elif isinstance(ob, BoundedAudit):
        p = [("denominator", ob.denominator), ("known_events", ob.known_events), ("unresolved", ob.unresolved),
             ("adjudicated", ob.adjudicated)]
        if ob.max_added_per_unresolved != 1:
            p.append(("max_added_per_unresolved", ob.max_added_per_unresolved))
    elif isinstance(ob, LinearAllocationConstraint):
        p = [("bound_usd", ob.bound_usd)]
    return [(k, Decimal(v)) for k, v in p if v is not None]


def _date_params(ob) -> list[tuple[str, date]]:
    out = []
    for k in ("effective_on", "start_date", "result_deadline"):
        v = getattr(ob, k, None)
        if v is not None:
            out.append((k, v))
    return out


def cell_refs(ob) -> list[CellRef]:
    out: list[CellRef] = []
    for k in ("members", "cells"):
        v = getattr(ob, k, None)
        if isinstance(v, list):
            out += v
    if isinstance(getattr(ob, "cell", None), CellRef):
        out.append(ob.cell)
    if isinstance(ob, LinearAllocationConstraint):
        out += [t.cell for t in ob.terms]
    return out


def client_cells_ok(sb: Sandbox, refs: list[CellRef]) -> list[str]:
    """Cell refs that are not client cells of the case, as 'scope|ad' strings."""
    scopes = {s.scope_id for s in sb.scopes if not s.is_peer and s.case_id == sb.request.case_id}
    ads = {a.ad_id for a in sb.ads if not a.is_peer and a.campaign_id == sb.request.campaign_id}
    return [f"{c.scope_id}|{c.ad_id}" for c in refs if c.scope_id not in scopes or c.ad_id not in ads]


def _sanity(ob) -> str:
    if isinstance(ob, GroupCap) and ob.cap_usd < 0:
        return "cap_usd must be >= 0"
    if isinstance(ob, IndivisibleBlock) and ob.price_usd <= 0:
        return "price_usd must be > 0"
    if isinstance(ob, AtMostK) and not 0 <= ob.k < len(ob.members):
        return "k must be >= 0 and smaller than the number of members"
    if isinstance(ob, MinConfirmedOutcomes) and ob.n < 0:
        return "n must be >= 0"
    if isinstance(ob, TestTerms):
        if (ob.media_per_arm_usd is None) == (ob.total_media_usd is None):
            return ("give exactly one media price: media_per_arm_usd (a price for each arm) or total_media_usd "
                    "(one quoted price for the whole test)")
        if min(ob.media_per_arm_usd or 0, ob.total_media_usd or 0, ob.setup_fee_usd) < 0 or ob.arms < 2:
            return "media prices and setup_fee_usd must be >= 0 and arms >= 2"
    if isinstance(ob, RolloutTarget) and not isinstance(ob.target, str) and ob.target < 0:
        return "target must be >= 0"
    if isinstance(ob, BoundedAudit):
        if min(ob.denominator, ob.known_events, ob.unresolved, ob.max_added_per_unresolved) < 0 or ob.denominator == 0:
            return "denominator must be > 0 and counts >= 0"
    if isinstance(ob, LinearAllocationConstraint) and len({(t.cell.scope_id, t.cell.ad_id) for t in ob.terms}) != len(ob.terms):
        return "each cell may appear once in terms"
    return ""


def _money_values(text: str) -> list[Decimal]:
    s = normalize(text)
    out = []
    for m in NUM_RE.finditer(s):
        tail = s[m.end():m.end() + 8].lower()
        head = s[max(0, m.start() - 4):m.start()].lower()
        if m.group(1) or tail.startswith((" usd", " dollar")) or head == "usd ":
            out.append(to_decimal(m.group(0)))
    return [v for v in out if v is not None]


def _pairing_problem(ob, spans) -> str:
    """One ad paired with one money value, quoted from a span that holds several of each."""
    ads = {c.ad_id for c in cell_refs(ob)}
    money = [v for k, v in _numeric_params(ob) if k.endswith("_usd") or k == "target"]
    if len(ads) != 1 or len(money) != 1:
        return ""
    ad, val = next(iter(ads)), money[0]
    ambiguous, isolated = [], False
    for sp in spans:
        ids = set(_AD_RE.findall(normalize(sp.text)))
        vals = _money_values(sp.text)
        holds = ad in ids and any(v == val for v in vals)
        if len(ids) >= 2 and len(set(vals)) >= 2:
            if holds:
                ambiguous.append(sp)
        elif holds:
            isolated = True
    if ambiguous and not isolated:
        return (f"AMBIGUOUS_PAIRING: span '{ambiguous[0].text}' names several ads and several amounts, so it does not "
                f"show that {ad} goes with {val}; add a second span that quotes {ad} with {val} alone")
    return ""


def _restated_ad_limit(sb: Sandbox, ob) -> str:
    """A one-cell GroupCap that quotes that cell's in-force ad limit and is not stricter than it.

    The solver and the verifier already apply every in-force ad limit, so such an item adds no
    constraint. B0 traces: the model retried these items up to 6 times (the limit value is a field,
    not a quote of the limit's reason text). The item stays rejected; the reason ends the retries.
    """
    if not isinstance(ob, GroupCap) or len(ob.members) != 1:
        return ""
    m = ob.members[0]
    lim = sb.in_force_limit(m.scope_id, m.ad_id)
    if lim is None or lim.max_spend_usd is None or ob.cap_usd < lim.max_spend_usd:
        return ""
    if not any(sp.source.split(".", 1)[0] == lim.limit_id for sp in ob.spans):
        return ""
    return (f"REDUNDANT_AD_LIMIT: {lim.limit_id} is the in-force ad limit of {m.scope_id}|{m.ad_id} "
            f"(max {lim.max_spend_usd}); solve_allocation and submit_plan already apply it. Do not register it; "
            "register an obligation from a limit only for a further or stricter rule in its reason text")


def ground(sb: Sandbox, ob) -> tuple[bool, str]:
    """Grounding check of one obligation. Returns (ok, reason); the reason tells the model what to fix."""
    if isinstance(ob, dict):
        ob = _OB_ADAPTER.validate_python(ob)
    redundant = _restated_ad_limit(sb, ob)
    if redundant:
        return False, redundant
    problems: list[str] = []
    for i, sp in enumerate(ob.spans):
        if not normalize(sp.text):
            problems.append(f"spans[{i}] is empty")
            continue
        texts, err = _source_texts(sb, sp.source)
        if texts is None:
            problems.append(f"spans[{i}]: {err}")
            continue
        if sp.source.startswith("request.") and sp.source != "request.question":
            if not _field_equal(sp.text, getattr(sb.request, sp.source.split(".", 1)[1])):
                problems.append(f"spans[{i}]: text '{sp.text}' does not equal the value of {sp.source}")
            continue
        t = normalize(sp.text)
        if not any(t in normalize(x) for x in texts):
            problems.append(f"spans[{i}]: '{sp.text}' is not a verbatim quote of {sp.source}; copy the exact words")
    if problems:
        return False, "; ".join(problems)

    span_nums = [n for sp in ob.spans for n in numbers_in(sp.text, words=True)]
    for k, v in _numeric_params(ob):
        if not any(n == v for n in span_nums):
            return False, (f"parameter {k}={v} does not appear in any span; quote the text that states {v} "
                           f"or correct {k}")
    span_dates = [d for sp in ob.spans for d in dates_in(sp.text, sb.request.as_of)]
    for k, v in _date_params(ob):
        if v not in span_dates:
            return False, (f"date {k}={v.isoformat()} does not appear in any span (ISO or month-name form; a date "
                           f"without a year is read in the year of as_of {sb.request.as_of.isoformat()} or the next)")
    bad = client_cells_ok(sb, cell_refs(ob))
    if bad:
        return False, f"cells {bad} are not client cells of {sb.request.case_id} (client scope x campaign ad)"
    s = _sanity(ob)
    if s:
        return False, s
    if isinstance(ob, BoundedAudit):
        row = next((r for r in sb.secondaries if r.report_id == ob.report_id), None)
        if row is None:
            return False, f"report_id {ob.report_id} is not a visible secondary report of this case"
        if row.delivery_id != ob.delivery_id or row.metric != ob.metric:
            return False, (f"report {ob.report_id} belongs to {row.delivery_id}/{row.metric}, "
                           f"not {ob.delivery_id}/{ob.metric}")
    p = _pairing_problem(ob, ob.spans)
    if p:
        return False, p
    return True, ""


def _context_reason(sb: Sandbox, ob) -> str:
    as_of = sb.request.as_of
    eff = getattr(ob, "effective_on", None)
    if eff is not None and eff > as_of:
        return f"takes effect on {eff.isoformat()}, after as_of {as_of.isoformat()}: context, not enforced"
    for sp in ob.spans:
        lim = next((l for l in sb.limits if l.limit_id == sp.source), None)
        if lim is not None and lim.limit_class != "in_force":
            return (f"quotes limit {lim.limit_id}, which is {lim.limit_class} at as_of {as_of.isoformat()} "
                    f"(effective {lim.effective_on.isoformat()}): context, not enforced")
    return ""


class Register:
    """Append-only obligation register of one case. `all()` gives the latest version of each id."""

    def __init__(self, sb: Sandbox):
        self.sb = sb
        self._latest: dict[str, RegisteredObligation] = {}
        self._history: list[RegisteredObligation] = []
        self._n = 0

    def _put(self, r: RegisteredObligation) -> RegisteredObligation:
        self._latest[r.obligation_id] = r
        self._history.append(r)
        return r

    def add(self, items: list) -> list[RegisteredObligation]:
        out = []
        for raw in items:
            ob = _OB_ADAPTER.validate_python(raw) if isinstance(raw, dict) else raw
            self._n += 1
            oid = f"O{self._n}"
            ok, reason = ground(self.sb, ob)
            if not ok:
                status = "rejected"
            else:
                reason = _context_reason(self.sb, ob)
                status = "context" if reason else "binding"
            out.append(self._put(RegisteredObligation(obligation_id=oid, status=status, reason=reason, body=ob)))
        self._resolve_families()
        return [self._latest[r.obligation_id] for r in out]

    def withdraw(self, ids: list[str], reason: str) -> list[RegisteredObligation]:
        out = []
        for oid in ids:
            cur = self._latest.get(oid)
            if cur is None:
                raise KeyError(f"unknown obligation id {oid}")
            out.append(self._put(cur.model_copy(update={"status": "withdrawn", "version": cur.version + 1,
                                                        "reason": reason})))
        self._resolve_families()
        return [self._latest[o] for o in ids]

    def _resolve_families(self) -> None:
        """Among dated GroupCap versions of one family, the latest effective_on <= as_of binds."""
        fam: dict[str, list[RegisteredObligation]] = defaultdict(list)
        for r in self._latest.values():
            if isinstance(r.body, GroupCap) and r.body.family and r.status in ("binding", "superseded"):
                fam[r.body.family].append(r)
        for members in fam.values():
            key = lambda r: (r.body.effective_on or date.min, int(r.obligation_id[1:]))  # noqa: E731
            winner = max(members, key=key)
            for r in members:
                want = "binding" if r is winner else "superseded"
                if r.status != want:
                    why = "" if want == "binding" else f"superseded by {winner.obligation_id} in family {r.body.family}"
                    self._put(r.model_copy(update={"status": want, "version": r.version + 1, "reason": why}))

    def binding(self) -> list[RegisteredObligation]:
        return [r for r in self.all() if r.status == "binding"]

    def all(self) -> list[RegisteredObligation]:
        return sorted(self._latest.values(), key=lambda r: int(r.obligation_id[1:]))

    def get(self, oid: str) -> RegisteredObligation | None:
        return self._latest.get(oid)

    def history(self) -> list[RegisteredObligation]:
        return list(self._history)
