"""Track B: OpenAI-compatible client, usage meter and response cache (mock transport, no network)."""
from __future__ import annotations

import asyncio
import base64
import json

import httpx
import pytest

from orchestrate.config import Primary
from orchestrate.contracts.llm import (ChatRequest, ImagePart, Message, TextPart, ToolCall,
                                       ToolSpec, Usage)
from orchestrate.llm.cache import ResponseCache
from orchestrate.llm.openai_compat import (CircuitBreaker, LLMRequestError, LLMUnavailableError,
                                           OpenAICompatClient)
from orchestrate.llm.usage import UsageMeter

SETTINGS = Primary(timeout_s=5)
TOOLS = [ToolSpec(name="get_brief", description="brief", parameters={"type": "object", "properties": {
             "campaign_id": {"type": "string"}}, "required": ["campaign_id"]}),
         ToolSpec(name="query_delivery", description="rows", parameters={"type": "object", "properties": {
             "scope_id": {"type": "string"}}, "required": ["scope_id"]})]


def run(coro):
    return asyncio.run(coro)


def user(text: str) -> Message:
    return Message(role="user", content=[TextPart(text=text)])


def reply(content=None, tool_calls=None, finish="stop", usage=None, refusal=None, reasoning="r"):
    return {"id": "resp-1", "model": "subq-savant-1.4", "choices": [{"index": 0, "finish_reason": finish,
            "message": {"role": "assistant", "content": content, "tool_calls": tool_calls,
                        "refusal": refusal, "reasoning": reasoning}}],
            "usage": usage or {"prompt_tokens": 100, "completion_tokens": 20,
                               "prompt_tokens_details": {"cached_tokens": 0},
                               "completion_tokens_details": {"reasoning_tokens": 5}}}


def tc(i, name, args):
    return {"id": f"call_{i}", "type": "function", "function": {"name": name, "arguments": args}}


class Server:
    """Scripted mock: each item is a dict (200 JSON), an httpx.Response, or an exception."""

    def __init__(self, *items):
        self.items = list(items)
        self.bodies: list[dict] = []
        self.headers: list[httpx.Headers] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.bodies.append(json.loads(request.content))
        self.headers.append(request.headers)
        item = self.items.pop(0) if len(self.items) > 1 else self.items[0]
        if isinstance(item, Exception):
            raise item
        if isinstance(item, httpx.Response):
            return item
        return httpx.Response(200, json=item)


async def _nosleep(_s):
    return None


def client(server, meter=None, cache=None, breaker=None, **kw):
    return OpenAICompatClient(SETTINGS, meter or UsageMeter(), cache, api_key="test-key",
                              transport=httpx.MockTransport(server), sleep=_nosleep,
                              breaker=breaker or CircuitBreaker(threshold=100), **kw)


def test_text_answer_and_request_shape():
    srv = Server(reply("Hello."))
    r = run(client(srv).complete(ChatRequest(messages=[
        Message(role="system", content=[TextPart(text="sys")]), user("Say hello")], max_output_tokens=777)))
    assert r.text == "Hello." and r.finish_reason == "stop" and r.reasoning == "r"
    assert r.response_id == "resp-1" and r.provider == "openai_compatible" and not r.cached
    b = srv.bodies[0]
    assert b["model"] == "subq-savant-1.4" and b["max_tokens"] == 777
    assert "temperature" not in b and "tools" not in b and "response_format" not in b
    assert b["reasoning_effort"] == "medium"
    assert b["messages"] == [{"role": "system", "content": "sys"}, {"role": "user", "content": "Say hello"}]
    assert srv.headers[0]["authorization"] == "Bearer test-key"


