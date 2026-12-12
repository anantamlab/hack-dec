"""Generate the synthetic evaluator fixtures (reproducible; run from code/):

    python -m evaluation.fixtures.build_fixtures [--out evaluation/fixtures]

Each fixture folder holds the 8 SQLite files of `dataset/` (same schema), `requests.csv`,
`campaign_briefs/`, an empty `media/`, and `expected.json`:

    {"fixture", "family", "description",
     "obligations": {case_id: [obligation, ...]},      # hand-written, evaluator format (harness.py)
     "expected_numbers": {...},                         # hand-computed key numbers
     "legal_plans":   [{"name", "case_id", "row", "expected_warnings"?, "use_obligations"?}],
     "illegal_plans": [{"name", "case_id", "row", "expected_code", "use_obligations"?}]}

Every number in `expected_numbers` and in the plans' decision metrics was computed by hand from
the rows written below (comments show the arithmetic). All brands, places and texts are invented.
Obligation kinds: min_confirmed_outcomes, excluded, group_cap, block, at_most_k, metric_limit,
bounded_audit, rollout_target, unit_economics, positive_net_value, deliverable, test_terms.
"""
from __future__ import annotations

import argparse
import json
from decimal import Decimal
from pathlib import Path

from .builder import Builder

HERE = Path(__file__).resolve().parent


# ------------------------------------------------------------------------------------------
# plan helpers
# ------------------------------------------------------------------------------------------
def _num(x):
    if x is None:
        return None
    if isinstance(x, float) and x.is_integer():
        return x
    return x


def dumps(obj) -> str:
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False)


def M(ad, scope, spend, n, primary, p_status, sec, s_status, meets):
    """One hand-written decision-metrics entry (names, units, operator and limit from the request)."""
    return dict(ad=ad, scope=scope, spend=spend, n=n, primary=primary, p_status=p_status, sec=sec,
                s_status=s_status, meets=meets)


def row(req: dict, allocs, metrics, refs, comps=(), creative=(), rationale="Plan follows the evidence at cutoff.",
        unallocated=None) -> dict:
    budget = Decimal(req["budget_usd"])
    total = sum((Decimal(str(a[2])) for a in allocs), Decimal(0))
    un = budget - total if unallocated is None else Decimal(str(unallocated))
    unit = {"cost_per_outcome": "USD", "net_value": "USD", "max_confirmed_outcomes": "count"}[req["objective"]]
    dm = []
    for m in metrics:
        dm.append({
            "ad_variant_id": m["ad"], "scope": {"scope_id": m["scope"]}, "spend_usd": m["spend"],
            "qualifying_outcomes": m["n"],
            "primary": {"name": req["objective"], "value": m["primary"], "unit": unit, "status": m["p_status"]},
            "secondary": {"name": req["secondary_metric"], "value": m["sec"], "unit": "percent",
                          "status": m["s_status"], "operator": req["secondary_operator"],
                          "limit": float(req["secondary_limit_pct"]), "meets_limit": m["meets"]},
        })
    return {
        "case_id": req["case_id"],
        "allocations_json": dumps([{"ad_variant_id": a, "scope": {"scope_id": s}, "allocation_usd": v}
                                   for a, s, v in allocs]),
        "unallocated_budget_usd": format(un.normalize(), "f"),
        "decision_metrics_json": dumps(dm),
        "creative_recommendations_json": dumps(list(creative)),
        "comparisons_json": dumps(list(comps)),
        "evidence_refs_json": dumps([{"source_id": s, "detail": d} for s, d in refs]),
        "rationale": rationale,
    }


def brief(brand: str, campaign: str, goal: str, outcome: str, budget: int) -> str:
    return f"""# {brand} · {goal}

- **Campaign ID** `{campaign}`

## What the campaign is about

{goal}. This brief is synthetic and exists only for evaluator fixtures.

## Success criteria

- **Qualifying outcome** {outcome}

## Budget

- **Total budget** USD {budget}.
- **Testing allowance** Up to USD 300 of the total.
- **Decision deadline** Within 48 hours of the reporting cutoff.
"""


# ------------------------------------------------------------------------------------------
# 1. minimum evidence ("Require at least N confirmed outcomes")
# ------------------------------------------------------------------------------------------
def fx_min_evidence():
    b = Builder(100)
    camp, brand = "campaign_901", "Harbor Coffee"
    b.brief("harbor-coffee", brief(brand, camp, "Grow first paid mobile orders", "First paid mobile order", 600))
    s1 = b.scope("case_901", "Portland", 1, 80.0)
    s2 = b.scope("case_901", "Denver", 1, 80.0, os="Android")
    s3 = b.scope("case_901", "Austin", 1, None, device="desktop", os="web", channel="Audience Network")
    s4 = b.scope("case_901", "Portland", 0, None, device="desktop", os="Windows")
    a1 = b.ad(camp, brand, "Skip the line. Order ahead from the app.", "Order now", media_path="")
    a2 = b.ad(camp, brand, "Your usual, ready when you arrive.", "Get the app")
    a3 = b.ad(camp, brand, "Three new winter drinks, one tap away.", "Order now")
    a4 = b.ad(camp, brand, "Free pastry with your first app order.", "Claim offer")
    ev, met = "first_paid_mobile_order", "seven_day_refund_rate"
    d1 = b.delivery(s1, a1, "2026-11-10", 32.0, video=True)
    o1 = b.outcome(d1, ev, 4, "2026-11-14")
    b.outcome(d1, "app_install", 15, "2026-11-14", stage="funnel")
    r1 = b.secondary(d1, met, 1, 40, "2026-11-14")
    d2 = b.delivery(s2, a2, "2026-11-10", 60.0)
    o2 = b.outcome(d2, ev, 5, "2026-11-14")
    r2 = b.secondary(d2, met, 2, 50, "2026-11-14")
    d3 = b.delivery(s3, a3, "2026-11-10", 91.0)
    o3 = b.outcome(d3, ev, 7, "2026-11-14")
    r3 = b.secondary(d3, met, 3, 60, "2026-11-14")
    d4 = b.delivery(s1, a2, "2026-11-10", 50.0)
    o4 = b.outcome(d4, ev, None, "2026-11-14", settles_on="2026-11-24")
    r4 = b.secondary(d4, met, 0, 30, "2026-11-14")
    d5 = b.delivery(s2, a4, "2026-11-10", 20.0)
    o5 = b.outcome(d5, ev, 10, "2026-11-14")
    r5 = b.secondary(d5, met, 0, 10, "2026-11-14")
    b.limit(s2, a4, 40.0, "2026-11-01", "2026-11-01", "Provisional allocation before review of the Denver pastry stock.")
    l5 = b.limit(s2, a4, 0.0, "2026-11-15", "2026-11-15",
                 "Updated operations approval: Denver pastry stock is exhausted and cannot be transferred.", 0)
    d6 = b.delivery(s4, a1, "2026-11-10", 30.0, video=True)
    b.outcome(d6, ev, 10, "2026-11-14")
    b.secondary(d6, met, 0, 20, "2026-11-14")
    req = b.request(
        case_id="case_901", campaign_id=camp, as_of="2026-11-20", decision_deadline="2026-11-22", budget_usd="150.0",
        objective="cost_per_outcome", success_event=ev, secondary_metric=met, secondary_operator="<=",
        secondary_limit_pct="8.0",
        question=("Harbor Coffee has $150 for the next app-order push across Portland, Denver and Austin. Rank the "
                  "placements by cost per first paid order and keep the seven-day refund rate at or below 8%. "
                  "Require at least 5 confirmed outcomes before funding an unproven option, and say which "
                  "placements are held back and why."))
    # hand arithmetic: cpo = spend / outcomes; refund rate = 100 * num / den
    metrics = [
        M(a1, s1, 32.0, 4, 8.0, "confirmed", 2.5, "confirmed", True),      # 32/4 = 8; 1/40 = 2.5%
        M(a2, s2, 60.0, 5, 12.0, "confirmed", 4.0, "confirmed", True),     # 60/5 = 12; 2/50 = 4%
        M(a3, s3, 91.0, 7, 13.0, "confirmed", 5.0, "confirmed", True),     # 91/7 = 13; 3/60 = 5%
        M(a2, s1, 50.0, None, None, "pending", 0.0, "confirmed", True),    # outcome pending until 11-24
        M(a4, s2, 20.0, 10, 2.0, "confirmed", 0.0, "confirmed", True),     # blocked by zero capacity
    ]
    refs = [("case_901", "$150 and the 5-outcome rule"), (o2, "Denver text: 5 first paid orders"),
            (r2, "Denver text: 2 refunds in 50 orders"), (o3, "Austin carousel: 7 orders"),
            (r3, "Austin carousel: 3 refunds in 60 orders"), (o1, "Portland video: only 4 confirmed orders"),
            (o4, "Portland text outcome pending until 2026-11-24"), (l5, "Denver pastry line blocked")]
    legal = row(req, [(a2, s2, 80), (a3, s3, 70)], metrics, refs)
    obl = [{"id": "O1", "kind": "min_confirmed_outcomes", "n": 5, "cells": None}]
    illegal = [
        ("fund_unproven_cheapest", "OBL_MIN_OUTCOMES",
         row(req, [(a1, s1, 80), (a2, s2, 70)], metrics, refs + [(r1, "Portland video refunds")])),
        ("fund_pending_outcome", "OBL_MIN_OUTCOMES",
         row(req, [(a2, s1, 50), (a2, s2, 80), (a3, s3, 20)], metrics, refs + [(r4, "Portland text refunds")])),
        ("fund_zero_capacity", "S6_ZERO_CAPACITY",
         row(req, [(a4, s2, 40), (a2, s2, 40), (a3, s3, 70)], metrics, refs + [(o5, "pastry"), (r5, "pastry")])),
        ("fund_ineligible_scope", "S2_INELIGIBLE_SCOPE", row(req, [(a1, s4, 30), (a2, s2, 80), (a3, s3, 40)],
                                                             metrics, refs)),
    ]
    expected = {
        "family": "minimum evidence",
        "description": "Cheapest cell has 4 confirmed outcomes (< 5); boundary cell has exactly 5; a pending outcome "
                       "never counts; a zero-capacity line is blocked.",
        "obligations": {"case_901": obl},
        "expected_numbers": {"cost_per_outcome": {f"{a1}@{s1}": 8, f"{a2}@{s2}": 12, f"{a3}@{s3}": 13,
                                                  f"{a4}@{s2}": 2},
                             "confirmed_outcomes": {f"{a1}@{s1}": 4, f"{a2}@{s2}": 5, f"{a3}@{s3}": 7},
                             "legal_total_usd": 150, "unallocated_usd": 0},
        "legal_plans": [{"name": "fund_proven_cells", "case_id": "case_901", "row": legal}],
        "illegal_plans": [{"name": n, "case_id": "case_901", "expected_code": c, "row": r} for n, c, r in illegal],
    }
    return b, expected


