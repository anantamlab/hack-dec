import asyncio
from types import SimpleNamespace

from orchestrate.agent.loop import Trace, _run_loop
from orchestrate.contracts.llm import ChatResponse, Message, TextPart, ToolCall, Usage
from orchestrate.tools import tool_specs


class LLMRequestError(Exception):
    pass


class AutoOnlyClient:
    """Rejects named tool_choice like Muse Ember; answers with submit_plan when only it is offered."""

    def __init__(self):
        self.requests = []

    async def complete(self, req):
        self.requests.append(req)
        if req.tool_choice not in ("auto",):
            raise LLMRequestError('HTTP 400: only "auto" is supported for `tool_choice`')
        names = [t.name for t in req.tools]
        call = ToolCall(id=f"c{len(self.requests)}", name=names[0] if len(names) == 1 else "get_evidence",
                        arguments={}, raw_arguments="{}")
        return ChatResponse(text=None, tool_calls=[call], finish_reason="tool_calls", usage=Usage(), latency_s=0.0,
                            model="m", provider="p")


class FakeTools:
    def __init__(self, st):
        self.st = st

    async def call(self, name, args, call_id):
        if name == "submit_plan":
            self.st.accepted_row = object()
            return {"ok": True, "status": "accepted"}, []
        return {"ok": True}, []


def test_final_mode_offers_only_submit_plan_and_falls_back_to_auto():
    st = SimpleNamespace(accepted_row=None)
    client = AutoOnlyClient()
    settings = SimpleNamespace(agent=SimpleNamespace(case_token_cap=10**9, case_cost_cap_usd=10.0),
                               primary=SimpleNamespace(max_output_tokens=100, reasoning_effort=None))
    counters = {"turns": 0, "tool_calls": 0, "tool_errors": 0, "submits": 0, "corrections": 0}
    msgs = [Message(role="user", content=[TextPart(text="x")])]
    reason = asyncio.run(_run_loop(msgs, st, FakeTools(st), tool_specs(), client, settings, Trace(None), counters,
                                   max_turns=3, reserved=2, meter=None, case_id="c"))
    assert reason == "accepted"
    final = [r for r in client.requests if len(r.tools) == 1]
    assert final and final[0].tools[0].name == "submit_plan"
    assert final[0].tool_choice == "submit_plan" and final[-1].tool_choice == "auto"
    assert counters["no_forced_tool_choice"] == 1
