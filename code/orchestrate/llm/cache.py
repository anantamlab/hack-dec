"""Local response cache (diskcache, default under runs/cache).

Key = sha256 of canonical JSON of everything that changes the provider's answer: provider, model,
output-relevant settings, messages (images by sha256 of their bytes, with label), tools,
tool_choice, response_schema, max_output_tokens, reasoning_effort, and a caller salt (for
example sandbox digest + prompt version). Purpose, case id and assistant reasoning text are not
part of the key: they do not reach the provider.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import diskcache

from orchestrate.contracts.llm import ChatRequest, ChatResponse, ImagePart

KEY_VERSION = "b1"


def _canon(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _message_key(m) -> dict[str, Any]:
    parts = []
    for p in m.content:
        if isinstance(p, ImagePart):
            parts.append({"type": "image", "media_type": p.media_type, "label": p.label,
                          "sha256": sha256_text(p.data_b64)})
        else:
            parts.append({"type": "text", "text": p.text})
    return {"role": m.role, "content": parts, "tool_call_id": m.tool_call_id,
            "tool_calls": [{"id": t.id, "name": t.name, "raw_arguments": t.raw_arguments}
                           for t in m.tool_calls]}


def request_key(request: ChatRequest, model: str, settings: dict[str, Any] | None = None,
                salt: str = "") -> str:
    payload = {
        "v": KEY_VERSION,
        "model": model,
        "settings": settings or {},
        "messages": [_message_key(m) for m in request.messages],
        "tools": [t.model_dump() for t in request.tools],
        "tool_choice": request.tool_choice,
        "response_schema": request.response_schema,
        "max_output_tokens": request.max_output_tokens,
        "reasoning_effort": request.reasoning_effort,
        "salt": salt,
    }
    return sha256_text(_canon(payload))


class ResponseCache:
    def __init__(self, directory: str | Path) -> None:
        Path(directory).mkdir(parents=True, exist_ok=True)
        self._c = diskcache.Cache(str(directory))

    def key(self, request: ChatRequest, model: str, settings: dict[str, Any] | None = None,
            salt: str = "") -> str:
        return request_key(request, model, settings, salt)

    def get(self, key: str) -> ChatResponse | None:
        raw = self._c.get("r:" + key)
        return ChatResponse.model_validate_json(raw) if raw is not None else None

    def put(self, key: str, response: ChatResponse) -> None:
        self._c.set("r:" + key, response.model_dump_json())

    # Generic JSON entries (advisor answers).
    def get_json(self, key: str) -> Any | None:
        raw = self._c.get("j:" + key)
        return json.loads(raw) if raw is not None else None

    def put_json(self, key: str, value: Any) -> None:
        self._c.set("j:" + key, _canon(value))

    def __len__(self) -> int:
        return len(self._c)

    def close(self) -> None:
        self._c.close()