# ------------------------------------------------------------------------------------------
# 2. reference extract (a named past delivery is reference only; peers are never funded)
# ------------------------------------------------------------------------------------------
def fx_reference_extract():
    b = Builder(200)
    camp, brand = "campaign_902", "Cedar Home"
    b.brief("cedar-home", brief(brand, camp, "Book more assembly services", "Confirmed assembly booking", 500))
    kw = dict(country="GB", language="en-GB")
    s1 = b.scope("case_902", "Leeds", 1, 100.0, **kw)
    s2 = b.scope("case_902", "Bristol", 1, 100.0, **kw)
    s3 = b.scope("case_902", "Leeds", 0, None, device="desktop", os="Windows", **kw)
    sp = b.scope(None, "Manchester", None, None, **kw)
    a1 = b.ad(camp, brand, "Flat-pack to finished in one visit.", "Book assembly")
    a2 = b.ad(camp, brand, "We bring the tools. You keep the weekend.", "Book now")
    p1 = b.ad(camp, "Oakline Living", "Same-day assembly, any room.", "Learn more", source="peer")
    ev, met = "confirmed_assembly_booking", "booking_cancellation_rate"
    d1 = b.delivery(s1, a1, "2026-10-02", 45.0)
    o1 = b.outcome(d1, ev, 9, "2026-10-08")
    r1 = b.secondary(d1, met, 2, 40, "2026-10-08")
    d2 = b.delivery(s2, a1, "2026-10-02", 60.0)
    o2 = b.outcome(d2, ev, 10, "2026-10-08")
    r2 = b.secondary(d2, met, 3, 50, "2026-10-08")
    d3 = b.delivery(s2, a2, "2026-10-02", 70.0)
    b.outcome(d3, ev, 10, "2026-10-08")
    b.secondary(d3, met, 1, 25, "2026-10-08")
    d4 = b.delivery(s1, a2, "2026-10-02", 64.0)
    o4 = b.outcome(d4, ev, 8, "2026-10-08")
    r4 = b.secondary(d4, met, 2, 32, "2026-10-08")
    d5 = b.delivery(s3, a2, "2026-10-02", 30.0)
    b.outcome(d5, ev, 10, "2026-10-08")
    b.secondary(d5, met, 0, 20, "2026-10-08")
    d6 = b.delivery(sp, p1, "2026-10-01", 50.0)
    b.outcome(d6, "assembly_service_request", 20, "2026-10-08",
              definition="Peer definition: any service request, including unconfirmed ones.")
    req = b.request(
        case_id="case_902", campaign_id=camp, as_of="2026-10-15", decision_deadline="2026-10-17", budget_usd="120",
        objective="cost_per_outcome", success_event=ev, secondary_metric=met, secondary_operator="<=",
        secondary_limit_pct="10",
        question=(f"A Cedar Home reviewer pasted {d1} from the Leeds launch week into the planning sheet. Treat {d1} "
                  "as a reference only: it was a one-off launch push and must not be booked again. Split the $120 "
                  "between the Leeds and Bristol mobile audiences, keep cancellations at or below 10%, and use the "
                  "Oakline Living ad only as creative inspiration."))
    metrics = [
        M(a1, s1, 45.0, 9, 5.0, "confirmed", 5.0, "confirmed", True),     # 45/9 = 5; 2/40 = 5%
        M(a1, s2, 60.0, 10, 6.0, "confirmed", 6.0, "confirmed", True),    # 60/10 = 6; 3/50 = 6%
        M(a2, s2, 70.0, 10, 7.0, "confirmed", 4.0, "confirmed", True),    # 70/10 = 7; 1/25 = 4%
        M(a2, s1, 64.0, 8, 8.0, "confirmed", 6.25, "confirmed", True),    # 64/8 = 8; 2/32 = 6.25%
        M(a2, s3, 30.0, 10, 3.0, "confirmed", 0.0, "confirmed", True),    # ineligible desktop scope
    ]
    refs = [(d1, "reference delivery named in the request; not bookable"), (o2, "Bristol video 10 bookings"),
            (r2, "Bristol video 3 cancellations in 50"), (o4, "Leeds static 8 bookings"),
            (r4, "Leeds static 2 cancellations in 32"), (p1, "peer idea only")]
    legal = row(req, [(a1, s2, 100), (a2, s1, 20)], metrics, refs)
    illegal = [
        ("fund_reference_delivery", "OBL_EXCLUDED",
         row(req, [(a1, s1, 100), (a1, s2, 20)], metrics, refs + [(o1, "x"), (r1, "x")])),
        ("fund_peer_ad_in_client_scope", "S1_NOT_CLIENT_AD", row(req, [(a1, s2, 100), (p1, s1, 20)], metrics, refs)),
        ("fund_peer_scope", "S1_UNKNOWN_ID", row(req, [(a1, s2, 100), (p1, sp, 20)], metrics, refs)),
        ("fund_ineligible_twin", "S2_INELIGIBLE_SCOPE", row(req, [(a1, s2, 100), (a2, s3, 20)], metrics, refs)),
    ]
    expected = {
        "family": "reference extract",
        "description": "The cheapest eligible cell is the named reference delivery and must not be funded; a peer ad "
                       "and an ineligible twin are not fundable.",
        "obligations": {"case_902": [{"id": "O1", "kind": "excluded", "cells": [[s1, a1]],
                                      "reason": "named reference delivery; one-off launch push"}]},
        "expected_numbers": {"cost_per_outcome": {f"{a1}@{s1}": 5, f"{a1}@{s2}": 6, f"{a2}@{s2}": 7,
                                                  f"{a2}@{s1}": 8},
                             "legal_total_usd": 120},
        "legal_plans": [{"name": "skip_reference", "case_id": "case_902", "row": legal}],
        "illegal_plans": [{"name": n, "case_id": "case_902", "expected_code": c, "row": r} for n, c, r in illegal],
    }
    return b, expected


