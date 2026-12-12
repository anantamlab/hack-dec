import asyncio
import json

from orchestrate.tools import CaseState, CaseTools, tool_specs


def test_tool_specs_inline_refs():
    specs = tool_specs()
    assert [s.name for s in specs] == ["get_evidence", "inspect_media", "calc", "register_obligations",
                                       "record_judgments", "solve_allocation", "plan_test", "submit_plan"]
    for s in specs:
        assert "$ref" not in json.dumps(s.parameters), s.name


def test_submit_schema_requires_comparison_status_keys():
    """finding / decision_rule are listed as required (nullable) so the model cannot drop them."""
    from orchestrate.contracts.plan import ComparisonItem
    sub = next(s for s in tool_specs() if s.name == "submit_plan")
    item = sub.parameters["properties"]["plan"]["properties"]["comparisons"]["items"]
    assert {"finding", "decision_rule"} <= set(item["required"])
    assert {"type": "null"} in item["properties"]["finding"]["anyOf"]
    # the contract itself is unchanged: a comparison without the keys still validates (the verifier rejects it)
    c = ComparisonItem(status="analyzed", comparison_id="ab-test_01", arms=["a", "b"], varied=[], held_fixed=[])
    assert c.finding is None and c.decision_rule is None
    assert len(set(item["required"])) == len(item["required"])


def test_bad_arguments_return_typed_errors():
    st = CaseState(sb=None, metrics={}, ledger=None, register=None, media=None, settings=None)
    t = CaseTools(st)
    res, imgs = asyncio.run(t.call("get_evidence", {"view": "nope"}, "c1"))
    assert res["ok"] is False and res["error"]["code"] == "INVALID_ARGUMENTS" and imgs == []
    res, _ = asyncio.run(t.call("get_evidence", None, "c2"))
    assert res["error"]["code"] == "INVALID_JSON"
    res, _ = asyncio.run(t.call("no_such_tool", {}, "c3"))
    assert res["error"]["code"] == "UNKNOWN_TOOL"


def test_audit_results_from_binding_bounded_audit():
    from decimal import Decimal
    from types import SimpleNamespace

    from orchestrate.contracts.obligations import BoundedAudit, Span
    from orchestrate.tools import audit_results

    span = [Span(source="case_x", text="review 100 items")]
    body = BoundedAudit(spans=span, report_id="secondary-report_1", delivery_id="delivery_1", metric="complaint_rate",
                        denominator=100, known_events=0, unresolved=2, max_added_per_unresolved=1)
    ro = SimpleNamespace(obligation_id="O1", body=body)
    req = SimpleNamespace(secondary_operator="<=", secondary_limit_pct=Decimal("2"))
    res = audit_results([ro], req)["O1"]
    assert res["passes"] is True and res["zero_slack"] is True and res["worst_case_pct"] == 2
    res = audit_results([ro], SimpleNamespace(secondary_operator="<=", secondary_limit_pct=Decimal("1.5")))["O1"]
    assert res["passes"] is False