def test_parallel_tool_calls_and_tool_error_round_trip():
    srv = Server(reply(None, [tc(1, "get_brief", '{"campaign_id": "C1"}'),
                              tc(2, "query_delivery", '{"scope_id": "S9"}')], finish="tool_calls"),
                 reply("C1 has $1000; S9 unknown."))
    c = client(srv)
    req = ChatRequest(messages=[user("both")], tools=TOOLS, reasoning_effort="low")
    r1 = run(c.complete(req))
    assert r1.finish_reason == "tool_calls" and [t.name for t in r1.tool_calls] == ["get_brief", "query_delivery"]
    assert r1.tool_calls[0].arguments == {"campaign_id": "C1"} and r1.tool_calls[1].id == "call_2"
    b = srv.bodies[0]
    assert b["tool_choice"] == "auto" and b["parallel_tool_calls"] is True and b["reasoning_effort"] == "low"
    assert b["tools"][0] == {"type": "function", "function": {"name": "get_brief", "description": "brief",
                                                              "parameters": TOOLS[0].parameters}}
    msgs = [user("both"), Message(role="assistant", tool_calls=r1.tool_calls),
            Message(role="tool", tool_call_id="call_1", content=[TextPart(text='{"budget_usd": 1000}')]),
            Message(role="tool", tool_call_id="call_2", content=[TextPart(text='{"error": "UNKNOWN_SCOPE"}')])]
    r2 = run(c.complete(ChatRequest(messages=msgs, tools=TOOLS)))
    assert r2.text.startswith("C1") and r2.finish_reason == "stop"
    sent = srv.bodies[1]["messages"]
    assert sent[1] == {"role": "assistant", "content": None, "tool_calls": [
        {"id": "call_1", "type": "function", "function": {"name": "get_brief", "arguments": '{"campaign_id": "C1"}'}},
        {"id": "call_2", "type": "function", "function": {"name": "query_delivery", "arguments": '{"scope_id": "S9"}'}}]}
    assert sent[3] == {"role": "tool", "tool_call_id": "call_2", "content": '{"error": "UNKNOWN_SCOPE"}'}


def test_forced_tool_choice():
    srv = Server(reply(None, [tc(1, "get_brief", "{}")], finish="tool_calls"))
    run(client(srv).complete(ChatRequest(messages=[user("x")], tools=TOOLS, tool_choice="get_brief")))
    assert srv.bodies[0]["tool_choice"] == {"type": "function", "function": {"name": "get_brief"}}


def test_strict_schema():
    schema = {"name": "plan", "schema": {"type": "object", "properties": {"a": {"type": "number"}},
                                         "required": ["a"], "additionalProperties": False}}
    srv = Server(reply('{"a": 1}'))
    r = run(client(srv).complete(ChatRequest(messages=[user("x")], response_schema=schema)))
    assert json.loads(r.text) == {"a": 1}
    assert srv.bodies[0]["response_format"] == {"type": "json_schema", "json_schema": {
        "name": "plan", "strict": True, "schema": schema["schema"]}}


def test_image_part_mapping_with_label():
    b64 = base64.b64encode(b"\xff\xd8fakejpeg").decode()
    srv = Server(reply("A parlour.", usage={"prompt_tokens": 311, "completion_tokens": 50,
                                            "prompt_tokens_details": {"cached_tokens": 0, "multimodal_tokens": {"image": 197}},
                                            "completion_tokens_details": {"reasoning_tokens": 40}}))
    msg = Message(role="user", content=[TextPart(text="Describe."),
                                        ImagePart(data_b64=b64, label="ad_13 frame at 3000 ms"),
                                        ImagePart(data_b64=b64, media_type="image/png")])
    r = run(client(srv).complete(ChatRequest(messages=[msg])))
    assert r.usage.image_tokens == 197 and r.usage.reasoning_tokens == 40
    assert srv.bodies[0]["messages"][0]["content"] == [
        {"type": "text", "text": "Describe."},
        {"type": "text", "text": "ad_13 frame at 3000 ms"},
        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}}]


def test_truncation_empty_text():
    srv = Server(reply("", finish="length"))
    r = run(client(srv).complete(ChatRequest(messages=[user("essay")], max_output_tokens=30)))
    assert r.finish_reason == "length" and r.text is None


def test_refusal():
    srv = Server(reply(None, refusal="I can't help with that.", finish="stop"))
    r = run(client(srv).complete(ChatRequest(messages=[user("x")])))
    assert r.finish_reason == "refusal" and r.refusal == "I can't help with that."


def test_malformed_tool_json_kept_not_raised():
    srv = Server(reply(None, [tc(1, "get_brief", '{"campaign_id": "C1"'), tc(2, "get_brief", "[1]")],
                       finish="tool_calls"))
    r = run(client(srv).complete(ChatRequest(messages=[user("x")], tools=TOOLS)))
    a, b = r.tool_calls
    assert a.arguments is None and a.raw_arguments == '{"campaign_id": "C1"' and a.parse_error
    assert b.arguments is None and "not an object" in b.parse_error