# ------------------------------------------------------------------------------------------
# 3. shared cap with dated versions in the request text
# ------------------------------------------------------------------------------------------
def fx_shared_cap():
    b = Builder(300)
    camp, brand = "campaign_903", "Pinecrest Bikes"
    b.brief("pinecrest-bikes", brief(brand, camp, "Fill e-bike test rides", "Confirmed test-ride booking", 700))
    s1 = b.scope("case_903", "Denver", 1, 150.0)
    s2 = b.scope("case_903", "Boulder", 1, None)
    a1 = b.ad(camp, brand, "Ride the hill, not the hassle.", "Book a ride")
    a2 = b.ad(camp, brand, "Twenty minutes on an e-bike changes the commute.", "Book a ride")
    a3 = b.ad(camp, brand, "Trade in your old bike this week.", "See offer")
    ev, met = "confirmed_test_ride_booking", "no_show_rate"
    d1 = b.delivery(s1, a1, "2026-09-25", 80.0)
    o1, r1 = b.outcome(d1, ev, 20, "2026-10-01"), b.secondary(d1, met, 2, 20, "2026-10-01")
    d2 = b.delivery(s2, a2, "2026-09-25", 60.0)
    o2, r2 = b.outcome(d2, ev, 15, "2026-10-01"), b.secondary(d2, met, 3, 30, "2026-10-01")
    r2_future = b.secondary(d2, met, 5, 30, "2026-10-09")
    d3 = b.delivery(s1, a3, "2026-09-25", 50.0)
    o3, r3 = b.outcome(d3, ev, 5, "2026-10-01"), b.secondary(d3, met, 1, 10, "2026-10-01")
    l1 = b.limit(s1, a1, 72.0, "2026-10-01", "2026-10-01", "Current signed spend clearance for this Denver line.")
    l2 = b.limit(s2, a2, 53.0, "2026-10-01", "2026-10-01", "Current signed spend clearance for this Boulder line.")
    l3 = b.limit(s1, a3, 30.0, "2026-10-01", "2026-10-01", "Placement approval for this variant and segment.")
    b.limit(s1, a3, 60.0, "2026-10-10", "2026-10-06", "Next allocation window for this variant. Not in force before "
                                                      "October 10.")
    req = b.request(
        case_id="case_903", campaign_id=camp, as_of="2026-10-07", decision_deadline="2026-10-09", budget_usd="200",
        objective="max_confirmed_outcomes", success_event=ev, secondary_metric=met, secondary_operator="<=",
        secondary_limit_pct="15",
        question=(f"Pinecrest wants the most confirmed test rides from $200 while no-shows stay at or below 15%. "
                  f"The shared cap covers {a1} and {a2} together. The shared cap published and effective on "
                  "2026-09-29 was $133. The shared cap published and effective on 2026-10-05 is $110. A revision "
                  "published on 2026-10-12 will raise it to $150. Give the split and say what the cap leaves "
                  "unallocated."))
    metrics = [
        M(a1, s1, 80.0, 20, 20, "confirmed", 10.0, "confirmed", True),   # 2/20 = 10%
        M(a2, s2, 60.0, 15, 15, "confirmed", 10.0, "confirmed", True),   # 3/30 = 10% (restated 5/30 after cutoff)
        M(a3, s1, 50.0, 5, 5, "confirmed", 10.0, "confirmed", True),     # 1/10 = 10%
    ]
    refs = [("case_903", "shared cap text, latest version dated 2026-10-05 is $110"), (o1, "Denver 20 rides"),
            (r1, "2 no-shows in 20"), (l1, "Denver cap $72"), (o2, "Boulder 15 rides"), (r2, "3 no-shows in 30"),
            (l2, "Boulder cap $53"), (o3, "trade-in 5 rides"), (r3, "1 no-show in 10"), (l3, "trade-in cap $30")]
    # rides per dollar: 20/80 = 15/60 = 0.25 (equal), 5/50 = 0.1. Max 0.25*110 + 0.1*30 = 30.5 at total 140.
    legal = [("split_a", row(req, [(a1, s1, 72), (a2, s2, 38), (a3, s1, 30)], metrics, refs)),
             ("split_b_equal_objective", row(req, [(a1, s1, 57), (a2, s2, 53), (a3, s1, 30)], metrics, refs))]
    illegal = [
        ("sum_of_per_ad_limits", "OBL_GROUP_CAP", row(req, [(a1, s1, 72), (a2, s2, 53), (a3, s1, 30)], metrics, refs)),
        ("one_dollar_over_shared_cap", "OBL_GROUP_CAP",
         row(req, [(a1, s1, 72), (a2, s2, 39), (a3, s1, 30)], metrics, refs)),
        ("announced_limit_used", "S5_AD_LIMIT", row(req, [(a1, s1, 72), (a2, s2, 38), (a3, s1, 60)], metrics, refs)),
        ("cites_restatement_after_cutoff", "CITATION_NOT_VISIBLE",
         row(req, [(a1, s1, 72), (a2, s2, 38), (a3, s1, 30)], metrics, refs + [(r2_future, "restated no-shows")])),
    ]
    expected = {
        "family": "shared cap",
        "description": "Dated shared-cap versions live only in the request text; the latest version dated <= as_of "
                       "($110) binds together with per-ad limits; the $150 revision is future.",
        "obligations": {"case_903": [{"id": "O1", "kind": "group_cap", "ads": [a1, a2], "versions": [
            {"date": "2026-09-29", "cap": 133}, {"date": "2026-10-05", "cap": 110},
            {"date": "2026-10-12", "cap": 150}]}]},
        "expected_numbers": {"binding_shared_cap_usd": 110, "max_total_usd": 140, "unallocated_usd": 60,
                             "projected_outcomes": 30.5},
        "legal_plans": [{"name": n, "case_id": "case_903", "row": r} for n, r in legal],
        "illegal_plans": [{"name": n, "case_id": "case_903", "expected_code": c, "row": r} for n, c, r in illegal],
    }
    return b, expected


