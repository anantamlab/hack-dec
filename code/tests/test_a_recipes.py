"""Track A: deterministic recipes (bounded audit, test plan, projection, Wilson interval)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from hypothesis import given, settings, strategies as st
from scipy.stats import binomtest, norm

from orchestrate.calc.projection import projection_floor
from orchestrate.calc.stats import bounded_audit, wilson_interval
from orchestrate.calc.testplan import plan_test
from orchestrate.contracts import obligations as ob

SP = [ob.Span(source="request.question", text="x")]


def test_bounded_audit_zero_known_passes_with_zero_slack():
    r = bounded_audit(0, 2, 1, 100, "<=", Decimal(2))
    assert (r["best_case_pct"], r["worst_case_pct"], r["tolerated_additional"]) == (0.0, 2.0, 2)
    assert r["passes"] and r["zero_slack"] and not r["already_over_limit"]


def test_bounded_audit_one_known_fails():
    r = bounded_audit(1, 2, 1, 100, "<=", Decimal(2))
    assert (r["best_case_pct"], r["worst_case_pct"], r["tolerated_additional"]) == (1.0, 3.0, 1)
    assert not r["passes"] and not r["zero_slack"] and not r["already_over_limit"]


def test_bounded_audit_over_limit_and_ge():
    assert bounded_audit(3, 1, 1, 100, "<=", Decimal(2))["already_over_limit"]
    r = bounded_audit(93, 2, 1, 100, ">=", Decimal(94))
    assert (r["best_case_pct"], r["worst_case_pct"]) == (95.0, 93.0) and not r["passes"]
    r = bounded_audit(94, 2, 1, 100, ">=", Decimal(94))
    assert r["passes"] and r["tolerated_additional"] == 2 and r["zero_slack"]
    with pytest.raises(ValueError):
        bounded_audit(99, 2, 1, 100, "<=", Decimal(2))


@settings(max_examples=300, derandomize=True, database=None)
@given(st.integers(1, 200), st.data())
def test_bounded_audit_pass_equals_worst_case_check(den, data):
    known = data.draw(st.integers(0, den))
    unresolved = data.draw(st.integers(0, den - known))
    lim = Decimal(data.draw(st.integers(0, 1000))) / 10
    for op in ("<=", ">="):
        r = bounded_audit(known, unresolved, 1, den, op, lim)
        worst = (known + unresolved) if op == "<=" else known
        ok = 100 * worst <= lim * den if op == "<=" else 100 * worst >= lim * den
        assert r["passes"] == ok


def _terms(**kw):
    base = dict(spans=SP, media_per_arm_usd=Decimal(25), setup_fee_usd=Decimal(0))
    base.update(kw)
    return ob.TestTerms(**base)


def test_plan_test_budget_fits_and_not():
    r = plan_test(_terms(), Decimal(150), Decimal(90))
    assert (r["estimated_cost_usd"], r["available_for_test_usd"], r["fits_budget"]) == (50, 60, True)
    r = plan_test(_terms(), Decimal(150), Decimal(120))
    assert (r["available_for_test_usd"], r["fits_budget"], r["shortfall_usd"]) == (30, False, 20)
    assert "fits_deadline" not in r and r["result_date"] is None


def test_plan_test_dates():
    t = _terms(media_per_arm_usd=Decimal(22), setup_fee_usd=Decimal(6), required_per_arm=15, available_per_arm=34,
               assignable_per_day_per_arm=18, review_days=2, start_date=date(2027, 1, 28))
    r = plan_test(t, Decimal(150), Decimal(90))
    assert r["estimated_cost_usd"] == 50 and r["delivery_days"] == 1 and r["recipients_ok"]
    assert r["result_date"] == "2027-01-31" and "fits_deadline" not in r
    r = plan_test(t.model_copy(update={"result_deadline": date(2027, 1, 31)}), Decimal(150), Decimal(90))
    assert r["fits_deadline"] is True
    r = plan_test(t.model_copy(update={"result_deadline": date(2027, 1, 30)}), Decimal(150), Decimal(90))
    assert r["fits_deadline"] is False
    r = plan_test(t.model_copy(update={"review_days": None, "result_deadline": date(2027, 1, 30)}), Decimal(150), Decimal(90))
    assert r["result_date"] is None and r["fits_deadline"] is None
    r = plan_test(t.model_copy(update={"available_per_arm": 10}), Decimal(150), Decimal(90))
    assert r["recipients_ok"] is False


def test_projection_floor():
    assert projection_floor(Decimal(150), Decimal("1472.73"), 108) == 10
    assert projection_floor(Decimal(100), Decimal(50), 7) == 14
    assert projection_floor(Decimal("99.99"), Decimal(50), 7) == 13
    with pytest.raises(ValueError):
        projection_floor(Decimal(1), Decimal(0), 1)


@pytest.mark.parametrize("k,n", [(0, 10), (1, 16), (5, 20), (93, 100), (100, 100), (7, 309)])
def test_wilson_matches_scipy(k, n):
    z = float(norm.ppf(0.975))
    lo, hi = wilson_interval(k, n, z)
    ci = binomtest(k, n).proportion_ci(confidence_level=0.95, method="wilson")
    assert lo == pytest.approx(ci.low, abs=1e-12) and hi == pytest.approx(ci.high, abs=1e-12)
    with pytest.raises(ValueError):
        wilson_interval(1, 0)


@pytest.mark.parametrize("k,n,low,high", [(81, 263, 0.2553, 0.3662), (15, 148, 0.0624, 0.1605),
                                          (0, 20, 0.0, 0.1611), (1, 29, 0.0061, 0.1718)])
def test_wilson_default_z_matches_newcombe_1998_table(k, n, low, high):
    """Published values (Newcombe 1998, Stat Med 17:857, Table I, score method), library-independent.

    The calc tool calls wilson_interval(k, n) with the default z=1.96, which the SciPy test above does not cover.
    """
    lo, hi = wilson_interval(k, n)
    assert round(lo, 4) == low and round(hi, 4) == high
