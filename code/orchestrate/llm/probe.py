"""Live complete-exchange probe of the primary model and the ScaleDown advisor.

`probe(settings)` returns {"ok", "model", "provider", "capabilities": {name: {ok, latency_s, tokens,
detail}}, "usage"}. No keys, headers or request bodies are returned. No response cache is used.
"""
from __future__ import annotations

import base64
import json
import time
from typing import Any, Awaitable, Callable

from orchestrate.config import Settings
from orchestrate.contracts.llm import ChatRequest, ChatResponse, ImagePart, Message, TextPart, ToolSpec
from orchestrate.llm.openai_compat import OpenAICompatClient
from orchestrate.llm.usage import UsageMeter

PROBE_IMAGE = "media/amul/nashik-scooping-parlour-1931441694681199.jpg"
TOOLS = [
    ToolSpec(name="get_brief", description="Return the campaign brief for a campaign id.",
             parameters={"type": "object", "properties": {"campaign_id": {"type": "string"}},
                         "required": ["campaign_id"], "additionalProperties": False}),
    ToolSpec(name="query_delivery", description="Return delivery rows for a scope id.",
             parameters={"type": "object", "properties": {"scope_id": {"type": "string"}},
                         "required": ["scope_id"], "additionalProperties": False}),
]
PLAN_SCHEMA = {"name": "plan", "schema": {
    "type": "object", "additionalProperties": False, "required": ["allocations", "rationale"],
    "properties": {"allocations": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["ad_id", "amount_usd"],
        "properties": {"ad_id": {"type": "string"}, "amount_usd": {"type": "number"}}}},
        "rationale": {"type": "string"}}}}


def _u(text: str) -> Message:
    return Message(role="user", content=[TextPart(text=text)])


def _tokens(r: ChatResponse) -> dict[str, Any]:
    u = r.usage
    return {"input": u.input_tokens, "cached": u.cached_input_tokens, "output": u.output_tokens,
            "reasoning": u.reasoning_tokens, "image": u.image_tokens, "cost_usd": u.cost_usd}


async def _check(name: str, out: dict, fn: Callable[[], Awaitable[tuple[bool, str, ChatResponse | None]]]) -> Any:
    t0 = time.perf_counter()
    try:
        ok, detail, resp = await fn()
        out[name] = {"ok": bool(ok), "latency_s": round(time.perf_counter() - t0, 2),
                     "tokens": _tokens(resp) if resp else None, "detail": detail[:300],
                     "finish_reason": resp.finish_reason if resp else None}
        return resp
    except Exception as e:  # report, do not stop the probe
        out[name] = {"ok": False, "latency_s": round(time.perf_counter() - t0, 2), "tokens": None,
                     "detail": f"{type(e).__name__}: {e}"[:300]}
        return None


