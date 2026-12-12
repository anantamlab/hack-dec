"""Statistics and the bounded-audit recipe (final_architecture.md section 6.6). Integer arithmetic decides."""
from __future__ import annotations

import math
from decimal import Decimal
from fractions import Fraction

from orchestrate.calc.metrics import display

__all__ = ["wilson_interval", "bounded_audit"]


def wilson_interval(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval for k successes in n trials, as proportions in [0, 1]."""
    if n <= 0:
        raise ValueError("n must be positive")
    if not 0 <= k <= n:
        raise ValueError("k must be in [0, n]")
    p = k / n
    z2 = z * z
    denom = 1 + z2 / n
    centre = (p + z2 / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def bounded_audit(known: int, unresolved: int, max_added: int, denominator: int, op: str, limit: Decimal) -> dict:
    """Best and worst case of a pending rate whose denominator is fixed.

    `<=` limit: best = known/den, worst = (known + unresolved*max_added)/den;
    tolerated_additional = floor(L*den/100) - known; pass when it is >= unresolved*max_added.
    `>=` limit: endpoints swap (the unresolved items may add nothing): best = (known + u*m)/den,
    worst = known/den; tolerated_additional = known + u*m - ceil(L*den/100) = how many of the possible
    additional events may fail to occur while the limit still holds; pass when it is >= u*m.
    In both cases `already_over_limit` = tolerated < 0 and `zero_slack` = tolerated == u*m.
    """
    if denominator <= 0:
        raise ValueError("denominator must be positive")
    if min(known, unresolved, max_added) < 0:
        raise ValueError("counts must be non-negative")
    added = unresolved * max_added
    if known + added > denominator:
        raise ValueError("known + unresolved*max_added exceeds the denominator")
    lim = Fraction(limit)
    bound = lim * denominator / 100
    low, high = Fraction(100 * known, denominator), Fraction(100 * (known + added), denominator)
    if op == "<=":
        best, worst = low, high
        tolerated = math.floor(bound) - known
    elif op == ">=":
        best, worst = high, low
        tolerated = known + added - math.ceil(bound)
    else:
        raise ValueError(f"unknown operator {op!r}")
    return {
        "best_case_pct": display(best, "percent"),
        "worst_case_pct": display(worst, "percent"),
        "best_case_exact": (best.numerator, best.denominator),
        "worst_case_exact": (worst.numerator, worst.denominator),
        "tolerated_additional": tolerated,
        "max_additional": added,
        "passes": tolerated >= added,
        "zero_slack": tolerated == added,
        "already_over_limit": tolerated < 0,
    }