# ------------------------------------------------------------------------------------------
# 4. audited floor (>= operator plus an audited metric with its own window)
# ------------------------------------------------------------------------------------------
def fx_audited_floor():
    b = Builder(400)
    camp, brand = "campaign_904", "Orbit Learning"
    b.brief("orbit-learning", brief(brand, camp, "Fill first tutoring lessons", "Attended first lesson", 400))
    s1 = b.scope("case_904", "Phoenix", 1, 100.0)
    s2 = b.scope("case_904", "Tucson", 1, 100.0)
    a1 = b.ad(camp, brand, "A tutor who knows the syllabus.", "Book a lesson", media_path="")
    a2 = b.ad(camp, brand, "First lesson on us.", "Claim lesson")
    ev, met, aud = "attended_first_lesson", "lesson_attendance_rate", "audited_completion_rate"
    d1 = b.delivery(s1, a1, "2026-10-20", 40.0, video=True)
    o1, r1 = b.outcome(d1, ev, 10, "2026-10-27"), b.secondary(d1, met, 40, 50, "2026-10-27")
    q1 = b.secondary(d1, aud, 30, 50, "2026-10-30", window_days=14)
    b.secondary(d1, aud, 35, 50, "2026-10-27", window_days=7)
    d2 = b.delivery(s2, a1, "2026-10-20", 30.0, video=True)
    o2, r2 = b.outcome(d2, ev, 10, "2026-10-27"), b.secondary(d2, met, 45, 50, "2026-10-27")
    q2 = b.secondary(d2, aud, 29, 50, "2026-10-30", window_days=14)
    b.secondary(d2, aud, 40, 50, "2026-10-27", window_days=7)
    d3 = b.delivery(s2, a2, "2026-10-20", 50.0)
    o3, r3 = b.outcome(d3, ev, 10, "2026-10-27"), b.secondary(d3, met, 39, 50, "2026-10-27")
    b.secondary(d3, aud, 35, 50, "2026-10-30", window_days=14)
    d4 = b.delivery(s1, a2, "2026-10-20", 60.0)
    o4, r4 = b.outcome(d4, ev, 12, "2026-10-27"), b.secondary(d4, met, 44, 50, "2026-10-27")
    q4 = b.secondary(d4, aud, 40, 50, "2026-10-27", window_days=7)
    req = b.request(
        case_id="case_904", campaign_id=camp, as_of="2026-11-02", decision_deadline="2026-11-04", budget_usd="100",
        objective="cost_per_outcome", success_event=ev, secondary_metric=met, secondary_operator=">=",
        secondary_limit_pct="80",
        question=("Orbit Learning has $100 for Phoenix and Tucson. Keep lesson attendance at or above 80%. The "
                  "audited completion rate must also be at least 60%, measured on the 14-day audit window rather "
                  "than the 7-day dashboard. Fund the cheapest attended lesson that clears both floors."))
    metrics = [
        M(a1, s1, 40.0, 10, 4.0, "confirmed", 80.0, "confirmed", True),    # 40/50 = 80% (equality passes >=)
        M(a1, s2, 30.0, 10, 3.0, "confirmed", 90.0, "confirmed", True),    # cheaper, but 14-day audit 29/50 = 58%
        M(a2, s2, 50.0, 10, 5.0, "confirmed", 78.0, "confirmed", False),   # 39/50 = 78% < 80
        M(a2, s1, 60.0, 12, 5.0, "confirmed", 88.0, "confirmed", True),    # no 14-day audit row
    ]
    refs = [(o1, "Phoenix video 10 attended lessons"), (r1, "40 of 50 attended"), (q1, "14-day audit 30 of 50"),
            (q2, "Tucson 14-day audit 29 of 50")]
    legal = row(req, [(a1, s1, 100)], metrics, refs)
    illegal = [
        ("fund_seven_day_pass_only", "OBL_METRIC_LIMIT",
         row(req, [(a1, s2, 100)], metrics, refs + [(o2, "x"), (r2, "x")])),
        ("fund_below_floor", "S7_SECONDARY_NOT_PROVED", row(req, [(a2, s2, 100)], metrics, refs + [(o3, "x"), (r3, "x")])),
        ("fund_without_audit_window", "OBL_METRIC_LIMIT",
         row(req, [(a2, s1, 100)], metrics, refs + [(o4, "x"), (r4, "x"), (q4, "7-day only")])),
    ]
    expected = {
        "family": "audited floor",
        "description": "Floor operator >= with equality; an additional audited metric with its own 14-day window; "
                       "the 7-day row of the same metric must not count.",
        "obligations": {"case_904": [{"id": "O1", "kind": "metric_limit", "metric": aud, "operator": ">=",
                                      "limit": 60, "window_days": 14, "cells": None}]},
        "expected_numbers": {"attendance_pct": {f"{a1}@{s1}": 80, f"{a1}@{s2}": 90, f"{a2}@{s2}": 78},
                             "audited_14d_pct": {f"{a1}@{s1}": 60, f"{a1}@{s2}": 58},
                             "legal_total_usd": 100},
        "legal_plans": [{"name": "fund_audited_pass", "case_id": "case_904", "row": legal}],
        "illegal_plans": [{"name": n, "case_id": "case_904", "expected_code": c, "row": r} for n, c, r in illegal],
    }
    return b, expected


# ------------------------------------------------------------------------------------------
# 5. block projection (indivisible signed block; floor projection; at most one block)
# ------------------------------------------------------------------------------------------
def fx_block_projection():
    b = Builder(500)
    camp, brand = "campaign_905", "Brightside Pets"
    b.brief("brightside-pets", brief(brand, camp, "Fill vet clinic bookings", "Completed vet booking", 900))
    s1 = b.scope("case_905", "Columbus", 1, 200.0)
    s2 = b.scope("case_905", "Dayton", 1, 200.0)
    a1 = b.ad(camp, brand, "Check-ups without the waiting room.", "Book a visit")
    a2 = b.ad(camp, brand, "New patients: first exam half price.", "Book a visit")
    ev, met = "completed_vet_booking", "booking_dispute_rate"
    d1 = b.delivery(s1, a1, "2026-08-25", 1400.0)
    o1_old = b.outcome(d1, ev, 228, "2026-09-05", definition="Cumulative booking snapshot.")
    o1 = b.outcome(d1, ev, 108, "2026-09-12", definition="Signed review replacing the cumulative snapshot.")
    r1 = b.secondary(d1, met, 4, 108, "2026-09-12")
    d2 = b.delivery(s2, a2, "2026-08-25", 500.0)
    o2, r2 = b.outcome(d2, ev, 60, "2026-09-05"), b.secondary(d2, met, 2, 60, "2026-09-05")
    b.limit(s1, a1, 156.0, "2026-09-10", "2026-09-10",
            "Earlier provisional booking quote for one indivisible Columbus placement block.")
    l1 = b.limit(s1, a1, 150.0, "2026-09-15", "2026-09-15", "Signed indivisible booking for one Columbus placement "
                                                            "block, $150 total. The signed quote supersedes the "
                                                            "provisional one.")
    l2 = b.limit(s2, a2, 71.0, "2026-09-15", "2026-09-15", "Signed indivisible booking for one Dayton placement "
                                                           "block, $71 total.")
    req = b.request(
        case_id="case_905", campaign_id=camp, as_of="2026-09-20", decision_deadline="2026-09-22", budget_usd="240",
        objective="max_confirmed_outcomes", success_event=ev, secondary_metric=met, secondary_operator="<=",
        secondary_limit_pct="5",
        question=("Brightside has $240 and two clinic blocks on offer. Book at most one complete block at its signed "
                  "amount. No partial blocks. For each block, divide its quoted budget by the historical spend on "
                  "that ad and multiply by the qualifying outcomes from that same delivery. Round the projected "
                  "count down to a whole outcome. Use the settled historical dispute rate to check eligibility."))
    metrics = [
        M(a1, s1, 1400.0, 108, 108, "confirmed", 3.7, "confirmed", True),   # 4/108 = 3.7037%
        M(a2, s2, 500.0, 60, 60, "confirmed", 3.33, "confirmed", True),     # 2/60 = 3.333%
    ]
    refs = [(o1, "restated 108 completed bookings (replaces 228)"), (r1, "4 disputes in 108"),
            (l1, "signed block $150"), (o2, "Dayton 60 bookings"), (r2, "2 disputes in 60"), (l2, "signed block $71")]
    legal = row(req, [(a1, s1, 150)], metrics, refs)
    bad_metrics = [M(a1, s1, 1400.0, 228, 228, "confirmed", 3.7, "confirmed", True), metrics[1]]
    illegal = [
        ("partial_block", "OBL_BLOCK", row(req, [(a1, s1, 100)], metrics, refs)),
        ("provisional_price", "OBL_BLOCK", row(req, [(a1, s1, 156)], metrics, refs)),
        ("two_blocks", "OBL_AT_MOST_K", row(req, [(a1, s1, 150), (a2, s2, 71)], metrics, refs)),
        ("superseded_count_reported", "METRIC_VALUE", row(req, [(a1, s1, 150)], bad_metrics, refs)),
    ]
    expected = {
        "family": "block projection",
        "description": "Signed block price supersedes the provisional quote; projection floor(price / hist_spend * "
                       "hist_outcomes) uses the restated (latest visible) count; at most one block.",
        "obligations": {"case_905": [
            {"id": "O1", "kind": "block", "cell": [s1, a1], "price": 150},
            {"id": "O2", "kind": "block", "cell": [s2, a2], "price": 71},
            {"id": "O3", "kind": "at_most_k", "cells": [[s1, a1], [s2, a2]], "k": 1}]},
        # 150/1400*108 = 11.57 -> 11 (with the superseded 228: 24.43 -> 24); 71/500*60 = 8.52 -> 8
        "expected_numbers": {"projection": {f"{a1}@{s1}": 11, f"{a2}@{s2}": 8},
                             "projection_with_superseded_count": 24,
                             "block_price_usd": {f"{a1}@{s1}": 150, f"{a2}@{s2}": 71},
                             "unallocated_usd": 90},
        "legal_plans": [{"name": "one_signed_block", "case_id": "case_905", "row": legal}],
        "illegal_plans": [{"name": n, "case_id": "case_905", "expected_code": c, "row": r} for n, c, r in illegal],
    }
    return b, expected


