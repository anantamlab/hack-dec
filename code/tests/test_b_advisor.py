"""Track B: ScaleDown advisor (mock transport, no network). Fails open on every error."""
from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from orchestrate.advisor.scaledown import FACETS, Advisor
from orchestrate.config import Advisor as AdvisorSettings
from orchestrate.contracts.llm import ToolSpec
from orchestrate.llm.cache import ResponseCache
from orchestrate.llm.usage import UsageMeter

TOOLS = [ToolSpec(name="get_brief", description="brief", parameters={
    "type": "object", "properties": {"campaign_id": {"type": "string"}}, "required": ["campaign_id"]})]
TEXT = "Divide the $180 using the completed Boston comparison, then propose an opening-shot test."


def decisions_reply():
    return {"model": "classify-1", "answers": {k: {"type": "noul", "noul": 0.9 if k == "proposed_test" else 0.1}
                                                for k in FACETS},
            "usage": {"input_tokens": 900, "output_tokens": 11, "cost": 4.5e-05}}


def toolcall_reply(name="get_brief", args='{"campaign_id":"campaign_03"}'):
    return {"choices": [{"finish_reason": "tool_calls", "message": {"role": "assistant", "content": "",
            "tool_calls": [{"id": "c1", "type": "function", "function": {"name": name, "arguments": args}}]}}],
            "usage": {"prompt_tokens": 200, "completion_tokens": 10, "total_tokens": 210}}


def make(handler, cache=None, timeout=1.0, meter=None, **kw):
    s = AdvisorSettings(enabled=True, timeout_s=timeout, **kw)
    return Advisor(s, meter or UsageMeter(), cache, api_key="k", transport=httpx.MockTransport(handler))


def ok_handler(calls):
    def h(req: httpx.Request):
        calls.append((req.url.path, json.loads(req.content), req.headers.get("x-api-key")))
        if req.url.path == "/v1/scaledown":
            return httpx.Response(200, json=decisions_reply())
        return httpx.Response(200, json=toolcall_reply())
    return h


def test_advise_success_and_payloads():
    calls: list = []
    meter = UsageMeter()
    out = asyncio.run(make(ok_handler(calls), meter=meter).advise("case_01", TEXT, TOOLS))
    assert out["error"] is None and out["facets"]["proposed_test"] == 0.9 and set(out["facets"]) == set(FACETS)
    assert out["suggested_tool"] == {"name": "get_brief", "arguments": {"campaign_id": "campaign_03"}}
    dec = [c[1] for c in calls if c[0] == "/v1/scaledown"]
    assert len(dec) == 3 and sum(len(d["questions"]) for d in dec) == len(FACETS)  # batches of 3, in parallel
    assert out["usage"].cost_usd == pytest.approx(3 * 4.5e-05 + 200 * 0.05 / 1e6)
    paths = {c[0]: c[1] for c in calls}
    assert all(d["model"] == "classify-1" and d["state"] == TEXT for d in dec)
    assert all(q["type"] == "noul" for d in dec for q in d["questions"].values())
    assert "case_01" in paths["/v1/chat/completions"]["messages"][0]["content"]
    assert paths["/v1/chat/completions"]["model"] == "toolcall" and "response_format" not in paths["/v1/chat/completions"]
    assert all(c[2] == "k" for c in calls)
    pm = meter.per_model()
    assert pm["scaledown/classify-1"]["calls"] == 3 and pm["scaledown/toolcall"]["input_tokens"] == 200


