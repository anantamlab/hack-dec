"""One case: build the case state, run the tool loop with SubQ, keep the accepted row unchanged.

Budgets: max_turns model turns; the last (1 + max_correction_rounds) turns are reserved for submit_plan.
Recovery ladder: (1) a turn with no tool call gets NO_TOOL_MESSAGE; (2) a truncated turn is retried once
with a shorter-answer instruction; (3) a rejected final plan gets correction rounds with the exact violations;
(4) if no plan is accepted, one fresh recovery conversation with the last draft and its violations;
(5) then the case fails and stays resumable. Code never writes a row the model did not submit.
"""
from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..contracts.llm import ChatRequest, ImagePart, Message, TextPart
from ..contracts.plan import OutputRow
from ..tools import CaseState, CaseTools, result_text, tool_specs, with_value_ids
from .dossier import build_dossier
from .prompts import FINAL_TURN_MESSAGE, NO_TOOL_MESSAGE, PROMPT_VERSION, SYSTEM_PROMPT, task_message

TRUNCATED_MESSAGE = ("Your last answer was cut off at the output limit. Think less and act: make the next tool call "
                     "now, with compact arguments.")
LLM_OUTAGE_WAITS_S = (20, 45, 90)  # after the adapter's own 4 attempts; then the case fails and stays resumable
RECOVERY_MESSAGE = ("A previous attempt on this request ended without an accepted plan. Its last draft and the exact "
                    "violations follow. Fix the violations (and only change what they require), then call submit_plan.")


@dataclass
class CaseOutcome:
    case_id: str
    status: str  # accepted | failed
    row: OutputRow | None
    turns: int
    tool_calls: int
    tool_errors: int
    images: int
    submits: int
    corrections: int
    recovered: bool
    reason: str | None
    latency_s: float
    sandbox_digest: str
    prompt_version: str = PROMPT_VERSION
    usage: dict = field(default_factory=dict)
    verdicts: list[dict] = field(default_factory=list)
    obligations: list[dict] = field(default_factory=list)


class Trace:
    """Append-only JSONL trace per case: to a sink (the runner's ctx.trace) or a file. No image bytes."""

    def __init__(self, path: Path | None = None, sink=None):
        self.path, self.sink = path, sink
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)

    def event(self, kind: str, **data: Any) -> None:
        rec = {"kind": kind, **data}
        if self.sink is not None:
            self.sink(rec)
        elif self.path:
            rec["t"] = round(time.time(), 3)
            with self.path.open("a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")


def _msg_for_trace(m: Message) -> dict:
    return {"role": m.role,
            "content": [(p.text if isinstance(p, TextPart) else f"<image {p.label}>") for p in m.content],
            "tool_calls": [{"id": c.id, "name": c.name, "arguments": c.arguments if c.arguments is not None else c.raw_arguments}
                           for c in m.tool_calls],
            "tool_call_id": m.tool_call_id}


def _advisor_hints(adv: dict | None) -> str | None:
    """Facets at or above their per-facet threshold; facets that answered are kept when another batch failed."""
    if not adv:
        return None
    from ..advisor.scaledown import shown_facets
    facets = shown_facets(adv.get("facets"))
    if not facets:
        return None
    return ("ADVISORY FACETS (a small classifier; may be wrong, you decide): "
            + ", ".join(f"{k} {v:.2f}" for k, v in sorted(facets.items(), key=lambda x: -x[1])))


def build_state(sb, settings, media, ledger_cls, register_cls) -> tuple[CaseState, str]:
    from ..calc import metrics as M
    cells = sorted({(d.scope_id, d.ad_id) for d in sb.deliveries if not d.is_peer})
    metrics = {c: M.cell_metrics(sb, c[0], c[1]) for c in cells}
    arm_metrics: dict[str, dict] = {}
    for r in sb.ab_rows:
        arm_metrics.setdefault(r.comparison_id, {}).setdefault(r.arm_id, []).append(r.delivery_id)
    arm_metrics = {cid: {arm: M.pooled_metrics(sb, sorted(set(ds))) for arm, ds in arms.items()}
                   for cid, arms in arm_metrics.items()}
    ledger = ledger_cls()
    metrics = {c: with_value_ids(ledger, m) for c, m in metrics.items()}
    arm_metrics = {cid: {arm: with_value_ids(ledger, m) for arm, m in arms.items()} for cid, arms in arm_metrics.items()}
    st = CaseState(sb=sb, metrics=metrics, ledger=ledger, register=register_cls(sb), media=media,
                   settings=settings, arm_metrics=arm_metrics)
    media_info = {}
    if media is not None:
        for ad in sb.ads:
            try:
                media_info[ad.ad_id] = media.assets(ad) if ad.media else []
            except Exception as e:  # noqa: BLE001  missing file is reported to the model, not fatal
                media_info[ad.ad_id] = [{"path": m.path, "kind": m.kind, "panel": m.panel, "error": str(e)} for m in ad.media]
    text, ids = build_dossier(sb, metrics, None, media_info, arm_metrics)
    ledger.surface(ids, by="dossier")
    return st, text