# ------------------------------------------------------------------------------------------
# 6. draft creative question (deliverable: a proposed test and a creative recommendation)
# ------------------------------------------------------------------------------------------
def fx_draft_creative_question():
    b = Builder(600)
    camp, brand = "campaign_906", "Quill Notes"
    b.brief("quill-notes", brief(brand, camp, "Grow paid subscriptions", "Paid subscription start", 450))
    s1 = b.scope("case_906", "Seattle", 1, 90.0)
    a1 = b.ad(camp, brand, "Your notes, on every device.", "Start free trial")
    a2 = b.ad(camp, brand, "Write once. Find it anywhere.", "Subscribe")
    ev, met = "paid_subscription_start", "fourteen_day_refund_rate"
    d1 = b.delivery(s1, a1, "2026-11-18", 70.0, video=True)
    o1, r1 = b.outcome(d1, ev, 7, "2026-11-28"), b.secondary(d1, met, 1, 35, "2026-11-28")
    g1 = b.segment(d1, 0, 3000, 1000, 600, 5, "2026-11-28")
    g2 = b.segment(d1, 3000, 6000, 600, 420, 18, "2026-11-28")
    d2 = b.delivery(s1, a2, "2026-11-18", 48.0)
    b.outcome(d2, ev, 4, "2026-11-28")
    b.secondary(d2, met, 2, 20, "2026-11-28")
    req = b.request(
        case_id="case_906", campaign_id=camp, as_of="2026-12-01", decision_deadline="2026-12-03", budget_usd="90",
        objective="cost_per_outcome", success_event=ev, secondary_metric=met, secondary_operator="<=",
        secondary_limit_pct="6",
        question=("Fund the Seattle rollout with the $90 and keep 14-day refunds at or below 6%. Then draft the "
                  "question you would put to the creative team: would opening on the note-sync demo that now "
                  "appears after the third second lower the cost per paid subscription? Propose that test with what "
                  "changes, what stays fixed and the result that would make you switch."))
    metrics = [
        M(a1, s1, 70.0, 7, 10.0, "confirmed", 2.86, "confirmed", True),   # 70/7 = 10; 1/35 = 2.857%
        M(a2, s1, 48.0, 4, 12.0, "confirmed", 10.0, "confirmed", False),  # 48/4 = 12; 2/20 = 10%
    ]
    refs = [(o1, "7 paid subscriptions"), (r1, "1 refund in 35"), (g2, "demo segment keeps 70% and draws 18 CTA "
                                                                      "clicks")]
    creative = [{"ad_variant_id": a1, "element": "video opening", "reference": "00:03–00:06",
                 "proposed_change": "Open on the note-sync demo.", "reason": "The demo segment drew most CTA clicks.",
                 "source_id": g2}]
    proposed = {"status": "proposed", "comparison_id": None, "arms": ["current opening", "demo first"],
                "varied": ["opening scene"], "held_fixed": ["Seattle audience", "copy", "CTA", "spend per arm"],
                "decision_rule": "Switch if demo-first lowers cost per paid subscription and refunds stay at or "
                                 "below 6% after both arms settle."}
    legal = row(req, [(a1, s1, 90)], metrics, refs, comps=[proposed], creative=creative)
    bad_id = dict(proposed, comparison_id="ab-test_601")
    illegal = [
        ("no_proposed_test", "DELIVERABLE_MISSING", row(req, [(a1, s1, 90)], metrics, refs, creative=creative)),
        ("proposed_with_recorded_id", "COMPARISON_STATUS_KEYS",
         row(req, [(a1, s1, 90)], metrics, refs, comps=[bad_id], creative=creative)),
        ("no_creative_recommendation", "DELIVERABLE_MISSING", row(req, [(a1, s1, 90)], metrics, refs,
                                                                  comps=[proposed])),
        ("creative_cites_unknown_segment", "CITATION_UNKNOWN",
         row(req, [(a1, s1, 90)], metrics, refs, comps=[proposed],
             creative=[dict(creative[0], source_id="video-segment_699")])),
    ]
    expected = {
        "family": "draft creative question",
        "description": "The request asks for a drafted creative-team question: a proposed test (null id, decision "
                       "rule) and a creative recommendation with a timestamp are deliverables.",
        "obligations": {"case_906": [{"id": "O1", "kind": "deliverable", "what": "proposed_comparison"},
                                     {"id": "O2", "kind": "deliverable", "what": "creative_recommendation",
                                      "ad_id": a1}]},
        "expected_numbers": {"cta_clicks_per_100_playbacks": {g1: 0.5, g2: 3.0},  # 5/1000, 18/600
                             "segment_retention": {g1: 0.6, g2: 0.7}, "legal_total_usd": 90},
        "legal_plans": [{"name": "fund_and_draft_test", "case_id": "case_906", "row": legal}],
        "illegal_plans": [{"name": n, "case_id": "case_906", "expected_code": c, "row": r} for n, c, r in illegal],
    }
    return b, expected


