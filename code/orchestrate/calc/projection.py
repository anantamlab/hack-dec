"""Block projection recipe: floor(price / historical spend x historical outcomes)."""
from __future__ import annotations

import math
from decimal import Decimal
from fractions import Fraction

__all__ = ["projection_floor", "projection_exact"]


def projection_exact(price: Decimal, hist_spend: Decimal, hist_outcomes: int) -> Fraction:
    if Fraction(hist_spend) <= 0:
        raise ValueError("historical spend must be positive")
    return Fraction(price) / Fraction(hist_spend) * hist_outcomes


def projection_floor(price: Decimal, hist_spend: Decimal, hist_outcomes: int) -> int:
    """Whole projected outcomes, rounded down on the exact rational."""
    return math.floor(projection_exact(price, hist_spend, hist_outcomes))