async def probe(settings: Settings, image_path: str | None = None, transport=None) -> dict[str, Any]:
    """`transport` (an httpx transport) is for offline tests only."""
    meter = UsageMeter()
    caps: dict[str, Any] = {}
    p = "probe"
    async with OpenAICompatClient(settings.primary, meter, transport=transport) as c:
        async def text():
            r = await c.complete(ChatRequest(messages=[_u("Reply with the single word OK.")],
                                             max_output_tokens=400, reasoning_effort="low", purpose=p))
            return bool(r.text) and r.finish_reason == "stop", f"text={r.text!r}", r
        await _check("text", caps, text)

        async def image():
            img = image_path or str(settings.dataset_dir() / PROBE_IMAGE)
            b64 = base64.b64encode(open(img, "rb").read()).decode()
            msg = Message(role="user", content=[
                TextPart(text="Describe this ad image in one sentence. Quote any visible text exactly."),
                ImagePart(data_b64=b64, label="probe image (amul parlour)")])
            r = await c.complete(ChatRequest(messages=[msg], max_output_tokens=2500, reasoning_effort="low", purpose=p))
            return (bool(r.text) and r.usage.image_tokens > 0,
                    f"image_tokens={r.usage.image_tokens} text={(r.text or '')[:120]!r}", r)
        await _check("image_input", caps, image)

        ask = _u("Get the brief for campaign C1 and the delivery rows for scope S9. Call both tools now, "
                 "in parallel. Then summarise the results in one sentence.")
        holder: dict[str, ChatResponse] = {}

        async def parallel():
            r = await c.complete(ChatRequest(messages=[ask], tools=TOOLS, max_output_tokens=1500,
                                             reasoning_effort="low", purpose=p))
            holder["r"] = r
            names = sorted(t.name for t in r.tool_calls)
            ok = names == ["get_brief", "query_delivery"] and all(t.arguments is not None for t in r.tool_calls)
            return ok, f"calls={[(t.name, t.raw_arguments) for t in r.tool_calls]}", r
        await _check("parallel_tool_calls", caps, parallel)

        async def roundtrip():
            r1 = holder.get("r")
            if not r1 or not r1.tool_calls:
                return False, "no tool calls from the previous step", None
            results = []
            for t in r1.tool_calls:
                body = ({"error": "UNKNOWN_SCOPE", "detail": "scope S9 is not in this case"}
                        if t.name == "query_delivery" else {"budget_usd": 1000, "primary": "orders"})
                results.append(Message(role="tool", tool_call_id=t.id, content=[TextPart(text=json.dumps(body))]))
            r = await c.complete(ChatRequest(messages=[ask, Message(role="assistant", tool_calls=r1.tool_calls),
                                                       *results], tools=TOOLS, max_output_tokens=1500,
                                             reasoning_effort="low", purpose=p))
            ok = r.finish_reason == "stop" and bool(r.text) and "S9" in (r.text or "")
            return ok, f"text={(r.text or '')[:160]!r}", r
        await _check("tool_error_round_trip", caps, roundtrip)

        async def schema():
            r = await c.complete(ChatRequest(messages=[_u("Allocate $100 between ad A1 and ad A2 equally.")],
                                             response_schema=PLAN_SCHEMA, max_output_tokens=1500,
                                             reasoning_effort="low", purpose=p))
            j = json.loads(r.text or "null")
            ok = (isinstance(j, dict) and set(j) == {"allocations", "rationale"}
                  and sum(a["amount_usd"] for a in j["allocations"]) == 100)
            return ok, f"json={r.text[:160] if r.text else None!r}", r
        await _check("strict_schema", caps, schema)

        async def trunc():
            r = await c.complete(ChatRequest(messages=[_u("Write a 500-word essay about budgets.")],
                                             max_output_tokens=30, reasoning_effort="low", purpose=p))
            return r.finish_reason == "length", f"finish={r.finish_reason}", r
        await _check("truncation", caps, trunc)

    tot = meter.totals()
    caps["usage_accounting"] = {"ok": tot["calls"] >= 6 and tot["input_tokens"] > 0 and tot["cost_usd"] > 0
                                and tot["reasoning_tokens"] > 0,
                                "detail": f"calls={tot['calls']} input={tot['input_tokens']} cached={tot['cached_input_tokens']} "
                                          f"output={tot['output_tokens']} reasoning={tot['reasoning_tokens']} "
                                          f"image={tot['image_tokens']} cost_usd={tot['cost_usd']:.6f}"}

    if not settings.advisor.enabled:  # off by default: nothing to probe
        return {"ok": all(v["ok"] for v in caps.values()), "provider": settings.primary.provider,
                "model": settings.primary.model, "capabilities": caps, "advisor": "disabled",
                "usage": meter.to_json()}
    from orchestrate.advisor.scaledown import Advisor  # local import: advisor is optional
    adv = Advisor(settings.advisor, meter, transport=transport)
    try:
        t0 = time.perf_counter()
        a = await adv.advise("probe", "Divide the $180 between Boston and Seattle using the completed Boston "
                                      "comparison, then propose a single opening-shot test with a timestamp.", TOOLS)
        dt = round(time.perf_counter() - t0, 2)
    finally:
        await adv.aclose()
    pm = meter.per_model()

    def lat(model: str) -> float:
        return pm.get(f"scaledown/{model}", {}).get("latency_s", dt)
    caps["scaledown_decisions"] = {"ok": bool(a["facets"]), "latency_s": lat("classify-1"),
                                   "detail": f"facets={a['facets']}" if a["facets"] else f"error={a['error']}"}
    caps["scaledown_toolcall"] = {"ok": a["suggested_tool"] is not None, "latency_s": lat("toolcall"),
                                  "detail": f"suggested={a['suggested_tool']}" if a["suggested_tool"] else f"error={a['error']}"}
    return {"ok": all(v["ok"] for v in caps.values()), "provider": settings.primary.provider,
            "model": settings.primary.model, "capabilities": caps, "usage": meter.to_json()}