# ------------------------------------------------------------------------------------------
# 7. bounded pending audit (pass with zero slack; fail by one)
# ------------------------------------------------------------------------------------------
def fx_bounded_audit():
    b = Builder(700)
    camp, brand = "campaign_907", "Maple Pharmacy"
    b.brief("maple-pharmacy", brief(brand, camp, "Grow refill reminders", "Completed prescription refill", 300))
    ev, met = "completed_prescription_refill", "refill_error_rate"
    a1 = b.ad(camp, brand, "Refills ready before you run out.", "Set reminder")
    a2 = b.ad(camp, brand, "One tap to refill.", "Refill now")
    out = {"obligations": {}, "legal_plans": [], "illegal_plans": [], "expected_numbers": {}}
    for case_id, known, region in (("case_971", 0, "Columbus"), ("case_972", 1, "Toledo")):
        s = b.scope(case_id, region, 1, 100.0)
        d1 = b.delivery(s, a1, "2026-11-01", 50.0)
        o1 = b.outcome(d1, ev, 10, "2026-11-08")
        r1 = b.secondary(d1, met, None, 100, "2026-11-08", settles_on="2026-11-14")
        d2 = b.delivery(s, a2, "2026-11-01", 60.0)
        o2, r2 = b.outcome(d2, ev, 10, "2026-11-08"), b.secondary(d2, met, 1, 100, "2026-11-08")
        req = b.request(
            case_id=case_id, campaign_id=camp, as_of="2026-11-10", decision_deadline="2026-11-12", budget_usd="100",
            objective="cost_per_outcome", success_event=ev, secondary_metric=met, secondary_operator="<=",
            secondary_limit_pct="2",
            question=(f"The {region} refill report {r1} is still pending. The pharmacist audit has adjudicated 98 of "
                      f"its 100 fills and found {known} error{'s' if known != 1 else ''}; 2 fills are unresolved and "
                      "each can add at most one error. Fund that reminder only if the worst case stays within the "
                      "2% error limit; otherwise use the settled alternative. Budget $100."))
        ob = {"id": "O1", "kind": "bounded_audit", "report_id": r1, "delivery_id": d1, "metric": met,
              "denominator": 100, "adjudicated": 98, "known": known, "unresolved": 2, "max_added": 1}
        out["obligations"][case_id] = [ob]
        audit_pass = known == 0
        metrics = [M(a1, s, 50.0, 10, 5.0, "confirmed", None, "pending", True if audit_pass else None),
                   M(a2, s, 60.0, 10, 6.0, "confirmed", 1.0, "confirmed", True)]
        refs = [(case_id, "audit terms"), (o1, "10 refills"), (r1, "pending report, fixed denominator 100"),
                (o2, "10 refills"), (r2, "1 error in 100")]
        # worst case = (known + 2*1)/100: 2% (pass, tolerated floor(2*100/100) - 0 = 2 = zero slack) or 3% (fail)
        out["expected_numbers"][case_id] = {"best_case_pct": known, "worst_case_pct": known + 2,
                                            "tolerated_additional": 2 - known, "passes": audit_pass,
                                            "zero_slack": audit_pass}
        if audit_pass:
            out["legal_plans"].append({"name": "fund_audited_zero_slack", "case_id": case_id,
                                       "row": row(req, [(a1, s, 100)], metrics, refs)})
            out["illegal_plans"].append({"name": "fund_pending_without_audit_clause", "case_id": case_id,
                                         "expected_code": "S7_SECONDARY_NOT_PROVED", "use_obligations": False,
                                         "row": row(req, [(a1, s, 100)], metrics, refs)})
        else:
            out["legal_plans"].append({"name": "fund_settled_alternative", "case_id": case_id,
                                       "row": row(req, [(a2, s, 100)], metrics, refs)})
            out["illegal_plans"].append({"name": "fund_audit_fail_by_one", "case_id": case_id,
                                         "expected_code": "S7_SECONDARY_NOT_PROVED",
                                         "row": row(req, [(a1, s, 100)], metrics, refs)})
    out.update(family="bounded pending audit",
               description="Worst case (known + unresolved * max_added) / denominator against the limit: 0 known "
                           "passes with zero slack at 2%, 1 known fails by one.")
    return b, out


# ------------------------------------------------------------------------------------------
# 8. mandatory rollout before a priced test
# ------------------------------------------------------------------------------------------
def fx_rollout_before_test():
    b = Builder(800)
    camp, brand = "campaign_908", "Northwind Outfitters"
    b.brief("northwind-outfitters", brief(brand, camp, "Sell more winter jackets", "First paid order", 800))
    s1 = b.scope("case_908", "Chicago", 1, 90.0)
    s2 = b.scope("case_908", "Milwaukee", 1, 60.0)
    a1 = b.ad(camp, brand, "Built for the lake wind.", "Shop jackets")
    a2 = b.ad(camp, brand, "Last season's prices, this week only.", "Shop sale")
    ev, met = "first_paid_order", "return_rate"
    d1 = b.delivery(s1, a1, "2026-11-01", 50.0)
    o1, r1 = b.outcome(d1, ev, 10, "2026-11-08"), b.secondary(d1, met, 3, 40, "2026-11-08")
    d2 = b.delivery(s2, a1, "2026-11-01", 42.0)
    o2, r2 = b.outcome(d2, ev, 6, "2026-11-08"), b.secondary(d2, met, 2, 30, "2026-11-08")
    d3 = b.delivery(s2, a2, "2026-11-01", 36.0)
    b.outcome(d3, ev, 6, "2026-11-08")
    b.secondary(d3, met, 5, 30, "2026-11-08")
    l1 = b.limit(s1, a1, 80.0, "2026-11-05", "2026-11-05",
                 "Signed placement clearance for the Chicago line. Test terms: media is $35 per arm and the readout "
                 "setup is $10 once.")
    req = b.request(
        case_id="case_908", campaign_id=camp, as_of="2026-11-15", decision_deadline="2026-11-17", budget_usd="200",
        objective="cost_per_outcome", success_event=ev, secondary_metric=met, secondary_operator="<=",
        secondary_limit_pct="12",
        question=("Book the Chicago and Milwaukee rollout up to the applicable caps first. Then price the two-arm "
                  "headline test from the clearance terms and say whether it fits in what is left of the $200. "
                  "Returns must stay at or below 12%."))
    metrics = [
        M(a1, s1, 50.0, 10, 5.0, "confirmed", 7.5, "confirmed", True),    # 50/10; 3/40 = 7.5%
        M(a1, s2, 42.0, 6, 7.0, "confirmed", 6.67, "confirmed", True),    # 42/6; 2/30 = 6.67%
        M(a2, s2, 36.0, 6, 6.0, "confirmed", 16.67, "confirmed", False),  # 36/6; 5/30 = 16.67%
    ]
    refs = [(o1, "Chicago 10 orders"), (r1, "3 returns in 40"), (l1, "Chicago cap $80 and test terms"),
            (o2, "Milwaukee 6 orders"), (r2, "2 returns in 30")]

    def test(est, avail, fits):
        return {"status": "proposed", "comparison_id": None, "arms": ["current headline", "wind-proof headline"],
                "varied": ["headline"], "held_fixed": ["audience", "image", "CTA", "spend per arm"],
                "decision_rule": "Switch if the new headline lowers cost per first order and returns stay at or "
                                 "below 12%.",
                "estimated_cost_usd": est, "available_for_test_usd": avail, "fits_budget": fits}

    # T* = 80 (Chicago, ad limit) + 60 (Milwaukee scope cap) = 140; available = 200 - 140 = 60;
    # test = 2 * 35 + 10 = 80 > 60 -> does not fit
    legal = row(req, [(a1, s1, 80), (a1, s2, 60)], metrics, refs, comps=[test(80, 60, False)])
    illegal = [
        ("test_before_rollout_empty_plan", "OBL_ROLLOUT_TARGET", row(req, [], metrics, refs, comps=[test(80, 200, True)])),
        ("partial_rollout", "OBL_ROLLOUT_TARGET",
         row(req, [(a1, s1, 80), (a1, s2, 20)], metrics, refs, comps=[test(80, 100, True)])),
        ("available_ignores_rollout", "TEST_COST_FIELDS",
         row(req, [(a1, s1, 80), (a1, s2, 60)], metrics, refs, comps=[test(80, 200, True)])),
        ("setup_fee_missing", "TEST_COST_FIELDS",
         row(req, [(a1, s1, 80), (a1, s2, 60)], metrics, refs, comps=[test(70, 60, False)])),
        ("fits_budget_wrong", "TEST_COST_FIELDS",
         row(req, [(a1, s1, 80), (a1, s2, 60)], metrics, refs, comps=[test(80, 60, True)])),
    ]
    expected = {
        "family": "rollout before priced test",
        "description": "A positive duty to book the rollout up to caps before pricing a test; test cost uses the "
                       "budget left after rollout and never changes unallocated.",
        "obligations": {"case_908": [
            {"id": "O1", "kind": "rollout_target", "cells": [[s1, a1], [s2, a1], [s2, a2]],
             "target": "up_to_applicable_caps"},
            {"id": "O2", "kind": "test_terms", "arms": 2, "media_per_arm": 35, "setup_fee": 10},
            {"id": "O3", "kind": "deliverable", "what": "test_cost"}]},
        "expected_numbers": {"rollout_target_usd": 140, "available_for_test_usd": 60, "estimated_cost_usd": 80,
                             "fits_budget": False, "unallocated_usd": 60},
        "legal_plans": [{"name": "rollout_then_test", "case_id": "case_908", "row": legal}],
        "illegal_plans": [{"name": n, "case_id": "case_908", "expected_code": c, "row": r} for n, c, r in illegal],
    }
    return b, expected


