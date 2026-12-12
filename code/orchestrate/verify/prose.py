"""Prose-number check: every number written in prose must be a member of the plan's bound set."""
from __future__ import annotations

import re
from bisect import bisect_left
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from itertools import combinations

from pydantic import BaseModel

from orchestrate.obligations.text import numbers_in, prose_numbers

_Q = {p: Decimal(1).scaleb(-p) for p in range(0, 7)}


def _rnd(x: Decimal, places: int) -> Decimal:
    return x.quantize(_Q[min(places, 6)], rounding=ROUND_HALF_UP)


def record_numbers(rec) -> list[Decimal]:
    """Numeric fields and numbers inside text fields of a sandbox record (or a list of records)."""
    if isinstance(rec, list):
        return [n for r in rec for n in record_numbers(r)]
    out: list[Decimal] = []
    if not isinstance(rec, BaseModel):
        return out
    for name in type(rec).model_fields:
        v = getattr(rec, name)
        if isinstance(v, bool) or v is None or isinstance(v, date):
            continue
        if isinstance(v, (int, Decimal)):
            out.append(Decimal(v))
        elif isinstance(v, float):
            out.append(Decimal(str(v)))
        elif isinstance(v, str):
            out += numbers_in(v, glued=True)
        elif isinstance(v, list):
            for x in v:
                if isinstance(x, str):
                    out += numbers_in(x, glued=True)
    return out


# calc operations whose operands the model supplies: their operands are not evidence
CALC_FORMULAS = {"rate", "ratio", "per_100", "net_value", "projection_floor", "stress_test", "wilson_low", "wilson_high",
                 "difference", "sum", "bounded_audit"}


def value_numbers(dv, operands: bool = True) -> list[Decimal]:
    """Display value, the exact value rounded to 0, 1 and 2 decimals, and numeric operands of a D entry."""
    out: list[Decimal] = []
    if isinstance(dv.display, (int, float)) and not isinstance(dv.display, bool):
        out.append(Decimal(str(dv.display)))
    if dv.exact is not None and dv.exact[1] != 0:
        f = Fraction(dv.exact[0], dv.exact[1])
        x = Decimal(f.numerator) / Decimal(f.denominator)
        out += [x] + [_rnd(x, p) for p in (0, 1, 2)]
    for v in (dv.operands.values() if operands else ()):
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            out.append(Decimal(str(v)))
        elif isinstance(v, str):
            out += numbers_in(v)
    return out


def pair_closure(base: list[Decimal]) -> set[Decimal]:
    """Base values plus sums and absolute differences of every pair."""
    u = sorted(set(base))
    out = set(u)
    for a, b in combinations(u, 2):
        out.add(a + b)
        out.add(abs(a - b))
    for a in u:
        out.add(a + a)
    return out


class BoundSet:
    def __init__(self, values):
        # absolute values too: prose writes "a loss of $5" for a net value of -5
        self.values = sorted({abs(Decimal(v)) for v in values} | {Decimal(v) for v in values})

    def matches(self, written: Decimal, places: int) -> bool:
        # a bound value matches when rounded half-up to the written precision (4.2105 -> "4.21", "4.2"; 6.0 -> "6")
        i = bisect_left(self.values, written - 1)
        while i < len(self.values) and self.values[i] <= written + 1:
            if _rnd(self.values[i], places) == written:
                return True
            i += 1
        return False

    def nearest(self, written: Decimal, k: int = 3) -> list[str]:
        return [_fmt(b) for b in sorted(self.values, key=lambda b: (abs(b - written), b))[:k]]


def _fmt(d: Decimal) -> str:
    if d.as_tuple().exponent < -4:
        d = _rnd(d, 4)
    return format(d.normalize(), "f")


def unbound_numbers(text: str, bound: BoundSet) -> list[tuple[str, Decimal, int]]:
    return [(tok, v, p) for tok, v, p in prose_numbers(text) if not bound.matches(v, p)]


# Internal ids the client cannot read: D (ledger values), M (media observations), J (judgments),
# O (obligations), Q (request sentences); also "M?" style placeholders. Same token boundaries as a word.
INTERNAL_ID_RE = re.compile(r"(?<![A-Za-z0-9_\-./$])([DMJOQ])(\d{1,3}|\?)(?![A-Za-z0-9_]|\.\d)")
_PERIOD_RE = re.compile(r"^Q[1-4]$")
_YEAR_AFTER = re.compile(r"^\s*(?:FY\s?)?'?(?:\d{4}|\d{2})\b")


def internal_ids(text: str, allowed: set[str]) -> list[str]:
    """Internal id tokens written in client text. Tokens that the request, the brief or the ad copy
    themselves use (allowed) and calendar quarters followed by a year ("Q3 2026") are words, not ids."""
    out: list[str] = []
    for m in INTERNAL_ID_RE.finditer(text or ""):
        tok = m.group(0)
        if tok in allowed:
            continue
        if _PERIOD_RE.match(tok) and _YEAR_AFTER.match(text[m.end():]):
            continue
        out.append(tok)
    return out


def id_tokens(texts) -> set[str]:
    return {m.group(0) for t in texts for m in INTERNAL_ID_RE.finditer(t or "")}
