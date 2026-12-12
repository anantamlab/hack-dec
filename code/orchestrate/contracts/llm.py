"""Frozen contract: provider-neutral LLM types (Track B implements adapters behind LLMClient).

Measured provider facts (architecture/investigation/inv_11_provider_probe.json, 2026-12-12):
- SubQ Savant 1.4: OpenAI-compatible at https://api.subq.ai/v1, model `subq-savant-1.4`.
  Tool calls, parallel tool calls, tool error round trip, strict json_schema output, image input
  (data URL), finish_reason `length`, usage incl. cached, reasoning and image tokens.
  A reasoning model: reasoning tokens count as output and can exhaust max_tokens (image probe at
  600 max_tokens returned no text). `temperature` must be 1 (400 otherwise); `seed` untested.
  `reasoning_effort` low|medium accepted. No rate-limit headers.
- ScaleDown: Decisions POST /v1/scaledown (usage with cost), Classify POST /classify (no usage
  object, multi-label), Toolcall POST /v1/chat/completions model `toolcall` (exactly one call).
"""
from __future__ import annotations

from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field


class TextPart(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["text"] = "text"
    text: str


class ImagePart(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["image"] = "image"
    media_type: Literal["image/jpeg", "image/png"] = "image/jpeg"
    data_b64: str
    label: str = ""  # e.g. "ad_13 frame at 3000 ms (displayed 2967-3000 ms)"; adapters put it as a text part before the image


class ToolCall(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    name: str
    arguments: dict[str, Any] | None  # None when the JSON did not parse
    raw_arguments: str
    parse_error: str | None = None


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["system", "user", "assistant", "tool"]
    content: list[TextPart | ImagePart] = Field(default_factory=list)
    tool_calls: list[ToolCall] = Field(default_factory=list)  # assistant only
    tool_call_id: str | None = None  # tool only
    reasoning: str | None = None  # assistant reasoning text if the provider returns it (kept in traces only)


class ToolSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    description: str
    parameters: dict[str, Any]  # JSON schema


class Usage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    input_tokens: int = 0
    output_tokens: int = 0
    cached_input_tokens: int = 0
    reasoning_tokens: int = 0
    image_tokens: int = 0
    cost_usd: float = 0.0  # from provider usage when given, else from the configured price table


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    messages: list[Message]
    tools: list[ToolSpec] = Field(default_factory=list)
    tool_choice: Literal["auto", "required", "none"] | str = "auto"  # a tool name forces that tool
    response_schema: dict[str, Any] | None = None  # strict JSON schema {name, schema}
    max_output_tokens: int = 16000
    reasoning_effort: Literal["low", "medium", "high"] | None = None
    purpose: str = "agent"  # agent | audit | rubric | probe; for usage accounting
    case_id: str | None = None


class ChatResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str | None
    tool_calls: list[ToolCall] = Field(default_factory=list)
    finish_reason: Literal["stop", "tool_calls", "length", "refusal", "content_filter", "error"]
    refusal: str | None = None
    reasoning: str | None = None
    usage: Usage
    latency_s: float
    model: str
    provider: str
    response_id: str | None = None
    cached: bool = False  # served from the local response cache


class LLMClient(Protocol):
    provider: str
    model: str

    async def complete(self, request: ChatRequest) -> ChatResponse: ...