def test_429_then_success_retries():
    meter = UsageMeter()
    sleeps = []

    async def rec(s):
        sleeps.append(s)

    srv = Server(httpx.Response(429, json={"error": {"message": "slow down"}}, headers={"retry-after": "2"}),
                 httpx.Response(503, text="busy"), reply("ok"))
    c = OpenAICompatClient(SETTINGS, meter, api_key="k", transport=httpx.MockTransport(srv), sleep=rec,
                           breaker=CircuitBreaker(threshold=100))
    r = run(c.complete(ChatRequest(messages=[user("x")])))
    assert r.text == "ok" and len(srv.bodies) == 3 and len(sleeps) == 2
    assert sleeps[0] >= 2  # Retry-After honoured
    assert all(0 <= s <= c.backoff_max_s for s in sleeps)
    assert meter.totals()["calls"] == 1 and meter.totals()["errors"] == 0


def test_400_not_retried_typed_error():
    meter = UsageMeter()
    srv = Server(httpx.Response(400, json={"error": {"message": "Unsupported value: 'temperature' must be 1.",
                                                     "type": "invalid_request_error"}}))
    with pytest.raises(LLMRequestError) as ei:
        run(client(srv, meter).complete(ChatRequest(messages=[user("x")])))
    assert ei.value.status == 400 and "temperature" in ei.value.message and len(srv.bodies) == 1
    assert meter.totals()["errors"] == 1


def test_timeout_path_exhausts_four_attempts():
    meter = UsageMeter()
    srv = Server(httpx.ReadTimeout("slow"))
    with pytest.raises(LLMUnavailableError) as ei:
        run(client(srv, meter).complete(ChatRequest(messages=[user("x")])))
    assert len(srv.bodies) == 4 and "timeout" in str(ei.value)
    assert meter.totals() | {} and meter.totals()["errors"] == 1


def test_connection_error_retried():
    srv = Server(httpx.ConnectError("refused"), reply("ok"))
    assert run(client(srv).complete(ChatRequest(messages=[user("x")]))).text == "ok"


def test_circuit_breaker_fails_fast():
    t = [0.0]
    br = CircuitBreaker(threshold=4, cooldown_s=30, clock=lambda: t[0])
    srv = Server(httpx.Response(500, text="down"))
    c = client(srv, breaker=br)
    with pytest.raises(LLMUnavailableError):
        run(c.complete(ChatRequest(messages=[user("x")])))
    n = len(srv.bodies)
    with pytest.raises(LLMUnavailableError, match="circuit open"):
        run(c.complete(ChatRequest(messages=[user("x")])))
    assert len(srv.bodies) == n  # no request sent while open
    t[0] = 31.0
    srv.items = [reply("back")]
    assert run(c.complete(ChatRequest(messages=[user("x")]))).text == "back"


def test_usage_and_cost_math():
    u = {"prompt_tokens": 1_000_000, "completion_tokens": 200_000,
         "prompt_tokens_details": {"cached_tokens": 400_000},
         "completion_tokens_details": {"reasoning_tokens": 150_000}}
    meter = UsageMeter()
    srv = Server(reply("ok", usage=u))
    r = run(client(srv, meter).complete(ChatRequest(messages=[user("x")], purpose="audit", case_id="case_01")))
    # 600k * 0.10 + 400k * 0.01 + 200k * 0.50 per M = 0.06 + 0.004 + 0.10
    assert r.usage.cost_usd == pytest.approx(0.164)
    assert r.usage.cached_input_tokens == 400_000 and r.usage.reasoning_tokens == 150_000
    tot = meter.per_case("case_01")
    assert tot["calls"] == 1 and tot["input_tokens"] == 1_000_000 and tot["cost_usd"] == pytest.approx(0.164)
    j = meter.to_json()
    assert set(j) == {"overall", "per_model", "per_purpose", "per_case"}
    assert "openai_compatible/subq-savant-1.4" in j["per_model"] and "audit" in j["per_purpose"]
    json.dumps(j)


def test_provider_cost_used_when_given():
    srv = Server(reply("ok", usage={"prompt_tokens": 10, "completion_tokens": 1, "cost": 0.123}))
    assert run(client(srv).complete(ChatRequest(messages=[user("x")]))).usage.cost_usd == 0.123


