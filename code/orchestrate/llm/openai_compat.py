"""OpenAI-compatible chat client (primary model: SubQ Savant 1.4) behind `LLMClient`.

- httpx.AsyncClient with connection pooling; per-call time-out from settings.
- Never sends `temperature` (the provider rejects values other than 1).
- One retry loop: 4 attempts, bounded exponential backoff with full jitter, on 429, 5xx,
  time-outs and connection errors only. Other 4xx raise `LLMRequestError` at once.
- A client-side cap on requests in flight (default 12; the provider limit is about 15).
- A per-provider circuit breaker: N consecutive transient failures -> fail fast for a cool-down.
- Usage -> `Usage` incl. cached, reasoning and image tokens; cost from the configured prices
  unless the provider gives a cost.
- Optional `ResponseCache`; cached replies are marked and cost nothing in the meter.
"""
from __future__ import annotations

import asyncio
import json
import os
import random
import time
from typing import Any, Awaitable, Callable

import httpx

from orchestrate.config import Primary
from orchestrate.contracts.llm import (ChatRequest, ChatResponse, ImagePart, Message, ToolCall,
                                       Usage)
from orchestrate.llm.cache import ResponseCache
from orchestrate.llm.usage import UsageMeter

ADAPTER_VERSION = "openai_compat/1"
RETRY_STATUSES = frozenset({408, 429}) | frozenset(range(500, 600))


class LLMError(Exception):
    """Base class for primary-model errors."""


class LLMRequestError(LLMError):
    """The provider rejected the request (4xx other than 408 and 429). Not retried."""

    def __init__(self, status: int, message: str, provider: str = "") -> None:
        super().__init__(f"{provider} HTTP {status}: {message}")
        self.status = status
        self.message = message
        self.provider = provider


