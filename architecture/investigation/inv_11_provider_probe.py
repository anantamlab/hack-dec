"""Live capability probe of SubQ Savant (primary LLM) and ScaleDown (advisor).

Reads keys only from the environment (SUBQ_API_KEY, SCALEDOWN_API_KEY).
Writes a secret-free JSON report next to this file. Run:
    python -B -X utf8 architecture/investigation/inv_11_provider_probe.py
"""
from __future__ import annotations

import base64
import json
import os
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).with_suffix(".json")
SUBQ = "https://api.subq.ai/v1"
SD = "https://api.scaledown.ai"
MODEL = os.environ.get("PRIMARY_MODEL", "subq-savant-1.4")
IMG = ROOT / "dataset/media/amul/nashik-scooping-parlour-1931441694681199.jpg"

TOOLS = [
    {"type": "function", "function": {"name": "get_brief", "description": "Return the campaign brief for a campaign id.",
     "parameters": {"type": "object", "properties": {"campaign_id": {"type": "string"}}, "required": ["campaign_id"], "additionalProperties": False}}},
    {"type": "function", "function": {"name": "query_delivery", "description": "Return delivery rows for a scope id.",
     "parameters": {"type": "object", "properties": {"scope_id": {"type": "string"}}, "required": ["scope_id"], "additionalProperties": False}}},
]


def subq(client: httpx.Client, body: dict) -> tuple[dict, float]:
    t = time.perf_counter()
    r = client.post(f"{SUBQ}/chat/completions", json={"model": MODEL, **body})
    dt = time.perf_counter() - t
    try:
        j = r.json()
    except Exception:
        j = {"raw": r.text[:500]}
    j["_status"] = r.status_code
    return j, round(dt, 2)


def summarise(j: dict) -> dict:
    if "choices" not in j:
        return {"status": j.get("_status"), "error": str(j)[:400]}
    m = j["choices"][0]["message"]
    return {
        "status": j["_status"],
        "finish_reason": j["choices"][0].get("finish_reason"),
        "content": (m.get("content") or "")[:300],
        "has_reasoning": bool(m.get("reasoning")),
        "tool_calls": [(t["function"]["name"], t["function"]["arguments"]) for t in (m.get("tool_calls") or [])],
        "refusal": m.get("refusal"),
        "usage": j.get("usage"),
    }