def test_timeout_fails_open():
    async def slow(req):
        await asyncio.sleep(2)
        return httpx.Response(200, json=decisions_reply())

    class SlowTransport(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            return await slow(request)

    meter = UsageMeter()
    adv = Advisor(AdvisorSettings(enabled=True, timeout_s=0.2), meter, api_key="k", transport=SlowTransport())
    out = asyncio.run(adv.advise("c", TEXT, TOOLS))
    assert out["facets"] == {} and out["suggested_tool"] is None and "timeout" in out["error"]
    assert meter.totals()["errors"] == 4  # 3 decision batches + toolcall


def test_http_500_fails_open():
    out = asyncio.run(make(lambda r: httpx.Response(500, text="boom")).advise("c", TEXT, TOOLS))
    assert out["facets"] == {} and out["suggested_tool"] is None and "500" in out["error"]


def test_malformed_json_fails_open():
    out = asyncio.run(make(lambda r: httpx.Response(200, text="{not json")).advise("c", TEXT, TOOLS))
    assert out["facets"] == {} and out["suggested_tool"] is None and out["error"]


def test_partial_failure_keeps_other_result():
    def h(req):
        if req.url.path == "/v1/scaledown":
            return httpx.Response(200, json=decisions_reply())
        return httpx.Response(503, text="busy")
    out = asyncio.run(make(h).advise("c", TEXT, TOOLS))
    assert out["facets"] and out["suggested_tool"] is None and "503" in out["error"]


def test_one_failed_decision_batch_keeps_others():
    n = [0]

    def h(req):
        if req.url.path == "/v1/scaledown":
            n[0] += 1
            if "shared_cap" in json.loads(req.content)["questions"]:
                return httpx.Response(400, text="bad batch")
            return httpx.Response(200, json=decisions_reply())
        return httpx.Response(200, json=toolcall_reply())
    out = asyncio.run(make(h).advise("c", TEXT, TOOLS))
    assert len(out["facets"]) == len(FACETS) - 3 and "shared_cap" not in out["facets"]
    assert "1/3 batches failed" in out["error"] and out["suggested_tool"]


def test_unknown_tool_name_dropped():
    def h(req):
        if req.url.path == "/v1/scaledown":
            return httpx.Response(200, json=decisions_reply())
        return httpx.Response(200, json=toolcall_reply(name="drop_table"))
    out = asyncio.run(make(h).advise("c", TEXT, TOOLS))
    assert out["suggested_tool"] is None and "unknown tool" in out["error"]


def test_disabled_and_missing_key():
    s = AdvisorSettings(enabled=False)
    out = asyncio.run(Advisor(s, UsageMeter(), api_key="k").advise("c", TEXT, TOOLS))
    assert out["facets"] == {} and out["error"] == "advisor disabled"
    out = asyncio.run(Advisor(AdvisorSettings(enabled=True, api_key_env="NO_SUCH_ENV_X"), UsageMeter()).advise("c", TEXT, TOOLS))
    assert "key missing" in out["error"]


def test_cache_by_payload(tmp_path):
    calls: list = []
    cache = ResponseCache(tmp_path / "c")
    meter = UsageMeter()
    adv = make(ok_handler(calls), cache=cache, meter=meter)
    a = asyncio.run(adv.advise("c", TEXT, TOOLS))
    b = asyncio.run(adv.advise("c", TEXT, TOOLS))
    assert len(calls) == 4 and b["cached"] and b["facets"] == a["facets"] and b["suggested_tool"] == a["suggested_tool"]
    assert meter.totals()["cached_calls"] == 2
    asyncio.run(adv.advise("c", TEXT + " More.", TOOLS))
    assert len(calls) == 8


def test_deadline_keeps_batches_that_answered():
    class Transport(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            if "net_value" in json.loads(request.content)["questions"]:
                await asyncio.sleep(1.0)
            return httpx.Response(200, json=decisions_reply())

    meter = UsageMeter()
    adv = Advisor(AdvisorSettings(enabled=True, timeout_s=5, deadline_s=0.3), meter, api_key="k", transport=Transport())
    out = asyncio.run(adv.advise("c", TEXT, []))
    assert set(out["facets"]) == set(FACETS) - {"net_value"} and "deadline" in out["error"]
    assert out["latency_s"] < 0.9 and meter.totals()["errors"] == 1


def test_cache_by_request_text_without_toolcall(tmp_path):
    calls: list = []
    adv = make(ok_handler(calls), cache=ResponseCache(tmp_path / "c"))
    a = asyncio.run(adv.advise("case_01", TEXT, []))
    b = asyncio.run(adv.advise("case_99", TEXT, []))
    assert len(calls) == 3 and all(c[0] == "/v1/scaledown" for c in calls)
    assert b["cached"] and b["facets"] == a["facets"] and a["suggested_tool"] is None


def test_shown_facets_and_hint_line():
    from orchestrate.advisor.scaledown import FACET_THRESHOLDS, shown_facets
    from orchestrate.agent.loop import _advisor_hints
    assert set(FACET_THRESHOLDS) == set(FACETS) and "allocation_split" not in FACETS
    f = {"creative_element": 0.75, "net_value": 0.7, "proposed_test": 0.6, "allocation_split": 0.99}
    assert shown_facets(f) == {"net_value": 0.7, "proposed_test": 0.6}
    # a failed batch no longer hides the facets that answered
    line = _advisor_hints({"facets": f, "error": "decisions: 1/3 batches failed"})
    assert line.startswith("ADVISORY FACETS") and "net_value 0.70" in line and "creative_element" not in line
    assert _advisor_hints({"facets": {}, "error": "advisor disabled"}) is None and _advisor_hints(None) is None


@pytest.mark.parametrize("enabled", [True, False])
def test_enabled_switch_builds_or_skips_advisor(tmp_path, enabled):
    from orchestrate.config import Settings
    from orchestrate.pipeline import build_services
    s = Settings().model_copy(update={"advisor": AdvisorSettings(enabled=enabled)})
    s = s.model_copy(update={"paths": s.paths.model_copy(update={"runs": str(tmp_path)})})
    _, _, _, advisor, media = build_services(s, tmp_path / "run")
    media.close()
    assert (advisor is not None) is enabled
    if enabled:
        assert advisor.cache is not None and (tmp_path / "advisor_cache").is_dir()


def test_advisor_is_off_by_default_and_in_the_example_config():
    """Owner decision (Phase 5): ScaleDown is off by default; `[advisor] enabled = true` turns it on."""
    import tomllib
    from orchestrate.config import CODE_DIR, Settings
    assert Settings().advisor.enabled is False
    example = tomllib.loads((CODE_DIR / "config.example.toml").read_text(encoding="utf-8"))
    assert example["advisor"]["enabled"] is False
    assert AdvisorSettings(enabled=True).enabled is True
