import asyncio
import json

from orchestrate.tools import CaseState, CaseTools, tool_specs


def test_tool_specs_inline_refs():
    specs = tool_specs()
    assert [s.name for s in specs] == ["get_evidence", "inspect_media", "calc", "register_obligations",
                                       "record_judgments", "solve_allocation", "plan_test", "submit_plan"]
    for s in specs:
        assert "$ref" not in json.dumps(s.parameters), s.name


def test_bad_arguments_return_typed_errors():
    st = CaseState(sb=None, metrics={}, ledger=None, register=None, media=None, settings=None)
    t = CaseTools(st)
    res, imgs = asyncio.run(t.call("get_evidence", {"view": "nope"}, "c1"))
    assert res["ok"] is False and res["error"]["code"] == "INVALID_ARGUMENTS" and imgs == []
    res, _ = asyncio.run(t.call("get_evidence", None, "c2"))
    assert res["error"]["code"] == "INVALID_JSON"
    res, _ = asyncio.run(t.call("no_such_tool", {}, "c3"))
    assert res["error"]["code"] == "UNKNOWN_TOOL"