class LLMUnavailableError(LLMError):
    """Transient failures exhausted the retries, or the circuit breaker is open."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class _Transient(Exception):
    def __init__(self, message: str, status: int | None = None, retry_after: float | None = None):
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after


class CircuitBreaker:
    """Opens after `threshold` consecutive transient failures; stays open for `cooldown_s`."""

    def __init__(self, threshold: int = 8, cooldown_s: float = 30.0,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.threshold = threshold
        self.cooldown_s = cooldown_s
        self._clock = clock
        self._failures = 0
        self._open_until = 0.0

    def is_open(self) -> bool:
        return self._clock() < self._open_until

    def success(self) -> None:
        self._failures = 0

    def failure(self) -> None:
        self._failures += 1
        if self._failures >= self.threshold:
            self._open_until = self._clock() + self.cooldown_s
            self._failures = 0


_BREAKERS: dict[str, CircuitBreaker] = {}


def breaker_for(key: str) -> CircuitBreaker:
    return _BREAKERS.setdefault(key, CircuitBreaker())


def reset_breakers() -> None:
    _BREAKERS.clear()


# ---------------------------------------------------------------- request mapping

def _text_of(m: Message) -> str:
    return "\n".join(p.text for p in m.content if p.type == "text")


def to_openai_message(m: Message) -> dict[str, Any]:
    if m.role == "tool":
        return {"role": "tool", "tool_call_id": m.tool_call_id or "", "content": _text_of(m)}
    if m.role == "assistant":
        out: dict[str, Any] = {"role": "assistant", "content": _text_of(m) or None}
        if m.tool_calls:
            out["tool_calls"] = [{"id": t.id, "type": "function",
                                  "function": {"name": t.name, "arguments": t.raw_arguments}}
                                 for t in m.tool_calls]
        return out
    if not any(isinstance(p, ImagePart) for p in m.content):
        return {"role": m.role, "content": _text_of(m)}
    parts: list[dict[str, Any]] = []
    for p in m.content:
        if isinstance(p, ImagePart):
            if p.label:
                parts.append({"type": "text", "text": p.label})
            parts.append({"type": "image_url",
                          "image_url": {"url": f"data:{p.media_type};base64,{p.data_b64}"}})
        else:
            parts.append({"type": "text", "text": p.text})
    return {"role": m.role, "content": parts}


def build_body(request: ChatRequest, settings: Primary) -> dict[str, Any]:
    body: dict[str, Any] = {"model": settings.model,
                            "messages": [to_openai_message(m) for m in request.messages],
                            "max_tokens": request.max_output_tokens}
    effort = request.reasoning_effort or settings.reasoning_effort
    if effort:
        body["reasoning_effort"] = effort
    if request.tools:
        body["tools"] = [{"type": "function", "function": {"name": t.name, "description": t.description,
                                                           "parameters": t.parameters}}
                         for t in request.tools]
        tc = request.tool_choice
        body["tool_choice"] = tc if tc in ("auto", "required", "none") else {
            "type": "function", "function": {"name": tc}}
        body["parallel_tool_calls"] = True
    if request.response_schema:
        rs = request.response_schema
        body["response_format"] = {"type": "json_schema", "json_schema": {
            "name": rs.get("name", "answer"), "strict": True, "schema": rs.get("schema", rs)}}
    return body


# ---------------------------------------------------------------- response mapping

def parse_tool_call(raw: dict[str, Any]) -> ToolCall:
    fn = raw.get("function") or {}
    args_raw = fn.get("arguments")
    if isinstance(args_raw, dict):  # some servers return an object
        return ToolCall(id=raw.get("id") or "", name=fn.get("name") or "", arguments=args_raw,
                        raw_arguments=json.dumps(args_raw))
    args_raw = args_raw or ""
    try:
        parsed = json.loads(args_raw) if args_raw.strip() else {}
        if not isinstance(parsed, dict):
            raise ValueError(f"arguments are a JSON {type(parsed).__name__}, not an object")
        return ToolCall(id=raw.get("id") or "", name=fn.get("name") or "", arguments=parsed,
                        raw_arguments=args_raw)
    except ValueError as e:  # json.JSONDecodeError is a ValueError
        return ToolCall(id=raw.get("id") or "", name=fn.get("name") or "", arguments=None,
                        raw_arguments=args_raw, parse_error=str(e)[:200])


def parse_usage(u: dict[str, Any] | None, settings: Primary) -> Usage:
    u = u or {}
    pd = u.get("prompt_tokens_details") or {}
    cd = u.get("completion_tokens_details") or {}
    mm = pd.get("multimodal_tokens") or {}
    inp = int(u.get("prompt_tokens") or 0)
    cached = int(pd.get("cached_tokens") or 0)
    out = int(u.get("completion_tokens") or 0)
    img = int(mm.get("image") or 0) if isinstance(mm, dict) else 0
    cost = u.get("cost")
    if not isinstance(cost, (int, float)):
        cost = ((inp - cached) * settings.price_input_per_m + cached * settings.price_cached_input_per_m
                + out * settings.price_output_per_m) / 1_000_000
    return Usage(input_tokens=inp, output_tokens=out, cached_input_tokens=cached,
                 reasoning_tokens=int(cd.get("reasoning_tokens") or 0), image_tokens=img,
                 cost_usd=round(float(cost), 10))


_FINISH = {"stop": "stop", "tool_calls": "tool_calls", "function_call": "tool_calls",
           "length": "length", "content_filter": "content_filter", "refusal": "refusal"}


def parse_response(j: dict[str, Any], settings: Primary, latency_s: float) -> ChatResponse:
    choices = j.get("choices") or []
    if not choices or not isinstance(choices[0], dict):
        raise _Transient("response has no choices")
    ch = choices[0]
    msg = ch.get("message") or {}
    tool_calls = [parse_tool_call(t) for t in (msg.get("tool_calls") or [])]
    refusal = msg.get("refusal") or None
    finish = _FINISH.get(ch.get("finish_reason") or "", None)
    if refusal:
        finish = "refusal"
    elif finish is None:
        finish = "tool_calls" if tool_calls else ("stop" if msg.get("content") else "error")
    elif finish == "stop" and tool_calls:
        finish = "tool_calls"
    return ChatResponse(text=msg.get("content") or None, tool_calls=tool_calls, finish_reason=finish,
                        refusal=refusal, reasoning=msg.get("reasoning") or msg.get("reasoning_content"),
                        usage=parse_usage(j.get("usage"), settings), latency_s=round(latency_s, 3),
                        model=j.get("model") or settings.model, provider=settings.provider,
                        response_id=j.get("id"))


def _error_message(r: httpx.Response) -> str:
    try:
        j = r.json()
        e = j.get("error", j) if isinstance(j, dict) else j
        return str(e.get("message", e) if isinstance(e, dict) else e)[:500]
    except ValueError:
        return r.text[:500]


def _retry_after(r: httpx.Response) -> float | None:
    v = r.headers.get("retry-after")
    try:
        return float(v) if v is not None else None
    except ValueError:
        return None


# ---------------------------------------------------------------- client

class OpenAICompatClient:
    def __init__(self, settings: Primary, meter: UsageMeter, cache: ResponseCache | None = None, *,
                 api_key: str | None = None, transport: httpx.AsyncBaseTransport | None = None,
                 max_attempts: int = 4, backoff_base_s: float = 1.0, backoff_max_s: float = 20.0,
                 breaker: CircuitBreaker | None = None,
                 sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
                 max_connections: int = 32, max_in_flight: int = 12) -> None:
        self.settings = settings
        self.provider = settings.provider
        self.model = settings.model
        self.meter = meter
        self.cache = cache
        self.max_attempts = max_attempts
        self.backoff_base_s = backoff_base_s
        self.backoff_max_s = backoff_max_s
        self.breaker = breaker or breaker_for(f"{settings.provider}|{settings.base_url}")
        self._sleep = sleep
        self.max_in_flight = max_in_flight
        self._sem: asyncio.Semaphore | None = None
        self._sem_loop: asyncio.AbstractEventLoop | None = None
        key = api_key if api_key is not None else os.environ.get(settings.api_key_env, "")
        self._http = httpx.AsyncClient(
            base_url=settings.base_url.rstrip("/") + "/",
            headers={"Authorization": f"Bearer {key}"} if key else {},
            timeout=httpx.Timeout(settings.timeout_s, connect=min(15.0, settings.timeout_s)),
            limits=httpx.Limits(max_connections=max_connections,
                                max_keepalive_connections=max_connections),
            transport=transport)

    async def aclose(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> "OpenAICompatClient":
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    def cache_settings(self, request: ChatRequest) -> dict[str, Any]:
        return {"provider": self.provider, "adapter": ADAPTER_VERSION,
                "reasoning_effort": request.reasoning_effort or self.settings.reasoning_effort}

    def backoff_s(self, attempt: int, retry_after: float | None = None) -> float:
        cap = min(self.backoff_max_s, self.backoff_base_s * (2 ** attempt))
        d = random.uniform(0, cap)
        if retry_after is not None:
            d = max(d, min(retry_after, self.backoff_max_s))
        return d

    def _in_flight(self) -> asyncio.Semaphore:
        """Client-side cap on requests in flight (INV-12: SubQ returns 429 'Concurrent requests
        limit exceeded' above about 15 per key). One semaphore per event loop."""
        loop = asyncio.get_running_loop()
        if self._sem is None or self._sem_loop is not loop:
            self._sem, self._sem_loop = asyncio.Semaphore(self.max_in_flight), loop
        return self._sem

    async def complete(self, request: ChatRequest, cache_salt: str = "") -> ChatResponse:
        t0 = time.perf_counter()
        key = None
        if self.cache is not None:
            key = self.cache.key(request, self.model, self.cache_settings(request), cache_salt)
            hit = self.cache.get(key)
            if hit is not None:
                dt = time.perf_counter() - t0
                self.meter.record(self.provider, self.model, request.purpose, request.case_id,
                                  hit.usage, dt, cached=True)
                return hit.model_copy(update={"cached": True, "latency_s": round(dt, 3),
                                              "usage": hit.usage.model_copy(update={"cost_usd": 0.0})})
        body = build_body(request, self.settings)
        try:
            resp = await self._send(body, t0)
        except LLMError as e:
            self.meter.record_error(self.provider, self.model, request.purpose, request.case_id,
                                    f"{type(e).__name__}: {e}", time.perf_counter() - t0)
            raise
        self.meter.record(self.provider, self.model, request.purpose, request.case_id,
                          resp.usage, resp.latency_s)
        if key is not None and resp.finish_reason != "error":
            self.cache.put(key, resp)
        return resp

    async def _send(self, body: dict[str, Any], t0: float) -> ChatResponse:
        last: _Transient | None = None
        for attempt in range(self.max_attempts):
            if self.breaker.is_open():
                raise LLMUnavailableError(f"{self.provider}: circuit open after repeated failures",
                                          last.status if last else None)
            try:
                async with self._in_flight():
                    r = await self._http.post("chat/completions", json=body)
                if r.status_code in RETRY_STATUSES:
                    raise _Transient(f"HTTP {r.status_code}: {_error_message(r)}", r.status_code,
                                     _retry_after(r))
                if r.status_code >= 400:
                    raise LLMRequestError(r.status_code, _error_message(r), self.provider)
                try:
                    j = r.json()
                except ValueError as e:
                    raise _Transient(f"invalid JSON body: {e}", r.status_code) from e
                resp = parse_response(j, self.settings, time.perf_counter() - t0)
                self.breaker.success()
                return resp
            except httpx.TimeoutException as e:
                last = _Transient(f"timeout: {type(e).__name__}")
            except httpx.TransportError as e:
                last = _Transient(f"connection error: {type(e).__name__}: {e}"[:300])
            except _Transient as e:
                last = e
            self.breaker.failure()
            if attempt + 1 < self.max_attempts:
                await self._sleep(self.backoff_s(attempt, last.retry_after))
        assert last is not None
        raise LLMUnavailableError(f"{self.provider}: {self.max_attempts} attempts failed; last: {last}",
                                  last.status)
