"""Track B: probe flow offline (mock transport for both providers) and the CLI wiring."""
from __future__ import annotations

import asyncio
import json

import httpx

from orchestrate import commands
from orchestrate.config import Settings
from orchestrate.llm.openai_compat import reset_breakers
from orchestrate.llm.probe import probe
from tests.test_b_advisor import decisions_reply, toolcall_reply

U = {"prompt_tokens": 100, "completion_tokens": 20, "completion_tokens_details": {"reasoning_tokens": 5}}


def _subq(content=None, tool_calls=None, finish="stop", usage=U):
    return {"choices": [{"finish_reason": finish, "message": {"role": "assistant", "content": content,
                                                              "tool_calls": tool_calls}}], "usage": usage}


def handler(req: httpx.Request) -> httpx.Response:
    b = json.loads(req.content)
    if req.url.host == "api.scaledown.ai":
        return httpx.Response(200, json=decisions_reply() if req.url.path == "/v1/scaledown" else toolcall_reply())
    assert "temperature" not in b
    msgs = b["messages"]
    if "response_format" in b:
        return httpx.Response(200, json=_subq('{"allocations": [{"ad_id": "A1", "amount_usd": 50}, '
                                              '{"ad_id": "A2", "amount_usd": 50}], "rationale": "equal"}'))
    if b["max_tokens"] == 30:
        return httpx.Response(200, json=_subq("", finish="length"))
    if b.get("tools") and msgs[-1]["role"] == "tool":
        return httpx.Response(200, json=_subq("C1 has $1000; S9 is unknown."))
    if b.get("tools"):
        return httpx.Response(200, json=_subq(None, [
            {"id": "a", "type": "function", "function": {"name": "get_brief", "arguments": '{"campaign_id":"C1"}'}},
            {"id": "b", "type": "function", "function": {"name": "query_delivery", "arguments": '{"scope_id":"S9"}'}}],
            finish="tool_calls"))
    if isinstance(msgs[0]["content"], list):
        return httpx.Response(200, json=_subq("A parlour.", usage={**U, "prompt_tokens_details": {
            "multimodal_tokens": {"image": 197}}}))
    return httpx.Response(200, json=_subq("OK"))


def test_probe_offline_all_pass(tmp_path, monkeypatch):
    reset_breakers()
    monkeypatch.setenv("SUBQ_API_KEY", "x")
    monkeypatch.setenv("SCALEDOWN_API_KEY", "y")
    img = tmp_path / "i.jpg"
    img.write_bytes(b"\xff\xd8fake")
    on = Settings().model_copy(update={"advisor": Settings().advisor.model_copy(update={"enabled": True})})
    r = asyncio.run(probe(on, image_path=str(img), transport=httpx.MockTransport(handler)))
    assert r["ok"], {k: v["detail"] for k, v in r["capabilities"].items() if not v["ok"]}
    assert set(r["capabilities"]) == {"text", "image_input", "parallel_tool_calls", "tool_error_round_trip",
                                      "strict_schema", "truncation", "usage_accounting",
                                      "scaledown_decisions", "scaledown_toolcall"}
    reset_breakers()
    off = asyncio.run(probe(Settings(), image_path=str(img), transport=httpx.MockTransport(handler)))
    assert off["ok"] and off["advisor"] == "disabled" and not any(k.startswith("scaledown") for k in off["capabilities"])
    text = json.dumps(r)
    assert '"x"' not in text and "Bearer" not in text


def test_probe_reports_failure_without_raising(tmp_path, monkeypatch):
    reset_breakers()
    monkeypatch.setenv("SUBQ_API_KEY", "x")
    monkeypatch.setenv("SCALEDOWN_API_KEY", "y")
    img = tmp_path / "i.jpg"
    img.write_bytes(b"\xff\xd8fake")
    bad = httpx.MockTransport(lambda req: httpx.Response(401, json={"error": {"message": "bad key"}}))
    r = asyncio.run(probe(Settings(), image_path=str(img), transport=bad))
    assert not r["ok"] and "bad key" in r["capabilities"]["text"]["detail"]
    reset_breakers()


def test_resume_unknown_run_returns_error(tmp_path, monkeypatch, capsys):
    import argparse
    monkeypatch.setenv("ORCH_CONFIG", "")
    monkeypatch.setattr(commands, "load_settings", lambda *_: __import__("orchestrate.config", fromlist=["Settings"])
                        .Settings.model_validate({"paths": {"runs": str(tmp_path)}}))
    assert commands.cmd_resume(argparse.Namespace(run_id="nope", config=None)) == 1
    assert "no run nope" in capsys.readouterr().out
