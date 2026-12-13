"""Replay probe (Track C, H3): resample the next submit_plan turn of a recorded trace.

Rebuilds the conversation of one attempt from a trace up to (not including) a chosen assistant
turn, then asks the primary model for that turn N times with the current tool schema (arm A) or
with the comparison keys `finding` and `decision_rule` listed as required (arm B). Counts how often
an analyzed comparison carries `finding` and a proposed one carries `decision_rule`.
Images from inspect_media are replaced by their labels (the probe is about JSON keys).
Usage: python replay_probe.py <config> <trace.jsonl> <attempt> <assistant_event_index> <n> <A|B> [<B schema source: tools|patch>]
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[3] / "code"
sys.path.insert(0, str(CODE))

from orchestrate.agent.prompts import SYSTEM_PROMPT  # noqa: E402
from orchestrate.config import load_settings  # noqa: E402
from orchestrate.contracts.llm import ChatRequest, Message, TextPart, ToolCall  # noqa: E402
from orchestrate.llm.openai_compat import OpenAICompatClient  # noqa: E402
from orchestrate.llm.usage import UsageMeter  # noqa: E402
from orchestrate.tools import result_text, tool_specs  # noqa: E402


def rebuild(trace: Path, attempt: int, upto: int) -> list[Message]:
    msgs = [Message(role="system", content=[TextPart(text=SYSTEM_PROMPT)])]
    for i, line in enumerate(trace.read_text(encoding="utf-8").splitlines()):
        if i >= upto:
            break
        e = json.loads(line)
        if e.get("attempt") != attempt:
            continue
        k = e.get("kind")
        if k == "message":
            msgs.append(Message(role=e["role"], content=[TextPart(text=t) for t in e["content"]]))
        elif k == "assistant":
            calls = [ToolCall(id=c["id"], name=c["name"], arguments=c["arguments"] if isinstance(c["arguments"], dict) else None,
                              raw_arguments=json.dumps(c["arguments"]) if isinstance(c["arguments"], dict) else str(c["arguments"]))
                     for c in e.get("tool_calls") or []]
            msgs.append(Message(role="assistant", content=[TextPart(text=t) for t in e.get("content") or [] if t],
                                tool_calls=calls))
        elif k == "tool":
            msgs.append(Message(role="tool", tool_call_id=e["call_id"], content=[TextPart(text=result_text(e["result"]))]))
        elif k == "images":
            msgs.append(Message(role="user", content=[TextPart(text="Images requested by your inspect_media calls:")]
                                + [TextPart(text=f"<image not replayed: {lb}>") for lb in e.get("labels") or []]))
    return msgs


def patch_required(specs):
    for s in specs:
        if s.name == "submit_plan":
            item = s.parameters["properties"]["plan"]["properties"]["comparisons"]["items"]
            for k in ("finding", "decision_rule"):
                if k not in item["required"]:
                    item["required"].append(k)
    return specs


def keys_ok(args) -> tuple[bool, int]:
    cs = ((args or {}).get("plan") or {}).get("comparisons") or []
    bad = sum(1 for c in cs if isinstance(c, dict) and (
        (c.get("status") == "analyzed" and not c.get("finding")) or (c.get("status") == "proposed" and not c.get("decision_rule"))))
    return bad == 0, len(cs)


async def main():
    cfg, trace, attempt, upto, n, arm = sys.argv[1], Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]), sys.argv[6]
    src = sys.argv[7] if len(sys.argv) > 7 else "patch"
    st = load_settings(cfg)
    meter = UsageMeter()
    client = OpenAICompatClient(st.primary, meter, None)
    msgs = rebuild(trace, attempt, upto)
    specs = tool_specs()
    if arm == "B" and src == "patch":
        specs = patch_required(specs)
    final = any(m.role == "user" and any(isinstance(p, TextPart) and "investigation limit" in p.text for p in m.content) for m in msgs)
    if final:
        specs = [s for s in specs if s.name == "submit_plan"]
    req = ChatRequest(messages=msgs, tools=specs, tool_choice="auto", max_output_tokens=st.primary.max_output_tokens,
                      reasoning_effort=st.primary.reasoning_effort, purpose="probe", case_id=trace.stem)
    sem = asyncio.Semaphore(4)

    async def one(i):
        async with sem:
            try:
                r = await client.complete(req)
            except Exception as e:  # noqa: BLE001
                return {"i": i, "error": type(e).__name__}
            sub = [c for c in r.tool_calls if c.name == "submit_plan"]
            if not sub:
                return {"i": i, "submit": False, "tools": [c.name for c in r.tool_calls]}
            ok, nc = keys_ok(sub[0].arguments)
            return {"i": i, "submit": True, "keys_ok": ok, "n_comparisons": nc}
    res = await asyncio.gather(*(one(i) for i in range(n)))
    subs = [r for r in res if r.get("submit")]
    tot = meter.totals() if hasattr(meter, "totals") else None
    print(json.dumps({"trace": str(trace), "upto": upto, "arm": arm, "n": n, "submits": len(subs),
                      "keys_ok": sum(1 for r in subs if r["keys_ok"]), "final_mode": final,
                      "other": [r for r in res if not r.get("submit")], "usage": str(tot)[:300]}))


if __name__ == "__main__":
    asyncio.run(main())
