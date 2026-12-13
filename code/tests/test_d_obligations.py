"""Track D: obligation grounding, dates, limit classes, pairing, register history."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from orchestrate.contracts.obligations import (
    AtMostK, BoundedAudit, CellRef, GroupCap, IndivisibleBlock, LinearAllocationConstraint, LinearTerm,
    MinConfirmedOutcomes, Span, UnitEconomics,
)
from orchestrate.contracts.obligations import TestTerms as Terms  # alias: pytest would collect Test*
from orchestrate.contracts.sandbox import LimitRow
from orchestrate.obligations import Register, ground
from orchestrate.obligations.text import anchor_year, dates_in, normalize, prose_numbers
from tests._d_fixtures import build_sandbox, load_requests, split_sentences

REQ = {r.case_id: r for r in load_requests()}
B = CellRef(scope_id="scope_110", ad_id="ad_12")
S = CellRef(scope_id="scope_29", ad_id="ad_13")


def sb_with(extra: str = "", limits=(), as_of: date | None = None):
    sb = build_sandbox(REQ["case_01"])
    q = sb.request.question + (" " + extra if extra else "")
    upd = {"question": q, "sentences": split_sentences(q)}
    if as_of:
        upd["as_of"] = as_of
    sb = sb.model_copy(update={"request": sb.request.model_copy(update=upd)})
    if limits:
        sb = sb.model_copy(update={"limits": sb.limits + list(limits)})
    return sb


def q(t):
    return [Span(source="request.question", text=t)]


def test_verbatim_span_required():
    sb = sb_with()
    ok, why = ground(sb, GroupCap(members=[B, S], cap_usd=Decimal(180), spans=q("Split the $180")))
    assert not ok and "not a verbatim quote" in why
    ok, why = ground(sb, GroupCap(members=[B, S], cap_usd=Decimal(180), spans=q("Divide the $180")))
    assert ok, why


def test_normalisation_of_quotes_dashes_whitespace():
    sb = sb_with("Keep the “Boston” cap — $90   in total.")
    ok, why = ground(sb, GroupCap(members=[B], cap_usd=Decimal(90), spans=q('Keep the "Boston" cap - $90 in total')))
    assert ok, why
    assert normalize("a  b–c") == "a b-c"


def test_parameter_outside_span_rejected():
    sb = sb_with()
    ok, why = ground(sb, GroupCap(members=[B, S], cap_usd=Decimal(170), spans=q("Divide the $180")))
    assert not ok and "cap_usd=170" in why
    # 180 matches "$180" and "180.00"
    sb2 = sb_with("The ceiling is 180.00 dollars.")
    assert ground(sb2, GroupCap(members=[B], cap_usd=Decimal("180"), spans=q("The ceiling is 180.00 dollars")))[0]


def test_field_pointer_span():
    sb = sb_with()
    assert ground(sb, GroupCap(members=[B, S], cap_usd=Decimal(180), spans=[Span(source="request.budget_usd", text="180")]))[0]
    ok, why = ground(sb, GroupCap(members=[B, S], cap_usd=Decimal(190), spans=[Span(source="request.budget_usd", text="190")]))
    assert not ok and "does not equal" in why
    ok, why = ground(sb, GroupCap(members=[B], cap_usd=Decimal(1), spans=[Span(source="request.nope", text="1")]))
    assert not ok and "unknown request field" in why


def test_clause_dated_after_as_of_is_context():
    sb = sb_with("From July 1 the joint cap is $150.")
    reg = Register(sb)
    [r] = reg.add([GroupCap(members=[B, S], cap_usd=Decimal(150), effective_on=date(2026, 7, 1),
                            spans=q("From July 1 the joint cap is $150"))])
    assert r.status == "context" and "after as_of" in r.reason
    assert reg.binding() == []


def test_date_must_appear_in_span():
    sb = sb_with("From July 1 the joint cap is $150.")
    ok, why = ground(sb, GroupCap(members=[B, S], cap_usd=Decimal(150), effective_on=date(2026, 7, 2),
                                  spans=q("From July 1 the joint cap is $150")))
    assert not ok and "effective_on=2026-07-02" in why


def test_date_without_year_anchoring():
    as_of = date(2026, 12, 12)
    assert anchor_year(1, 5, as_of) == date(2027, 1, 5)  # more than 180 days back -> next year
    assert anchor_year(10, 5, as_of) == date(2026, 10, 5)
    assert dates_in("Results by Jan 31 or 2026-10-05; also 5 March 2027 and January 31, 2026.", as_of) == [
        date(2026, 10, 5), date(2027, 1, 31), date(2026, 1, 31), date(2027, 3, 5)]
    assert dates_in("costs may rise 5 points", as_of) == []


def test_limit_row_classes_bind_only_in_force():
    asof = REQ["case_01"].as_of
    ann = LimitRow(limit_id="ad-limit_9101", scope_id="scope_110", ad_id="ad_12", max_spend_usd=Decimal(80),
                   remaining_capacity=None, effective_on=asof + timedelta(days=9), reported_on=asof,
                   reason="Next booking proposal: Boston text may take $80 once approved.",
                   limit_class="announced_not_effective")
    sup = LimitRow(limit_id="ad-limit_9102", scope_id="scope_110", ad_id="ad_12", max_spend_usd=Decimal(40),
                   remaining_capacity=None, effective_on=asof - timedelta(days=20), reported_on=asof - timedelta(days=20),
                   reason="Preliminary slot spec superseded: Boston text up to $40.", limit_class="superseded")
    sb = sb_with(limits=[ann, sup])
    reg = Register(sb)
    out = reg.add([
        LinearAllocationConstraint(terms=[LinearTerm(cell=B)], operator="<=", bound_usd=Decimal(80),
                                   spans=[Span(source="ad-limit_9101", text="Boston text may take $80")]),
        LinearAllocationConstraint(terms=[LinearTerm(cell=B)], operator="<=", bound_usd=Decimal(40),
                                   spans=[Span(source="ad-limit_9102", text="Boston text up to $40")]),
        IndivisibleBlock(cell=B, price_usd=Decimal(55),
                         spans=[Span(source="ad-limit_01", text="cleared up to $55 of additional spend")]),
    ])
    assert [r.status for r in out] == ["context", "context", "binding"]
    assert "announced_not_effective" in out[0].reason and "superseded" in out[1].reason


def test_ambiguous_pairing():
    sb = sb_with("Signed blocks: ad_12 at $40 and ad_13 at $60.")
    ob = IndivisibleBlock(cell=B, price_usd=Decimal(40), spans=q("Signed blocks: ad_12 at $40 and ad_13 at $60"))
    ok, why = ground(sb, ob)
    assert not ok and why.startswith("AMBIGUOUS_PAIRING")
    sb_usd = sb_with("Signed blocks: ad_12 at USD 40 and ad_13 at USD 60.")
    ok, why = ground(sb_usd, IndivisibleBlock(cell=B, price_usd=Decimal(40),
                                              spans=q("Signed blocks: ad_12 at USD 40 and ad_13 at USD 60")))
    assert not ok and why.startswith("AMBIGUOUS_PAIRING")
    ob2 = IndivisibleBlock(cell=B, price_usd=Decimal(40),
                           spans=q("Signed blocks: ad_12 at $40 and ad_13 at $60") + q("ad_12 at $40"))
    assert ground(sb, ob2)[0]


def test_cells_must_be_client_cells():
    sb = sb_with()
    peer = next(a.ad_id for a in sb.ads if a.is_peer)
    ok, why = ground(sb, GroupCap(members=[CellRef(scope_id="scope_110", ad_id=peer)], cap_usd=Decimal(180),
                                  spans=q("Divide the $180")))
    assert not ok and "not client cells" in why


def test_words_and_counts():
    sb = sb_with("Fund only one Boston variant and require 10 confirmed orders.")
    assert ground(sb, AtMostK(members=[B, S], k=1, spans=q("Fund only one Boston variant")))[0]
    assert ground(sb, MinConfirmedOutcomes(cells=[B], n=10, spans=q("require 10 confirmed orders")))[0]
    ok, why = ground(sb, MinConfirmedOutcomes(cells=[B], n=12, spans=q("require 10 confirmed orders")))
    assert not ok and "n=12" in why


def test_test_terms_and_unit_economics():
    sb = sb_with("A test costs $25 per arm plus a $5 setup fee, starting June 10 with 3 review days. "
                 "Contribution is $12 per order.")
    tt = Terms(media_per_arm_usd=Decimal(25), setup_fee_usd=Decimal(5), review_days=3, start_date=date(2026, 6, 10),
                   spans=q("A test costs $25 per arm plus a $5 setup fee, starting June 10 with 3 review days"))
    assert ground(sb, tt)[0]
    reg = Register(sb)
    [r] = reg.add([tt])
    assert r.status == "binding"  # a future start date is a planning parameter, not context
    ue = UnitEconomics(value_per_outcome_usd=Decimal(13), spans=q("Contribution is $12 per order"))
    assert not ground(sb, ue)[0]


def test_bounded_audit_report_must_match():
    sb = sb_with("Audit secondary-report_04 with 28 reviews, 0 known and 28 unresolved.")
    ok, why = ground(sb, BoundedAudit(report_id="secondary-report_04", delivery_id="delivery_01",
                                      metric="seven_day_uninstall_rate", denominator=28, known_events=0, unresolved=28,
                                      spans=q("Audit secondary-report_04 with 28 reviews, 0 known and 28 unresolved")))
    assert not ok and "belongs to delivery_04" in why


def test_register_ids_withdraw_history_and_families():
    sb = sb_with("Joint cap $150 from 2026-05-01, then $140 from 2026-06-01, then $120 from 2026-07-01.")
    reg = Register(sb)
    sp = q("Joint cap $150 from 2026-05-01, then $140 from 2026-06-01, then $120 from 2026-07-01")
    out = reg.add([
        GroupCap(members=[B, S], cap_usd=Decimal(150), effective_on=date(2026, 5, 1), family="joint", spans=sp),
        GroupCap(members=[B, S], cap_usd=Decimal(140), effective_on=date(2026, 6, 1), family="joint", spans=sp),
        GroupCap(members=[B, S], cap_usd=Decimal(120), effective_on=date(2026, 7, 1), family="joint", spans=sp),
        GroupCap(members=[B, S], cap_usd=Decimal(999), spans=sp),
    ])
    assert [r.obligation_id for r in out] == ["O1", "O2", "O3", "O4"]
    assert [r.status for r in out] == ["superseded", "binding", "context", "rejected"]
    reg.withdraw(["O2"], "corrected_interpretation")
    st = {r.obligation_id: r.status for r in reg.all()}
    assert st == {"O1": "binding", "O2": "withdrawn", "O3": "context", "O4": "rejected"}
    assert [r.version for r in reg.history() if r.obligation_id == "O2"] == [1, 2]
    assert [r.obligation_id for r in reg.binding()] == ["O1"]


def test_prose_number_exemptions():
    t = ("Use scope_110 and ad_12 from delivery_04, arm_01. On 2026-06-05, Jun 8 and 8 June 2026 the 00:03–00:04 "
         "shot at 3.0 s, the 2nd cut, in 2026, spend $1,040.50 and 12% and 4.2.")
    assert [(tok, str(v), p) for tok, v, p in prose_numbers(t)] == [("$1,040.50", "1040.50", 2), ("12%", "12", 0),
                                                                     ("4.2", "4.2", 1)]


def test_restated_in_force_ad_limit_is_rejected_with_reason():
    asof = REQ["case_01"].as_of
    lim = LimitRow(limit_id="ad-limit_9201", scope_id="scope_110", ad_id="ad_12", max_spend_usd=Decimal(62),
                   remaining_capacity=None, effective_on=asof - timedelta(days=3), reported_on=asof - timedelta(days=3),
                   reason="Current approved ceiling for this delivery line.", limit_class="in_force")
    sb = sb_with(limits=[lim])
    for spans in ([Span(source="ad-limit_9201", text="62.0")],
                  [Span(source="ad-limit_9201.max_spend_usd", text="62")],
                  [Span(source="ad-limit_9201", text="Current approved ceiling for this delivery line.")]):
        ok, why = ground(sb, GroupCap(members=[B], cap_usd=Decimal(62), spans=spans))
        assert not ok and why.startswith("REDUNDANT_AD_LIMIT: ad-limit_9201")
    # a stricter cap, a request clause or a shared cap keeps the normal grounding path
    ok, why = ground(sb, GroupCap(members=[B], cap_usd=Decimal(50), spans=[Span(source="ad-limit_9201", text="62")]))
    assert not ok and "REDUNDANT" not in why
    sb2 = sb_with("Keep Boston text at $62 in total.", limits=[lim])
    assert ground(sb2, GroupCap(members=[B], cap_usd=Decimal(62), spans=q("Keep Boston text at $62 in total")))[0]
    ok, why = ground(sb, GroupCap(members=[B, S], cap_usd=Decimal(62), spans=[Span(source="ad-limit_9201", text="62")]))
    assert "REDUNDANT" not in why