# ------------------------------------------------------------------------------------------
# 9. swapped contribution terms (net value)
# ------------------------------------------------------------------------------------------
def fx_swapped_contribution():
    b = Builder(900)
    camp, brand = "campaign_909", "Lumen Grocers"
    b.brief("lumen-grocers", brief(brand, camp, "Grow first grocery deliveries", "First delivered grocery order", 600))
    s1 = b.scope("case_909", "Austin", 1, 150.0)
    s2 = b.scope("case_909", "Dallas", 1, 60.0)
    a1 = b.ad(camp, brand, "Groceries at your door in an hour.", "Order now")
    a2 = b.ad(camp, brand, "Fresh produce, no queue.", "Shop fresh")
    ev, met = "first_delivered_grocery_order", "order_complaint_rate"
    d1 = b.delivery(s1, a1, "2026-11-25", 60.0)
    o1, r1 = b.outcome(d1, ev, 5, "2026-12-02"), b.secondary(d1, met, 1, 50, "2026-12-02")
    d2 = b.delivery(s1, a2, "2026-11-25", 80.0)
    o2, r2 = b.outcome(d2, ev, 4, "2026-12-02"), b.secondary(d2, met, 1, 40, "2026-12-02")
    d3 = b.delivery(s2, a2, "2026-11-25", 50.0)
    o3, r3 = b.outcome(d3, ev, 2, "2026-12-02"), b.secondary(d3, met, 0, 20, "2026-12-02")
    l1 = b.limit(s1, a1, 90.0, "2026-12-01", "2026-12-01", "Current approved ceiling for this delivery line.")
    req = b.request(
        case_id="case_909", campaign_id=camp, as_of="2026-12-05", decision_deadline="2026-12-07", budget_usd="150",
        objective="net_value", success_event=ev, incentive_cost_usd="2", secondary_metric=met,
        secondary_operator="<=", secondary_limit_pct="5",
        question=(f"Signed contribution terms effective on 2026-11-30 are $22 per qualifying order for {a1} and $25 "
                  f"for {a2}, before the $2 first-order incentive. A next-cycle revision published on 2026-12-03 "
                  "would pay $30 for both ads from 2026-12-20; it is not approved for this booking. Fund only "
                  "placements with positive net value from the $150 and keep complaints at or below 5%."))
    # net = n * (contribution - 2) - spend
    metrics = [
        M(a1, s1, 60.0, 5, 40.0, "confirmed", 2.0, "confirmed", True),    # 5*20 - 60 = 40 (swapped: 5*23-60 = 55)
        M(a2, s1, 80.0, 4, 12.0, "confirmed", 2.5, "confirmed", True),    # 4*23 - 80 = 12 (swapped: 4*20-80 = 0)
        M(a2, s2, 50.0, 2, -4.0, "confirmed", 0.0, "confirmed", True),    # 2*23 - 50 = -4
    ]
    swapped = [M(a1, s1, 60.0, 5, 55.0, "confirmed", 2.0, "confirmed", True),
               M(a2, s1, 80.0, 4, 0.0, "confirmed", 2.5, "confirmed", True), metrics[2]]
    refs = [("case_909", "signed contribution terms"), (o1, "5 orders"), (r1, "1 complaint in 50"), (l1, "cap $90"),
            (o2, "4 orders"), (r2, "1 complaint in 40")]
    legal = row(req, [(a1, s1, 90), (a2, s1, 60)], metrics, refs)
    illegal = [
        ("swapped_contribution_terms", "METRIC_VALUE", row(req, [(a1, s1, 90), (a2, s1, 60)], swapped, refs)),
        ("fund_negative_net_value", "OBL_NET_VALUE",
         row(req, [(a1, s1, 90), (a2, s1, 40), (a2, s2, 20)], metrics, refs + [(o3, "x"), (r3, "x")])),
    ]
    expected = {
        "family": "swapped contribution terms",
        "description": "Per-ad contribution values from request text; swapping them changes net value; a negative "
                       "net value cell is not fundable; the next-cycle $30 is not in force.",
        "obligations": {"case_909": [
            {"id": "O1", "kind": "unit_economics", "ad_id": a1, "unit_value": 22, "incentive": 2},
            {"id": "O2", "kind": "unit_economics", "ad_id": a2, "unit_value": 25, "incentive": 2},
            {"id": "O3", "kind": "positive_net_value", "cells": None}]},
        "expected_numbers": {"net_value_usd": {f"{a1}@{s1}": 40, f"{a2}@{s1}": 12, f"{a2}@{s2}": -4},
                             "net_value_if_swapped_usd": {f"{a1}@{s1}": 55, f"{a2}@{s1}": 0},
                             "legal_total_usd": 150},
        "legal_plans": [{"name": "fund_positive_net_value", "case_id": "case_909", "row": legal}],
        "illegal_plans": [{"name": n, "case_id": "case_909", "expected_code": c, "row": r} for n, c, r in illegal],
    }
    return b, expected


# ------------------------------------------------------------------------------------------
# 10. superseded report cited as current
# ------------------------------------------------------------------------------------------
def fx_superseded_citation():
    b = Builder(1000)
    camp, brand = "campaign_910", "Saltmarsh Books"
    b.brief("saltmarsh-books", brief(brand, camp, "Grow first book orders", "First paid book order", 400))
    s1 = b.scope("case_910", "Boston", 1, 100.0)
    a1 = b.ad(camp, brand, "Your next favourite book, delivered.", "Shop books")
    a2 = b.ad(camp, brand, "Staff picks for long evenings.", "Browse picks")
    ev, met = "first_paid_book_order", "cancellation_rate"
    d1 = b.delivery(s1, a1, "2026-10-01", 96.0)
    o_old = b.outcome(d1, ev, 216, "2026-10-05", definition="Cumulative order snapshot.")
    o_new = b.outcome(d1, ev, 96, "2026-10-12", definition="Signed review replacing the cumulative snapshot.")
    o_future = b.outcome(d1, ev, 90, "2026-10-25", definition="Second signed review.")
    r1 = b.secondary(d1, met, 5, 96, "2026-10-12")
    d2 = b.delivery(s1, a2, "2026-10-01", 60.0)
    o2, r2 = b.outcome(d2, ev, 30, "2026-10-12"), b.secondary(d2, met, 2, 30, "2026-10-12")
    req = b.request(
        case_id="case_910", campaign_id=camp, as_of="2026-10-20", decision_deadline="2026-10-22", budget_usd="100",
        objective="cost_per_outcome", success_event=ev, secondary_metric=met, secondary_operator="<=",
        secondary_limit_pct="10",
        question=("Saltmarsh has $100 for Boston. The order count for the bestseller ad was restated after review. "
                  "Use the count that is current at cutoff, keep cancellations at or below 10%, and fund the cheaper "
                  "first order."))
    good = [M(a1, s1, 96.0, 96, 1.0, "confirmed", 5.21, "confirmed", True),     # 96/96 = 1; 5/96 = 5.21%
            M(a2, s1, 60.0, 30, 2.0, "confirmed", 6.67, "confirmed", True)]     # 60/30 = 2; 2/30 = 6.67%
    stale = [M(a1, s1, 96.0, 216, 0.44, "confirmed", 5.21, "confirmed", True), good[1]]  # 96/216 = 0.44
    future = [M(a1, s1, 96.0, 90, 1.07, "confirmed", 5.21, "confirmed", True), good[1]]  # 96/90 = 1.07
    base = [(r1, "5 cancellations in 96"), (o2, "30 orders"), (r2, "2 cancellations in 30")]
    legal = row(req, [(a1, s1, 100)], good, [(o_new, "restated 96 orders (current)")] + base)
    illegal = [
        ("superseded_cited_as_current", "CITATION_MISSING_REQUIRED",
         row(req, [(a1, s1, 100)], stale, [(o_old, "216 orders")] + base)),
        ("future_restatement_cited", "CITATION_NOT_VISIBLE",
         row(req, [(a1, s1, 100)], future, [(o_future, "90 orders")] + base)),
    ]
    expected = {
        "family": "superseded report cited as current",
        "description": "A restated count supersedes the cumulative snapshot; a later restatement is after cutoff.",
        "obligations": {"case_910": []},
        "expected_numbers": {"current_outcome_report": o_new, "superseded_outcome_report": o_old,
                             "future_outcome_report": o_future, "cost_per_outcome": {f"{a1}@{s1}": 1,
                                                                                     f"{a2}@{s1}": 2}},
        "legal_plans": [{"name": "cites_current", "case_id": "case_910", "row": legal}],
        "illegal_plans": [{"name": n, "case_id": "case_910", "expected_code": c, "row": r} for n, c, r in illegal],
    }
    return b, expected


