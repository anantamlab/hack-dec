"""Phase 4 Track B (output correctness): internal ids in client text, calc values in the prose bound set,
forecast status of calc values, and quoted test totals."""
from __future__ import annotations

import asyncio
from datetime import date
from decimal import Decimal
from fractions import Fraction
from types import SimpleNamespace

from orchestrate.calc.testplan import plan_test
from orchestrate.contracts.metrics import DerivedValue
from orchestrate.contracts.obligations import Span
from orchestrate.contracts.obligations import TestTerms as Terms
from orchestrate.ledger import Ledger
from orchestrate.tools import CaseState, CaseTools
from orchestrate.verify.prose import internal_ids
from tests.test_d_verify import Case, codes


def _calc_value(vid_name: str, value: Fraction, unit: str = "USD", status: str = "confirmed") -> DerivedValue:
    from orchestrate.calc.metrics import display
    return DerivedValue(formula="net_value", name=vid_name, unit=unit, exact=(value.numerator, value.denominator),
                        display=display(value, unit), status=status,
                        operands={"outcomes": 26, "unit_value": 22, "incentive": 0, "spend": 12345}, source_ids=[])


def _real_ledger(c: Case, extra: list[DerivedValue]) -> Ledger:
    """A real Ledger (values() returns a list) holding the test D values plus calc values; whole dossier surfaced."""
    from tests._d_fixtures import all_source_ids, derived_values
    led = Ledger(c.sb.request.case_id)
    for dv in derived_values(c.sb, c.m).values():
        led.add_value(dv.model_copy(update={"value_id": ""}))
    ids = [led.add_value(dv) for dv in extra]
    led.surface(all_source_ids(c.sb), by="dossier")
    return led, ids


# ------------------------------------------------------------------ internal ids in client text

def test_internal_ids_scanner():
    assert internal_ids("net value D13 (D14), M1 shows it, per O2 and Q3; M? unknown", set()) == \
        ["D13", "D14", "M1", "O2", "Q3", "M?"]
    # words, not ids: a quarter with a year, tokens the request uses, ids glued to other words, decimals
    assert internal_ids("in Q3 2026, the D2C store, ad_D1, $D5, D1.5, scope_M1", set()) == []
    assert internal_ids("the Q4 promo", {"Q4"}) == []


def test_label_in_rationale_is_rejected_with_the_value():
    c = Case("case_01")
    led, [vid] = _real_ledger(c, [_calc_value("projected net value", Fraction(447))])
    plan = c.plan.model_copy(update={"rationale": c.plan.rationale + f" The projected net value is {vid}."})
    v = c.run(plan, ledger=led)
    assert codes(v) == {"PROSE_INTERNAL_LABEL"}
    x = v.violations[0]
    assert x.path == "rationale" and x.observed == vid and f"{vid} = $447" in x.message


def test_label_in_comparison_and_creative_fields():
    c = Case("case_01")
    led, _ = _real_ledger(c, [])
    recs = [r.model_copy(update={"reason": r.reason + " (M1)"}) for r in c.plan.creative_recommendations]
    plan = c.plan.model_copy(update={"creative_recommendations": recs})
    v = c.run(plan, ledger=led)
    if recs:
        assert codes(v) == {"PROSE_INTERNAL_LABEL"}
        assert v.violations[0].path == "creative_recommendations[0].reason"


def test_label_severity_switch():
    c = Case("case_01")
    led, [vid] = _real_ledger(c, [_calc_value("projected net value", Fraction(447))])
    plan = c.plan.model_copy(update={"rationale": c.plan.rationale + f" See {vid}."})
    from orchestrate.verify import verify
    adv = verify(c.sb, plan, c.reg, led, c.m, labels="advisory")
    assert adv.accepted and [a.code for a in adv.advisories if a.code == "PROSE_INTERNAL_LABEL"]
    off = verify(c.sb, plan, c.reg, led, c.m, labels="off")
    assert off.accepted and not [a for a in off.advisories if a.code == "PROSE_INTERNAL_LABEL"]


def test_label_strikes_turn_advisory():
    def st_with(n, mode="reject"):
        st = CaseState(sb=None, metrics={}, ledger=None, register=None, media=None,
                       settings=SimpleNamespace(agent=SimpleNamespace(internal_labels=mode, max_label_rejections=2)))
        st.verdicts = [{"verdict": {"violations": [{"code": "PROSE_INTERNAL_LABEL"}]}} for _ in range(n)]
        return CaseTools(st)
    assert st_with(0)._label_severity() == "hard"
    assert st_with(1)._label_severity() == "hard"
    assert st_with(2)._label_severity() == "advisory"
    assert st_with(0, "off")._label_severity() == "off"
    assert st_with(0, "advisory")._label_severity() == "advisory"