def test_meter_records_cached_without_cost():
    m = UsageMeter()
    m.record("p", "m", "agent", "c1", Usage(input_tokens=10, output_tokens=5, cost_usd=1.0), 1.0)
    m.record("p", "m", "agent", "c1", Usage(input_tokens=10, output_tokens=5, cost_usd=1.0), 0.0, cached=True)
    t = m.totals()
    assert t["calls"] == 2 and t["cached_calls"] == 1 and t["input_tokens"] == 10 and t["cost_usd"] == 1.0


def test_cache_hit_and_miss(tmp_path):
    cache = ResponseCache(tmp_path / "c")
    meter = UsageMeter()
    srv = Server(reply("first"))
    c = client(srv, meter, cache)
    req = ChatRequest(messages=[user("x")], case_id="case_01")
    r1 = run(c.complete(req, cache_salt="sandbox-abc"))
    r2 = run(c.complete(req, cache_salt="sandbox-abc"))
    assert len(srv.bodies) == 1 and not r1.cached and r2.cached and r2.text == "first"
    assert r2.usage.cost_usd == 0.0
    t = meter.totals()
    assert t["calls"] == 2 and t["cached_calls"] == 1 and t["cost_usd"] == pytest.approx(r1.usage.cost_usd)
    run(c.complete(req, cache_salt="sandbox-def"))  # salt changes the key
    assert len(srv.bodies) == 2


def test_cache_does_not_store_failures(tmp_path):
    cache = ResponseCache(tmp_path / "c")
    srv = Server(httpx.Response(400, json={"error": {"message": "bad"}}))
    with pytest.raises(LLMRequestError):
        run(client(srv, cache=cache).complete(ChatRequest(messages=[user("x")])))
    assert len(cache) == 0


def test_cache_key_sensitivity(tmp_path):
    cache = ResponseCache(tmp_path / "c")
    img1 = base64.b64encode(b"image-one").decode()
    img2 = base64.b64encode(b"image-two").decode()

    def req(text="x", img=img1, label="L", **kw):
        return ChatRequest(messages=[Message(role="user", content=[TextPart(text=text),
                                                                   ImagePart(data_b64=img, label=label)])], **kw)

    s = {"provider": "openai_compatible", "reasoning_effort": "medium"}
    base = cache.key(req(), "m", s)
    assert base == cache.key(req(), "m", s)
    assert base == cache.key(req(purpose="audit", case_id="other"), "m", s)  # not sent to provider
    variants = [cache.key(req(text="y"), "m", s), cache.key(req(img=img2), "m", s),
                cache.key(req(label="L2"), "m", s), cache.key(req(), "m2", s),
                cache.key(req(), "m", {**s, "reasoning_effort": "low"}),
                cache.key(req(tools=TOOLS), "m", s), cache.key(req(tools=TOOLS, tool_choice="required"), "m", s),
                cache.key(req(response_schema={"name": "a", "schema": {}}), "m", s),
                cache.key(req(max_output_tokens=10), "m", s), cache.key(req(reasoning_effort="low"), "m", s),
                cache.key(req(), "m", s, salt="prompt-v2")]
    assert len(set(variants + [base])) == len(variants) + 1
    # image bytes are hashed, not stored in the key material
    assert img1 not in base


def test_assistant_tool_call_round_trip_in_key(tmp_path):
    cache = ResponseCache(tmp_path / "c")
    a = Message(role="assistant", tool_calls=[ToolCall(id="1", name="get_brief", arguments={}, raw_arguments="{}")])
    b = Message(role="assistant", tool_calls=[ToolCall(id="1", name="get_brief", arguments={"x": 1},
                                                       raw_arguments='{"x":1}')])
    assert cache.key(ChatRequest(messages=[a]), "m") != cache.key(ChatRequest(messages=[b]), "m")


def test_in_flight_cap():
    state = {"now": 0, "peak": 0}

    class T(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            state["now"] += 1
            state["peak"] = max(state["peak"], state["now"])
            await asyncio.sleep(0.01)
            state["now"] -= 1
            return httpx.Response(200, json=reply("ok"))

    c = OpenAICompatClient(SETTINGS, UsageMeter(), api_key="k", transport=T(), max_in_flight=3,
                           breaker=CircuitBreaker(threshold=100))

    async def many():
        await asyncio.gather(*(c.complete(ChatRequest(messages=[user(str(i))])) for i in range(12)))
    run(many())
    assert state["peak"] == 3