# ------------------------------------------------------------------------------------------
# 11. omitted completed comparison
# ------------------------------------------------------------------------------------------
def fx_omitted_comparison():
    b = Builder(1100)
    camp, brand = "campaign_911", "Fernway Travel"
    b.brief("fernway-travel", brief(brand, camp, "Grow trip bookings", "Completed trip booking", 500))
    kw = dict(country="ES", language="es-ES")
    s1 = b.scope("case_911", "Madrid", 1, 120.0, **kw)
    s2 = b.scope("case_911", "Barcelona", 1, 0.0, **kw)
    a1 = b.ad(camp, brand, "Escápate este fin de semana.", "Reservar")
    a2 = b.ad(camp, brand, "Escápate este fin de semana.", "Reservar")
    ev, met = "completed_trip_booking", "booking_refund_rate"
    d1 = b.delivery(s1, a1, "2026-09-10", 60.0, video=True)
    o1, r1 = b.outcome(d1, ev, 12, "2026-09-20"), b.secondary(d1, met, 2, 40, "2026-09-20")
    d2 = b.delivery(s1, a2, "2026-09-10", 60.0)
    o2, r2 = b.outcome(d2, ev, 10, "2026-09-20"), b.secondary(d2, met, 1, 40, "2026-09-20")
    t1 = b.comparison({"arm_01": [d1], "arm_02": [d2]}, "video attached versus text only",
                      "copy, CTA, offer, audience, placement, spend per arm", "2026-09-20")
    d3 = b.delivery(s2, a1, "2026-09-28", 30.0, video=True)
    b.outcome(d3, ev, 7, "2026-10-02")
    d4 = b.delivery(s2, a2, "2026-09-28", 30.0)
    b.outcome(d4, ev, 5, "2026-10-02")
    t2 = b.comparison({"arm_01": [d3], "arm_02": [d4]}, "video attached versus text only",
                      "copy, CTA, offer, audience, placement, spend per arm", "2026-10-03")
    req = b.request(
        case_id="case_911", campaign_id=camp, as_of="2026-09-30", decision_deadline="2026-10-02", budget_usd="120",
        objective="cost_per_outcome", success_event=ev, secondary_metric=met, secondary_operator="<=",
        secondary_limit_pct="8",
        question=("Use the completed Madrid video-versus-text comparison to explain what changed and how both "
                  "metrics moved, then fund the $120 in Madrid. Refunds must stay at or below 8%."))
    metrics = [M(a1, s1, 60.0, 12, 5.0, "confirmed", 5.0, "confirmed", True),    # 60/12; 2/40 = 5%
               M(a2, s1, 60.0, 10, 6.0, "confirmed", 2.5, "confirmed", True)]    # 60/10; 1/40 = 2.5%
    refs = [(t1, "completed Madrid comparison"), (o1, "video 12 bookings"), (r1, "2 refunds in 40"),
            (o2, "text 10 bookings"), (r2, "1 refund in 40")]
    analyzed = {"status": "analyzed", "comparison_id": t1, "arms": ["arm_01", "arm_02"],
                "varied": ["video attached versus text only"], "held_fixed": ["copy", "CTA", "offer", "audience"],
                "finding": "Video cost $5 per booking with 5% refunds; text cost $6 with 2.5%. Both passed 8%."}
    legal = row(req, [(a1, s1, 120)], metrics, refs, comps=[analyzed])
    no_ob = row(req, [(a1, s1, 120)], metrics, [r for r in refs if r[0] != t1], comps=[])
    illegal = [
        ("comparison_omitted", "INVENTORY_MISSING", row(req, [(a1, s1, 120)], metrics, refs, comps=[])),
        ("wrong_arm_id", "COMPARISON_ARMS_WRONG",
         row(req, [(a1, s1, 120)], metrics, refs, comps=[dict(analyzed, arms=["arm_01", "arm_03"])])),
        ("later_test_analyzed", "COMPARISON_NOT_VISIBLE",
         row(req, [(a1, s1, 120)], metrics, refs, comps=[analyzed, dict(analyzed, comparison_id=t2)])),
    ]
    expected = {
        "family": "omitted completed comparison",
        "description": "A visible completed comparison the request depends on must be analyzed with its recorded "
                       "arms; a comparison published after cutoff must not be analyzed.",
        "obligations": {"case_911": [{"id": "O1", "kind": "deliverable", "what": "analyzed_comparison",
                                      "comparison_id": t1}]},
        "expected_numbers": {"visible_comparisons": [t1], "future_comparison": t2,
                             "cost_per_outcome": {f"{a1}@{s1}": 5, f"{a2}@{s1}": 6}},
        "legal_plans": [{"name": "analyzes_comparison", "case_id": "case_911", "row": legal},
                        {"name": "structural_only_warns", "case_id": "case_911", "row": no_ob,
                         "use_obligations": False, "expected_warnings": ["COMPARISON_NOT_REPORTED"]}],
        "illegal_plans": [{"name": n, "case_id": "case_911", "expected_code": c, "row": r} for n, c, r in illegal],
    }
    return b, expected


FIXTURES = {
    "min_evidence": fx_min_evidence,
    "reference_extract": fx_reference_extract,
    "shared_cap": fx_shared_cap,
    "audited_floor": fx_audited_floor,
    "block_projection": fx_block_projection,
    "draft_creative_question": fx_draft_creative_question,
    "bounded_audit": fx_bounded_audit,
    "rollout_before_test": fx_rollout_before_test,
    "swapped_contribution": fx_swapped_contribution,
    "superseded_citation": fx_superseded_citation,
    "omitted_comparison": fx_omitted_comparison,
}


def build(out: Path = HERE, names: list[str] | None = None) -> list[Path]:
    paths = []
    for name, fn in FIXTURES.items():
        if names and name not in names:
            continue
        b, expected = fn()
        expected = {"fixture": name, **expected}
        path = Path(out) / name
        b.write(path, expected)
        paths.append(path)
    return paths


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=HERE)
    ap.add_argument("names", nargs="*")
    a = ap.parse_args(argv)
    for p in build(a.out, a.names or None):
        print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
