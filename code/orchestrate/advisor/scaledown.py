"""ScaleDown advisor: intent facets (Decisions API) and one suggested first tool (Toolcall).

Hints only. The primary model may accept, change or ignore them. Every failure fails open:
`advise` never raises. If one endpoint fails, the result of the other is kept and `error` names
the failure. Answers are cached by the digest of the full submitted payload.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import time
from typing import Any

import httpx

from orchestrate.config import Advisor as AdvisorSettings
from orchestrate.contracts.llm import ToolSpec, Usage
from orchestrate.llm.cache import ResponseCache
from orchestrate.llm.usage import UsageMeter

PROMPT_VERSION = "advisor/1"
PROVIDER = "scaledown"
DECISIONS_MODEL = "classify-1"
TOOLCALL_MODEL = "toolcall"
MAX_TOOLS = 64

# label -> yes/no question (Decisions API `noul`). Labels are stable keys for the agent prompt.
FACETS: dict[str, str] = {
    "allocation_split": "Does the request ask to split or allocate a budget across ads, markets or audiences?",
    "comparison_review": "Does the request ask to use or review a completed A/B comparison or test result?",
    "proposed_test": "Does the request ask to propose or design a new A/B test?",
    "test_cost_timing": "Does the request give prices, costs, durations or timing for a proposed test?",
    "creative_element": "Does the request ask about a creative element such as a video timestamp, opening shot, image, frame or ad copy?",
    "peer_reference": "Does the request name a peer, copied, reference or source delivery whose records must be found?",
    "shared_cap": "Does the request state a spending cap shared by several ads, markets or a group?",
    "block_reservation": "Does the request state an indivisible block, slot or reservation that must be booked whole or not at all?",
    "minimum_evidence": "Does the request state a minimum count of outcomes or evidence before an ad can be funded?",
    "net_value": "Does the request ask for net value, profit or contribution after costs or incentives?",
    "creative_brief": "Does the request ask for a new creative brief or a draft creative idea?",
}

TOOLCALL_INSTRUCTION = ("You plan the first step of a marketing budget investigation. "
                        "Choose the single most useful first tool call for this request.\n\nRequest:\n")


def _digest(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=False).encode("utf-8")).hexdigest()


def decisions_payloads(request_text: str, batch: int = 0) -> list[dict[str, Any]]:
    """One payload per batch of facet questions (batch <= 0: all questions in one call).

    Measured (INV-12): one call with 11 questions took about 8 s; latency grows with the
    number of questions, so batches are sent in parallel.
    """
    keys = list(FACETS)
    n = batch if batch > 0 else len(keys)
    return [{"model": DECISIONS_MODEL, "state": request_text,
             "questions": {k: {"type": "noul", "instructions": FACETS[k]} for k in keys[i:i + n]}}
            for i in range(0, len(keys), n)]


def toolcall_payload(request_text: str, tools: list[ToolSpec], case_id: str | None = None) -> dict[str, Any]:
    head = f"Case id: {case_id}\n" if case_id else ""
    return {"model": TOOLCALL_MODEL,
            "messages": [{"role": "user", "content": TOOLCALL_INSTRUCTION + head + request_text}],
            "tools": [{"type": "function", "function": {"name": t.name, "description": t.description,
                                                        "parameters": t.parameters}}
                      for t in tools[:MAX_TOOLS]]}


def _empty(error: str | None, latency_s: float = 0.0) -> dict[str, Any]:
    return {"facets": {}, "suggested_tool": None, "usage": Usage(), "latency_s": round(latency_s, 3),
            "error": error, "cached": False}


class Advisor:
    def __init__(self, settings: AdvisorSettings, meter: UsageMeter, cache: ResponseCache | None = None,
                 *, api_key: str | None = None, transport: httpx.AsyncBaseTransport | None = None,
                 facet_batch: int = 3) -> None:
        self.settings = settings
        self.facet_batch = facet_batch
        self.meter = meter
        self.cache = cache
        self._key = api_key if api_key is not None else os.environ.get(settings.api_key_env, "")
        self._http = httpx.AsyncClient(base_url=settings.base_url.rstrip("/") + "/",
                                       headers={"x-api-key": self._key} if self._key else {},
                                       timeout=httpx.Timeout(settings.timeout_s), transport=transport)

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        """One retry on 429/5xx/connection errors; no retry on time-out (keeps the bound)."""
        for attempt in range(2):
            try:
                r = await asyncio.wait_for(self._http.post(path, json=body), self.settings.timeout_s)
            except (asyncio.TimeoutError, httpx.TimeoutException):
                raise TimeoutError(f"{path}: timeout after {self.settings.timeout_s} s") from None
            except httpx.TransportError as e:
                if attempt == 0:
                    await asyncio.sleep(0.5)
                    continue
                raise RuntimeError(f"{path}: connection error {type(e).__name__}") from None
            if (r.status_code == 429 or r.status_code >= 500) and attempt == 0:
                await asyncio.sleep(0.5)
                continue
            if r.status_code != 200:
                raise RuntimeError(f"{path}: HTTP {r.status_code}: {r.text[:200]}")
            j = r.json()  # ValueError on malformed JSON
            if not isinstance(j, dict):
                raise ValueError(f"{path}: body is not a JSON object")
            return j
        raise RuntimeError(f"{path}: retries exhausted")  # pragma: no cover

    async def _facets(self, case_id: str | None, text: str, errors: list[str]) -> tuple[dict[str, float], Usage]:
        """Batches in parallel; facets of the batches that answered; raises only if all failed."""
        res = await asyncio.gather(*(self._decide(case_id, p) for p in decisions_payloads(text, self.facet_batch)),
                                   return_exceptions=True)
        ok = [r for r in res if not isinstance(r, BaseException)]
        bad = [r for r in res if isinstance(r, BaseException)]
        if not ok:
            raise bad[0]
        facets: dict[str, float] = {}
        for f, _ in ok:
            facets.update(f)
        usage = Usage(input_tokens=sum(u.input_tokens for _, u in ok), output_tokens=sum(u.output_tokens for _, u in ok),
                      cost_usd=round(sum(u.cost_usd for _, u in ok), 10))
        if bad:
            errors.append(f"decisions: {len(bad)}/{len(res)} batches failed: {bad[0]}"[:300])
        return dict(sorted(facets.items(), key=lambda kv: list(FACETS).index(kv[0]))), usage

    async def _decide(self, case_id: str | None, payload: dict[str, Any]) -> tuple[dict[str, float], Usage]:
        t0 = time.perf_counter()
        try:
            j = await self._post("v1/scaledown", payload)
            answers = j.get("answers") or {}
            facets = {k: round(float(answers[k]["noul"]), 4) for k in payload["questions"]
                      if isinstance(answers.get(k), dict) and isinstance(answers[k].get("noul"), (int, float))}
            if not facets:
                raise ValueError("decisions: no facet answers in reply")
            u = j.get("usage") or {}
            usage = Usage(input_tokens=int(u.get("input_tokens") or 0), output_tokens=int(u.get("output_tokens") or 0),
                          cost_usd=float(u.get("cost") or 0.0))
        except Exception as e:
            self.meter.record_error(PROVIDER, DECISIONS_MODEL, "advisor", case_id, str(e), time.perf_counter() - t0)
            raise
        self.meter.record(PROVIDER, DECISIONS_MODEL, "advisor", case_id, usage, time.perf_counter() - t0)
        return facets, usage

    async def _tool(self, case_id: str | None, text: str, tools: list[ToolSpec]) -> tuple[dict | None, Usage]:
        t0 = time.perf_counter()
        try:
            j = await self._post("v1/chat/completions", toolcall_payload(text, tools, case_id))
            calls = (((j.get("choices") or [{}])[0].get("message") or {}).get("tool_calls")) or []
            u = j.get("usage") or {}
            inp = int(u.get("prompt_tokens") or 0)
            usage = Usage(input_tokens=inp, output_tokens=int(u.get("completion_tokens") or 0),
                          cost_usd=round(inp * self.settings.price_input_per_m / 1_000_000, 10))
            suggestion = None
            if calls:
                fn = calls[0].get("function") or {}
                name = fn.get("name")
                if name not in {t.name for t in tools}:
                    raise ValueError(f"toolcall: unknown tool {name!r}")
                raw = fn.get("arguments") or "{}"
                try:
                    args = raw if isinstance(raw, dict) else json.loads(raw)
                except ValueError:
                    args = None
                suggestion = {"name": name, "arguments": args if isinstance(args, dict) else None}
        except Exception as e:
            self.meter.record_error(PROVIDER, TOOLCALL_MODEL, "advisor", case_id, str(e), time.perf_counter() - t0)
            raise
        self.meter.record(PROVIDER, TOOLCALL_MODEL, "advisor", case_id, usage, time.perf_counter() - t0)
        return suggestion, usage

    async def advise(self, case_id: str, request_text: str, tools: list[ToolSpec]) -> dict[str, Any]:
        t0 = time.perf_counter()
        try:
            if not self.settings.enabled:
                return _empty("advisor disabled")
            if not self._key:
                return _empty(f"advisor key missing (env {self.settings.api_key_env})")
            key = _digest({"v": PROMPT_VERSION, "decisions": decisions_payloads(request_text, self.facet_batch),
                           "toolcall": toolcall_payload(request_text, tools, case_id) if tools else None})
            if self.cache is not None:
                hit = self.cache.get_json(key)
                if hit is not None:
                    for model in (DECISIONS_MODEL, TOOLCALL_MODEL):
                        self.meter.record(PROVIDER, model, "advisor", case_id, Usage(), 0.0, cached=True)
                    return {**hit, "usage": Usage(), "latency_s": round(time.perf_counter() - t0, 3),
                            "cached": True}
            errors: list[str] = []
            jobs = [self._facets(case_id, request_text, errors)]
            if tools:
                jobs.append(self._tool(case_id, request_text, tools))
            res = await asyncio.gather(*jobs, return_exceptions=True)
            errors += [f"{type(r).__name__}: {r}"[:300] for r in res if isinstance(r, BaseException)]
            facets, u1 = res[0] if not isinstance(res[0], BaseException) else ({}, Usage())
            suggestion, u2 = (res[1] if len(res) > 1 and not isinstance(res[1], BaseException) else (None, Usage()))
            usage = Usage(input_tokens=u1.input_tokens + u2.input_tokens,
                          output_tokens=u1.output_tokens + u2.output_tokens,
                          cost_usd=round(u1.cost_usd + u2.cost_usd, 10))
            out = {"facets": facets, "suggested_tool": suggestion, "usage": usage,
                   "latency_s": round(time.perf_counter() - t0, 3),
                   "error": "; ".join(errors) or None, "cached": False}
            if self.cache is not None and not errors:
                self.cache.put_json(key, {"facets": facets, "suggested_tool": suggestion, "error": None})
            return out
        except Exception as e:  # never raise
            return _empty(f"{type(e).__name__}: {e}"[:300], time.perf_counter() - t0)
