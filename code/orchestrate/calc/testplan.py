"""Test cost, supply and timing (final_architecture.md section 6.6)."""
from __future__ import annotations

import math
from datetime import timedelta
from decimal import Decimal

from orchestrate.contracts.obligations import TestTerms

__all__ = ["plan_test"]


def plan_test(terms: TestTerms, budget: Decimal, rollout_total: Decimal) -> dict:
    """Cost = arms x media per arm + setup (or the quoted media total + setup); available = budget - rollout total.

    Delivery days = ceil(required per arm / assignable per day per arm); result date = start +
    delivery days + review days (start is day zero). A missing term gives None, never False.
    `fits_deadline` is present only when `terms.result_deadline` is set.
    """
    if terms.total_media_usd is not None:
        cost = terms.total_media_usd + terms.setup_fee_usd
    else:
        cost = terms.arms * terms.media_per_arm_usd + terms.setup_fee_usd
    available = Decimal(budget) - Decimal(rollout_total)
    days = None
    if terms.required_per_arm is not None and terms.assignable_per_day_per_arm:
        days = math.ceil(terms.required_per_arm / terms.assignable_per_day_per_arm) if terms.required_per_arm else 0
    recipients_ok = None
    if terms.required_per_arm is not None and terms.available_per_arm is not None:
        recipients_ok = terms.available_per_arm >= terms.required_per_arm
    result_date = None
    if terms.start_date is not None and days is not None and terms.review_days is not None:
        result_date = terms.start_date + timedelta(days=days + terms.review_days)
    out = {
        "estimated_cost_usd": cost,
        "available_for_test_usd": available,
        "fits_budget": cost <= available,
        "shortfall_usd": max(Decimal(0), cost - available),
        "delivery_days": days,
        "recipients_ok": recipients_ok,
        "result_date": result_date.isoformat() if result_date else None,
    }
    if terms.result_deadline is not None:
        out["fits_deadline"] = None if result_date is None else result_date <= terms.result_deadline
    return out
