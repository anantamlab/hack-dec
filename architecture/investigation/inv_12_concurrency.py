"""INV-12: SubQ concurrency (latency p50/p95, errors) and ScaleDown facet quality on sample requests.

Tiny calls through OpenAICompatClient (no retries, no cache, reasoning_effort low) at concurrency
levels 1, 4, 8, 16, 32: each level sends max(2n, 8) calls through a semaphore of size n; then
level 32 again with the client defaults (in-flight cap 12, 4 attempts). Decisions facets go in batches of 3.
Then the advisor runs on three sample requests. Keys come from the environment (or ORCH_ENV_FILE).
Writes a secret-free JSON next to this file. Run from the repository root:
    ORCH_ENV_FILE=... code/.venv/Scripts/python -X utf8 architecture/investigation/inv_12_concurrency.py
"""
from __future__ import annotations

import asyncio
import csv
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "code"))

from orchestrate.advisor.scaledown import Advisor  # noqa: E402
from orchestrate.config import load_settings  # noqa: E402
from orchestrate.contracts.llm import ChatRequest, Message, TextPart, ToolSpec  # noqa: E402
from orchestrate.llm.openai_compat import CircuitBreaker, OpenAICompatClient  # noqa: E402
from orchestrate.llm.usage import UsageMeter, _pct  # noqa: E402

OUT = Path(__file__).with_suffix(".json")
LEVELS = [1, 4, 8, 16, 32]
SAMPLE_CASES = ["case_01", "case_02", "case_03"]
TOOLS = [  # a small stand-in for the agent catalog (names only matter for the suggestion)
    ToolSpec(name="get_case_brief", description="Return the campaign brief, budget, objective and limits of the case.",
             parameters={"type": "object", "properties": {"case_id": {"type": "string"}}, "required": ["case_id"]}),
    ToolSpec(name="list_deliveries", description="List visible deliveries (ad, market, audience, channel) for the campaign.",
             parameters={"type": "object", "properties": {"campaign_id": {"type": "string"}}, "required": ["campaign_id"]}),
    ToolSpec(name="get_comparisons", description="Return completed A/B comparisons visible at the cutoff.",
             parameters={"type": "object", "properties": {"campaign_id": {"type": "string"}}, "required": ["campaign_id"]}),
    ToolSpec(name="inspect_media", description="Return frames or the image of an ad creative at a timestamp.",
             parameters={"type": "object", "properties": {"ad_id": {"type": "string"}, "t_ms": {"type": "integer"}},
                         "required": ["ad_id"]}),
]


async def level(c: OpenAICompatClient, n: int, tag: str = "") -> dict:
    sem = asyncio.Semaphore(n)
    total = max(2 * n, 8)
    lat: list[float] = []
    errors: list[str] = []
    empty = 0

    async def one(i: int) -> None:
        nonlocal empty
        async with sem:
            t = time.perf_counter()
            try:
                r = await c.complete(ChatRequest(messages=[Message(role="user", content=[TextPart(
                    text=f"Reply with the single word OK. ({i})")])], max_output_tokens=300,
                    reasoning_effort="low", purpose="inv12", case_id=f"L{n}{tag}"))
                lat.append(time.perf_counter() - t)
                empty += not r.text
            except Exception as e:
                errors.append(f"{type(e).__name__}: {e}"[:160])

    t0 = time.perf_counter()
    await asyncio.gather(*(one(i) for i in range(total)))
    wall = time.perf_counter() - t0
    u = c.meter.per_case(f"L{n}{tag}")
    return {"concurrency": n, "client": tag or "raw", "calls": total, "ok": len(lat), "errors": len(errors), "error_samples": errors[:3],
            "empty_text": empty, "p50_s": _pct(lat, 0.5), "p95_s": _pct(lat, 0.95),
            "max_s": round(max(lat), 3) if lat else None, "wall_s": round(wall, 2),
            "calls_per_s": round(len(lat) / wall, 2), "cost_usd": u["cost_usd"],
            "mean_input_tokens": round(u["input_tokens"] / max(1, len(lat)), 1),
            "mean_output_tokens": round(u["output_tokens"] / max(1, len(lat)), 1)}


async def main() -> None:
    s = load_settings()
    meter = UsageMeter()
    rep: dict = {"date": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "model": s.primary.model,
                 "method": "per level: max(2n, 8) calls, semaphore n, no cache, reasoning_effort low, max_tokens 300, "
                           "short prompt. client raw = 1 attempt, no in-flight cap; +defaults = cap 12, 4 attempts",
                 "levels": []}
    async with OpenAICompatClient(s.primary, meter, max_attempts=1, max_in_flight=10_000,
                                  breaker=CircuitBreaker(threshold=10_000)) as c:
        for n in LEVELS:
            rep["levels"].append(await level(c, n))
            print(json.dumps(rep["levels"][-1]))
    # Production defaults: in-flight cap 12, 4 attempts with backoff, shared breaker.
    async with OpenAICompatClient(s.primary, meter) as c:
        rep["levels"].append(await level(c, 32, "+defaults"))
        print(json.dumps(rep["levels"][-1]))
    rows = {r["case_id"]: r for r in csv.DictReader(open(ROOT / "dataset/sample_marketing_requests.csv", encoding="utf-8"))}
    adv = Advisor(s.advisor, meter)
    samples = []
    try:
        for cid in SAMPLE_CASES:
            a = await adv.advise(cid, rows[cid]["question"], TOOLS)
            samples.append({"case_id": cid, "question": rows[cid]["question"], "facets": a["facets"],
                            "suggested_tool": a["suggested_tool"], "latency_s": a["latency_s"],
                            "cost_usd": a["usage"].cost_usd, "error": a["error"]})
    finally:
        await adv.aclose()
    rep["advisor_samples"] = samples
    rep["usage"] = meter.to_json()["per_model"]
    OUT.write_text(json.dumps(rep, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"advisor": [{k: v for k, v in x.items() if k != "question"} for x in samples]}))


if __name__ == "__main__":
    asyncio.run(main())