def main() -> None:
    rep: dict = {"model": MODEL, "date": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    h = {"Authorization": f"Bearer {os.environ['SUBQ_API_KEY']}"}
    with httpx.Client(headers=h, timeout=180) as c:
        # 1. parallel tool calls
        j, dt = subq(c, {"messages": [{"role": "user", "content": "Get the brief for campaign C1 and the delivery rows for scope S9. Call both tools now, in parallel."}],
                         "tools": TOOLS, "parallel_tool_calls": True, "max_tokens": 600})
        rep["parallel_tools"] = {**summarise(j), "latency_s": dt}
        msg = j["choices"][0]["message"] if "choices" in j else None
        # 2. tool result round trip incl. a tool error
        if msg and msg.get("tool_calls"):
            tool_msgs = []
            for i, tc in enumerate(msg["tool_calls"]):
                content = json.dumps({"error": "UNKNOWN_SCOPE", "detail": "scope S9 not in case"}) if i == 1 else json.dumps({"budget_usd": 1000, "primary": "orders"})
                tool_msgs.append({"role": "tool", "tool_call_id": tc["id"], "content": content})
            j2, dt2 = subq(c, {"messages": [{"role": "user", "content": "Get the brief for campaign C1 and the delivery rows for scope S9. Then summarise in one sentence."},
                                            {"role": "assistant", "content": None, "tool_calls": msg["tool_calls"]}, *tool_msgs],
                               "tools": TOOLS, "max_tokens": 600})
            rep["tool_roundtrip"] = {**summarise(j2), "latency_s": dt2}
        # 3. strict structured output
        schema = {"name": "plan", "strict": True, "schema": {"type": "object", "additionalProperties": False,
                  "properties": {"allocations": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                 "properties": {"ad_id": {"type": "string"}, "amount_usd": {"type": "number"}}, "required": ["ad_id", "amount_usd"]}},
                                 "rationale": {"type": "string"}}, "required": ["allocations", "rationale"]}}
        j, dt = subq(c, {"messages": [{"role": "user", "content": "Allocate $100 between ad A1 and ad A2 equally."}],
                         "response_format": {"type": "json_schema", "json_schema": schema}, "max_tokens": 800})
        s = summarise(j)
        try:
            json.loads(s.get("content") or "x")
            s["valid_json"] = True
        except Exception:
            s["valid_json"] = False
        rep["structured_output"] = {**s, "latency_s": dt}
        # 4. image input
        b64 = base64.b64encode(IMG.read_bytes()).decode()
        j, dt = subq(c, {"messages": [{"role": "user", "content": [
            {"type": "text", "text": "Describe this ad image in two sentences. Quote any visible text exactly."},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}]}], "max_tokens": 600})
        rep["image_input"] = {**summarise(j), "latency_s": dt, "image_bytes": IMG.stat().st_size}
        # 5. truncation
        j, dt = subq(c, {"messages": [{"role": "user", "content": "Write a 500-word essay about budgets."}], "max_tokens": 30})
        rep["truncation"] = {**summarise(j), "latency_s": dt}
        # 6. temperature / seed acceptance
        j, dt = subq(c, {"messages": [{"role": "user", "content": "Say OK."}], "temperature": 0, "seed": 7, "max_tokens": 50})
        rep["temperature_seed"] = {**summarise(j), "latency_s": dt}
        # 7. reasoning effort parameter
        j, dt = subq(c, {"messages": [{"role": "user", "content": "Say OK."}], "reasoning_effort": "low", "max_tokens": 50})
        rep["reasoning_effort"] = {**summarise(j), "latency_s": dt}
        rh = c.get(f"{SUBQ}/models")
        rep["rate_limit_headers"] = {k: v for k, v in rh.headers.items() if "ratelimit" in k.lower() or "retry" in k.lower()}

    sh = {"x-api-key": os.environ["SCALEDOWN_API_KEY"]}
    with httpx.Client(headers=sh, timeout=60) as c:
        t = time.perf_counter()
        r = c.post(f"{SD}/v1/scaledown", json={"model": "classify-1", "state": "Which ad should we fund in Brazil? Also propose an A/B test of the video opening and give the test cost.",
                   "questions": {"needs_test_plan": {"type": "noul", "instructions": "Does the request ask for a proposed A/B test?"},
                                 "focus": {"type": "choice", "instructions": "Main request type", "criteria": {"allocation": "Budget split", "creative": "Creative edit", "comparison": "A/B result"}}}})
        rep["sd_decisions"] = {"status": r.status_code, "latency_s": round(time.perf_counter() - t, 2), "body": r.json() if r.status_code == 200 else r.text[:400]}
        t = time.perf_counter()
        r = c.post(f"{SD}/classify", json={"text": "Propose an A/B test of the video opening and fund the best market.", "multi_label": True, "reasoning": False,
                   "labels": [{"name": "test_plan", "rubric": "Does the text ask for a proposed A/B test?"}, {"name": "media", "rubric": "Does the text concern a video or image creative?"}]})
        rep["sd_classify"] = {"status": r.status_code, "latency_s": round(time.perf_counter() - t, 2), "body": r.json() if r.status_code == 200 else r.text[:400]}
        t = time.perf_counter()
        r = c.post(f"{SD}/v1/chat/completions", json={"model": "toolcall", "messages": [{"role": "user", "content": "Start: get the brief for campaign C1."}], "tools": TOOLS})
        rep["sd_toolcall"] = {"status": r.status_code, "latency_s": round(time.perf_counter() - t, 2), "body": summarise({**r.json(), "_status": r.status_code}) if r.status_code == 200 else r.text[:400]}
    OUT.write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
    print(json.dumps(rep, ensure_ascii=False)[:6000])


if __name__ == "__main__":
    main()
