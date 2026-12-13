"""Track C: the date source the prompt names for test timing grounds, and the prompt carries both
test-safety lines (clearances in force; decision_deadline as the review date)."""
from __future__ import annotations

from decimal import Decimal

from orchestrate.agent.prompts import SYSTEM_PROMPT
from orchestrate.calc.testplan import plan_test
from orchestrate.contracts.obligations import Span, TestTerms
from orchestrate.obligations import Register
from tests._d_fixtures import build_sandbox, load_requests


def _req_with_deadline():
    return next(r for r in load_requests() if r.decision_deadline is not None)


def test_decision_deadline_span_grounds_result_deadline():
    req = _req_with_deadline()
    sb = build_sandbox(req)
    iso = req.decision_deadline.isoformat()
    t = TestTerms(spans=[Span(source="request.budget_usd", text=str(int(req.budget_usd))),
                         Span(source="request.decision_deadline", text=iso)],
                  media_per_arm_usd=Decimal(int(req.budget_usd)), result_deadline=req.decision_deadline)
    r = Register(sb).add([t])[0]
    assert r.status == "binding", r.reason
    # a different date in the same span source does not ground
    bad = t.model_copy(update={"spans": [t.spans[0], Span(source="request.decision_deadline", text="2001-01-01")]})
    assert Register(sb).add([bad])[0].status == "rejected"


def test_fits_deadline_uses_the_registered_deadline():
    req = _req_with_deadline()
    d = req.decision_deadline
    from datetime import timedelta
    base = dict(spans=[Span(source="request.question", text="x")], media_per_arm_usd=Decimal(10),
                required_per_arm=10, assignable_per_day_per_arm=10, review_days=1)
    on_time = TestTerms(**base, start_date=d - timedelta(days=2), result_deadline=d)
    late = TestTerms(**base, start_date=d - timedelta(days=1), result_deadline=d)
    assert plan_test(on_time, Decimal(100), Decimal(0))["fits_deadline"] is True   # equality passes
    assert plan_test(late, Decimal(100), Decimal(0))["fits_deadline"] is False


def test_prompt_has_test_safety_lines():
    assert "A proposed test stays inside the clearances in force" in SYSTEM_PROMPT
    assert "request.decision_deadline" in SYSTEM_PROMPT


def test_prompt_sorts_binding_context_and_hypothetical_statements():
    """P5-02: an opinion is context and a what-if is reported, never funded on, unless the request binds it."""
    import re
    from orchestrate.agent.prompts import PROMPT_VERSION
    assert PROMPT_VERSION == "p5.0"
    line = next(x for x in SYSTEM_PROMPT.splitlines() if x.startswith("Sort each sentence before you register it."))
    for part in ("Binding:", "Context:", "never overrides a request field, the request operator or an in-force row",
                 "Hypothetical:", "fund on the current values unless the request makes it a funding condition"):
        assert part in line
    assert not re.search(r"\b(case|scope|ad|campaign)_\d+", line)   # policy only, no case or row id