async def solve_case(sb, *, settings, client, advisor, media, ledger_cls, register_cls,
                     trace_path: Path | None = None, trace_sink=None, meter=None) -> CaseOutcome:
    t0 = time.monotonic()
    case_id = sb.request.case_id
    trace = Trace(trace_path, trace_sink)
    specs = tool_specs()
    adv_tools = specs if getattr(settings.advisor, "toolcall", False) else []
    adv_task = asyncio.create_task(advisor.advise(case_id, sb.request.question, adv_tools)) if advisor is not None else None
    st, dossier = await asyncio.to_thread(build_state, sb, settings, media, ledger_cls, register_cls)
    tools = CaseTools(st)
    adv = None
    if adv_task is not None:
        try:
            adv = await adv_task
        except Exception as e:  # noqa: BLE001  advisory path fails open
            adv = {"error": str(e)}
    trace.event("start", case_id=case_id, prompt_version=PROMPT_VERSION, sandbox_digest=sb.digest,
                advisor={k: (v.model_dump() if hasattr(v, "model_dump") else v) for k, v in (adv or {}).items()})
    hints = _advisor_hints(adv)
    messages = [Message(role="system", content=[TextPart(text=SYSTEM_PROMPT)]),
                Message(role="user", content=[TextPart(text=task_message(dossier, hints))])]
    trace.event("message", **_msg_for_trace(messages[1]))
    ag = settings.agent
    counters = {"turns": 0, "tool_calls": 0, "tool_errors": 0, "submits": 0, "corrections": 0}

    reason = await _run_loop(messages, st, tools, specs, client, settings, trace, counters,
                             max_turns=ag.max_turns, reserved=1 + ag.max_correction_rounds, meter=meter, case_id=case_id)
    recovered = False
    if st.accepted_row is None and reason != "budget_exhausted" and not reason.startswith(("llm_error", "refusal")):
        last = st.verdicts[-1] if st.verdicts else None
        if st.last_draft is not None and last is not None:
            recovered = True
            trace.event("recovery", previous_reason=reason)
            body = (RECOVERY_MESSAGE + "\n\nLAST DRAFT:\n" + st.last_draft.model_dump_json(exclude_none=True)
                    + "\n\nVIOLATIONS:\n" + json.dumps(last["verdict"].get("violations", []), ensure_ascii=False))
            messages = [Message(role="system", content=[TextPart(text=SYSTEM_PROMPT)]),
                        Message(role="user", content=[TextPart(text=task_message(dossier, hints))]),
                        Message(role="user", content=[TextPart(text=body)])]
            reason = await _run_loop(messages, st, tools, specs, client, settings, trace, counters,
                                     max_turns=1 + ag.max_correction_rounds + 1, reserved=1 + ag.max_correction_rounds,
                                     meter=meter, case_id=case_id)
    usage = meter.per_case(case_id) if meter is not None and hasattr(meter, "per_case") else {}
    out = CaseOutcome(case_id=case_id, status="accepted" if st.accepted_row is not None else "failed",
                      row=st.accepted_row, turns=counters["turns"], tool_calls=counters["tool_calls"],
                      tool_errors=counters["tool_errors"], images=st.images_used, submits=counters["submits"],
                      corrections=counters["corrections"], recovered=recovered,
                      reason=None if st.accepted_row is not None else reason,
                      latency_s=round(time.monotonic() - t0, 2), sandbox_digest=sb.digest,
                      usage=usage if isinstance(usage, dict) else json.loads(json.dumps(usage, default=str)),
                      verdicts=st.verdicts,
                      obligations=[r.model_dump(mode="json") for r in st.register.all()])
    trace.event("end", status=out.status, reason=out.reason, turns=out.turns, latency_s=out.latency_s)
    trace.event("ledger", jsonl=st.ledger.to_jsonl())
    return out


def _case_spend(meter, case_id) -> tuple[int, float]:
    if meter is None or not hasattr(meter, "per_case"):
        return 0, 0.0
    u = meter.per_case(case_id)
    if isinstance(u, dict):
        return int(u.get("input_tokens", 0)) + int(u.get("output_tokens", 0)), float(u.get("cost_usd", 0.0))
    return int(getattr(u, "input_tokens", 0)) + int(getattr(u, "output_tokens", 0)), float(getattr(u, "cost_usd", 0.0))