# ------------------------------------------------------------------ calc values bind prose numbers

def test_calc_value_binds_with_real_ledger():
    c = Case("case_01")
    led, _ = _real_ledger(c, [_calc_value("projected net value", Fraction(447))])
    plan = c.plan.model_copy(update={"rationale": c.plan.rationale + " The projected net value is $447.00."})
    assert c.run(plan, ledger=led).accepted
    # a model-supplied calc operand is not evidence: it does not bind
    plan = c.plan.model_copy(update={"rationale": c.plan.rationale + " Spend 12,345 dollars."})
    v = c.run(plan, ledger=led)
    assert codes(v) == {"PROSE_NUMBER_UNBOUND"} and v.violations[0].observed == "12,345"


# ------------------------------------------------------------------ forecast status of calc values

def _calc_tools():
    req = SimpleNamespace(secondary_operator="<=", secondary_limit_pct=Decimal("10"))
    st = CaseState(sb=SimpleNamespace(request=req), metrics={}, ledger=Ledger("case_x"), register=None, media=None,
                   settings=None)
    return CaseTools(st)


def _calc(t, args):
    res, _ = asyncio.run(t.call("calc", args, "c"))
    assert res["ok"], res
    return res["value"]


def test_calc_projected_flag_and_propagation():
    t = _calc_tools()
    hist = _calc(t, {"operation": "net_value", "operands": {"outcomes": 280, "unit_value": 22, "spend": 1340.64}})
    assert hist["status"] == "confirmed"
    flag = _calc(t, {"operation": "net_value", "operands": {"outcomes": 26, "unit_value": 22, "spend": 125},
                     "projected": True})
    assert flag["status"] == "projected" and flag["value"] == 447
    proj = _calc(t, {"operation": "projection_floor", "operands": {"price": 125, "hist_spend": 1340.64,
                                                                   "hist_outcomes": 280}})
    assert proj["status"] == "projected"
    net = _calc(t, {"operation": "net_value",
                    "operands": {"outcomes": proj["value_id"], "unit_value": 22, "spend": 125}})
    assert net["status"] == "projected"
    s = _calc(t, {"operation": "sum", "operands": {"values": f"{hist['value_id']}, {net['value_id']}"}})
    assert s["status"] == "projected"


# ------------------------------------------------------------------ quoted test totals

def _terms(**kw) -> Terms:
    return Terms(spans=[Span(source="request.question", text="x")], **kw)


def test_quoted_total_is_not_doubled():
    tot = plan_test(_terms(total_media_usd=Decimal(60)), Decimal(200), Decimal(150))
    assert tot["estimated_cost_usd"] == 60 and tot["fits_budget"] is False  # 60 > 50 left
    tot = plan_test(_terms(total_media_usd=Decimal(50), setup_fee_usd=Decimal(0)), Decimal(200), Decimal(150))
    assert tot["estimated_cost_usd"] == 50 and tot["fits_budget"] is True
    per = plan_test(_terms(media_per_arm_usd=Decimal(22), setup_fee_usd=Decimal(6)), Decimal(200), Decimal(150))
    assert per["estimated_cost_usd"] == 50 and per["fits_budget"] is True


def test_test_terms_need_exactly_one_media_price():
    from orchestrate.obligations import _sanity
    assert "exactly one" in _sanity(_terms())
    assert "exactly one" in _sanity(_terms(media_per_arm_usd=Decimal(1), total_media_usd=Decimal(2)))
    assert _sanity(_terms(total_media_usd=Decimal(2))) == ""
    assert _sanity(_terms(media_per_arm_usd=Decimal(2))) == ""


def test_quoted_total_grounds_in_its_span():
    c = Case("case_01")
    q = c.sb.request.question
    from tests.test_d_verify import with_question
    sb = with_question(c.sb, "The two-arm test costs $40 total and starts January 5.")
    from orchestrate.obligations import Register
    reg = Register(sb)
    [ok] = reg.add([Terms(spans=[Span(source="request.question", text="The two-arm test costs $40 total")],
                              total_media_usd=Decimal(40))])
    assert ok.status == "binding", ok.reason
    [bad] = reg.add([Terms(spans=[Span(source="request.question", text="The two-arm test costs $40 total")],
                               total_media_usd=Decimal(20))])
    assert bad.status == "rejected" and "total_media_usd" in bad.reason
    assert q in sb.request.question and isinstance(date.today(), date)