async def _run_loop(messages, st, tools, specs, client, settings, trace, counters, *, max_turns, reserved, meter, case_id) -> str:
    ag, pr = settings.agent, settings.primary
    truncated_retry = False
    final_mode = False
    submits_before = counters["submits"]
    for turn in range(max_turns):
        if st.accepted_row is not None:
            return "accepted"
        tokens, cost = _case_spend(meter, case_id)
        over_soft = tokens >= 0.8 * ag.case_token_cap or cost >= 0.8 * ag.case_cost_cap_usd
        if tokens >= ag.case_token_cap or cost >= ag.case_cost_cap_usd:
            trace.event("budget", tokens=tokens, cost=cost)
            return "budget_exhausted"
        if not final_mode and (turn >= max_turns - reserved or over_soft):
            final_mode = True
            messages.append(Message(role="user", content=[TextPart(text=FINAL_TURN_MESSAGE)]))
            trace.event("message", **_msg_for_trace(messages[-1]))
        # Final mode offers only submit_plan, which forces a submission on every provider; the named
        # tool_choice is sent only where the provider supports it (Muse Ember accepts "auto" only).
        submit_only = [t for t in specs if t.name == "submit_plan"]
        forced = final_mode and not counters.get("no_forced_tool_choice")
        req = ChatRequest(messages=messages, tools=submit_only if final_mode else specs,
                          tool_choice="submit_plan" if forced else "auto",
                          max_output_tokens=pr.max_output_tokens, reasoning_effort=pr.reasoning_effort,
                          purpose="agent", case_id=case_id)
        resp = None
        for wait_s in (*LLM_OUTAGE_WAITS_S, None):
            try:
                resp = await client.complete(req)
                break
            except Exception as e:  # noqa: BLE001  the adapter already retried with short backoff
                if req.tool_choice != "auto" and "tool_choice" in str(e):
                    counters["no_forced_tool_choice"] = 1
                    req = req.model_copy(update={"tool_choice": "auto"})
                    trace.event("llm_capability", note="forced tool_choice unsupported; auto with submit_plan only")
                    try:
                        resp = await client.complete(req)
                        break
                    except Exception as e2:  # noqa: BLE001
                        e = e2
                transient = type(e).__name__ == "LLMUnavailableError"
                trace.event("llm_error", error=f"{type(e).__name__}: {e}", transient=transient, wait_s=wait_s)
                if not transient or wait_s is None:
                    return f"llm_error: {type(e).__name__}"
                await asyncio.sleep(wait_s)  # provider overload (429 concurrency) or outage: same turn again
        counters["turns"] += 1
        am = Message(role="assistant", content=[TextPart(text=resp.text)] if resp.text else [],
                     tool_calls=resp.tool_calls, reasoning=resp.reasoning)
        messages.append(am)
        trace.event("assistant", finish=resp.finish_reason, latency_s=resp.latency_s, usage=resp.usage.model_dump(),
                    cached=resp.cached, reasoning=(resp.reasoning or "")[:4000], **_msg_for_trace(am))
        if not resp.tool_calls:
            if resp.finish_reason == "length" and not truncated_retry:
                truncated_retry = True
                nudge = TRUNCATED_MESSAGE
            elif resp.finish_reason in ("refusal", "content_filter"):
                return f"refusal: {resp.refusal or resp.finish_reason}"
            else:
                nudge = NO_TOOL_MESSAGE
            messages.append(Message(role="user", content=[TextPart(text=nudge)]))
            trace.event("message", **_msg_for_trace(messages[-1]))
            continue
        images: list[ImagePart] = []
        for call in resp.tool_calls:
            counters["tool_calls"] += 1
            if call.name == "submit_plan":
                counters["submits"] += 1
            res, imgs = await tools.call(call.name, call.arguments, call.id)
            if not res.get("ok", False):
                counters["tool_errors"] += 1
            if call.name == "submit_plan" and res.get("ok") and str(res.get("status", "")).startswith("rejected") \
                    and "dry run" not in str(res.get("status")):
                counters["corrections"] += 1
            images += imgs
            tm = Message(role="tool", tool_call_id=call.id, content=[TextPart(text=result_text(res))])
            messages.append(tm)
            trace.event("tool", name=call.name, call_id=call.id, ok=res.get("ok"), result=res)
        if images:
            messages.append(Message(role="user", content=[TextPart(text="Images requested by your inspect_media calls:")] + images))
            trace.event("images", labels=[i.label for i in images])
        if st.accepted_row is not None:
            return "accepted"
        if final_mode and counters["submits"] - submits_before > reserved:
            return "corrections_exhausted"
    if st.accepted_row is not None:
        return "accepted"
    return "turns_exhausted" if counters["submits"] == submits_before else "rejected_final_plan"
