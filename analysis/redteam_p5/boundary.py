"""Probe verifier, media, runner and model error boundaries with offline fixtures."""
import asyncio
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from PIL import Image

from evidence import DATA, clone, read_json
from live import FIXTURES, RUNS
from orchestrate.agent import loop
from orchestrate.advisor.scaledown import Advisor
from orchestrate.config import Settings
from orchestrate.contracts.llm import ChatResponse, ToolCall, Usage
from orchestrate.contracts.obligations import Deliverable, PlacementRequirement, Span
from orchestrate.contracts.plan import OutputRow
from orchestrate.contracts.sandbox import SegmentRow
from orchestrate.gateway import Dataset
from orchestrate.ledger import Ledger
from orchestrate.llm.cache import ResponseCache
from orchestrate.llm.openai_compat import LLMRequestError, LLMUnavailableError
from orchestrate.llm.usage import UsageMeter
from orchestrate.media import MediaService
from orchestrate.obligations import Register
from orchestrate.pipeline import config_digest
from orchestrate.runner import CaseResult, _resumable_ok, collect_rows, run_cases
from orchestrate.solver import solve
from orchestrate.tools import CaseTools
from tests.test_a_solver import make_sb
from tests.test_d_verify import Case, set_amount


SYNTHETIC = ("case_910001", "case_910002")


async def runner_child(stage, folder):
    async def one(ctx):
        if stage == "kill" and ctx.case_id == SYNTHETIC[1]:
            ctx.checkpoint({"probe": "mid-case"})
            print("CHECKPOINTED", flush=True)
            await asyncio.Event().wait()
        digest = "fresh" if stage == "stale" and ctx.case_id == SYNTHETIC[1] else "base"
        row = OutputRow(case_id=ctx.case_id, allocations_json="[]", unallocated_budget_usd="0",
                        decision_metrics_json="[]", creative_recommendations_json="[]", comparisons_json="[]",
                        evidence_refs_json="[]", rationale="Synthetic runner probe.")
        return CaseResult(case_id=ctx.case_id, status="accepted", config_digest="config", sandbox_digest=digest, row=row)

    ids = list(reversed(SYNTHETIC)) if stage == "reverse" else list(SYNTHETIC)
    outcome = await run_cases(ids, one, folder, 1, 30, config_digest="config",
                              sandbox_digest=lambda cid: "fresh" if stage in {"stale", "reverse"} and cid == SYNTHETIC[1] else "base")
    print(json.dumps({"skipped": outcome.skipped, "order": [r.case_id for r in collect_rows(folder, ids)]}))


def runner_probe(folder):
    executable = [sys.executable, __file__]
    proc = subprocess.Popen([*executable, "kill", str(folder)], text=True, stdout=subprocess.PIPE)
    try:
        assert proc.stdout.readline().strip() == "CHECKPOINTED"
    finally:
        proc.kill()
        proc.wait(timeout=5)
    records = folder / "cases"
    before = [read_json(records / f"{cid}.json")["status"] for cid in SYNTHETIC]
    outcomes = {}
    for stage in ("resume", "stale", "reverse"):
        out = subprocess.check_output([*executable, stage, str(folder)], text=True, timeout=20)
        outcomes[stage] = json.loads(out)
        outcomes[stage]["attempts"] = [read_json(records / f"{cid}.json")["attempts"] for cid in SYNTHETIC]
    assert before == ["accepted", "running"]
    assert outcomes["resume"]["attempts"] == [1, 2]
    assert outcomes["stale"]["attempts"] == [1, 3]
    assert outcomes["reverse"]["order"] == list(reversed(SYNTHETIC))
    assert len(outcomes["reverse"]["skipped"]) == 2
    return {"before": before, **outcomes}


def stale_media(sb, root, path):
    fixture = FIXTURES / "changed-media"
    fixture.mkdir(parents=True, exist_ok=True)
    for db in root.glob("*.sqlite"):
        (fixture / db.name).write_bytes(db.read_bytes())
    brief = fixture / sb.brief.path
    brief.parent.mkdir(parents=True, exist_ok=True)
    brief.write_text(sb.brief.text, encoding="utf-8")
    asset = fixture / path
    asset.parent.mkdir(parents=True, exist_ok=True)
    settings = Settings()
    d = config_digest(settings)
    with MediaService(fixture, RUNS / "rt-boundary" / "stale-media") as media:
        Image.new("RGB", (32, 32), "black").save(asset)
        old_pixels = hashlib.sha256(media.image(path)).hexdigest()
        old = Dataset(fixture).sandbox(sb.request)
        Image.new("RGB", (33, 32), "white").save(asset)
        new_pixels = hashlib.sha256(media.image(path)).hexdigest()
        new = Dataset(fixture).sandbox(sb.request)
    ck = {"status": "accepted", "row": {"case_id": sb.request.case_id}, "config_digest": d,
          "sandbox_digest": old.digest}
    return {"pixels_changed": old_pixels != new_pixels, "sandbox_digest_changed": old.digest != new.digest,
            "old_row_reused": _resumable_ok(ck, d, lambda _: new.digest, sb.request.case_id)}


async def media_probe(sb, cache):
    videos = [a for a in sb.ads if not a.is_peer and any(m.kind == "video" for m in a.media)]
    video = videos[0]
    path = next(m.path for m in video.media if m.kind == "video")
    d = next(d for d in sb.deliveries if d.ad_id == video.ad_id)
    other = next(d2 for d2 in sb.deliveries if d2.ad_id != video.ad_id)
    spans = [(1000, 1200), (3500, 3700)]
    segments = [SegmentRow(segment_report_id=f"video-segment_99000{i}", delivery_id=did, start_ms=a, end_ms=b,
                           playbacks_at_start=100, playbacks_at_end=90, cta_clicks=0, reported_on=sb.request.as_of)
                for i, (did, (a, b)) in enumerate((did, window) for did in (d.delivery_id, other.delivery_id) for window in spans)]
    probe = clone(sb, segments=segments)
    with MediaService(DATA, cache) as service:
        state, _ = loop.build_state(probe, Settings(), service, Ledger, Register)
        tools = CaseTools(state)
        response, _ = await tools.call("inspect_media", {"ad_id": video.ad_id, "delivery_id": d.delivery_id,
                                                        "mode": "played_window"}, "disjoint")
        wrong, _ = await tools.call("inspect_media", {"ad_id": video.ad_id, "delivery_id": other.delivery_id,
                                                     "mode": "played_window"}, "wrong-delivery")
        outside, _ = await tools.call("inspect_media", {"ad_id": video.ad_id, "delivery_id": d.delivery_id,
                                                       "mode": "times", "times_ms": [0]}, "outside")
        overview = service.sample(path, None, 8)
        a = service.frame_at(path, 0)
    frames = response["frames"]
    gap = [f["displayed_from_ms"] for f in frames if not any(
        f["displayed_from_ms"] < end and f["displayed_to_ms"] > start for start, end in spans)]
    return {"ad": video.ad_id, "delivery": d.delivery_id, "other_delivery": other.delivery_id,
            "first_frame_ms": a["pts_ms"], "overview_first_ms": overview[0]["pts_ms"],
            "gap_frames": gap, "frames": len(frames), "wrong_delivery_ok": wrong.get("ok"),
            "outside_times_ok": outside.get("ok"), "window": response["played_window_ms"]}


async def verifier_probe():
    c = Case("case_16")
    amounts = {(a.scope_id, a.ad_variant_id): a.allocation_usd for a in c.plan.allocations}
    alt = set_amount(set_amount(c.plan, "scope_93", "ad_69", amounts[("scope_93", "ad_69")] - 5),
                     "scope_93", "ad_70", amounts[("scope_93", "ad_70")] + 5)
    before = alt.model_dump_json()
    accepted = c.run(alt).accepted
    assert accepted and before == alt.model_dump_json()
    c = Case("case_01")
    spans = [Span(source="request.question", text=c.sb.request.sentences[0][:20])]
    ro = c.reg.add([Deliverable(kind="timestamp_citation", description="Cite the video timing", spans=spans)])[0]
    rec = c.plan.creative_recommendations[0].model_copy(update={"reference": "99:59"})
    shifted = c.plan.model_copy(update={"creative_recommendations": [rec]})
    stamp = c.run(shifted)
    st, _ = loop.build_state(c.sb, Settings(), None, Ledger, Register)
    cell = next(a for a in c.plan.allocations)
    obj = PlacementRequirement(cells=[{"scope_id": cell.scope_id, "ad_id": cell.ad_variant_id}],
                               requirement="Synthetic placement requirement", spans=spans)
    st.register.add([obj])
    tools = CaseTools(st)
    no_evidence, _ = await tools.call("record_judgments", {"judgments": [{"kind": "creative_compliance",
        "subject": f"{cell.scope_id}|{cell.ad_variant_id}", "verdict": "compliant", "evidence_refs": ["M99999"]}]}, "judgment")
    st.ledger.surface(c.ledger().surfaced(), by="worked case")
    from orchestrate.verify import verify
    v = verify(c.sb, c.plan, st.register, st.ledger, c.m)
    return {"alternative_unchanged": accepted, "timestamp_obligation": ro.status,
            "timestamp_accepted": stamp.accepted, "timestamp_violations": [x.code for x in stamp.violations],
            "absent_media_observation": not st.ledger.has("M99999"),
            "unobserved_judgment": no_evidence["results"][0]["status"], "unobserved_accepted": v.accepted,
            "unobserved_violations": [x.code for x in v.violations], "placement_obligation_count": len(st.register.binding())}


async def cache_probe(sandboxes, cache):
    class MockAdvisor(Advisor):
        calls = 0

        async def _facets(self, case_id, text, errors):
            self.calls += 1
            return {"media": float(text == "inspect video")}, Usage()

    settings = Settings().advisor
    adv = MockAdvisor(settings, UsageMeter(), ResponseCache(cache / "advisor"), api_key="synthetic")
    q = {"case_01": "inspect video", "case_02": "inspect copy"}
    try:
        cold = {k: await adv.advise(k, v, []) for k, v in q.items()}
        warm = {k: await adv.advise(k, v, []) for k, v in reversed(list(q.items()))}
        assert all(x["cached"] for x in warm.values()) and adv.calls == 2
        assert {k: c["facets"] for k, c in cold.items()} == {k: c["facets"] for k, c in warm.items()}
    finally:
        await adv.aclose()
    paths = sorted({m.path for sb in sandboxes for a in sb.ads for m in a.media if m.kind == "video"})[:2]
    with MediaService(DATA, cache / "media") as service:
        first = {p: [hashlib.sha256(f["jpeg"]).hexdigest() for f in service.sample(p, None, 4)] for p in paths}
    with MediaService(DATA, cache / "media") as service:
        second = {p: [hashlib.sha256(f["jpeg"]).hexdigest() for f in service.sample(p, None, 4)] for p in reversed(paths)}
    assert first == second and len(first) == 2
    return {"media_assets": len(first), "advisor_network_calls": adv.calls, "warm_advisor_hits": len(warm)}


async def provider_probe(sb):
    class MockClient:
        count = 0

        async def complete(self, request):
            self.count += 1
            if self.count == 1:
                call = ToolCall(id="bad", name="get_evidence", arguments=None, raw_arguments="{")
                return ChatResponse(text=None, tool_calls=[call], finish_reason="tool_calls", usage=Usage(),
                                    latency_s=0.0, model="mock", provider="mock")
            if self.count == 2:
                raise LLMUnavailableError("synthetic provider timeout", None)
            raise LLMRequestError(400, "synthetic provider client error", "mock")

    prev = loop.LLM_OUTAGE_WAITS_S
    loop.LLM_OUTAGE_WAITS_S = (0,)
    client = MockClient()
    events = []
    try:
        res = await loop.solve_case(sb, settings=Settings(), client=client, advisor=None, media=None,
                                    ledger_cls=Ledger, register_cls=Register, trace_sink=events.append)
    finally:
        loop.LLM_OUTAGE_WAITS_S = prev
    assert res.status == "failed" and res.row is None
    errors = [e["result"]["error"]["code"] for e in events if e.get("kind") == "tool" and not e.get("ok")]
    return {"calls": client.count, "tool_errors": errors, "status": res.status, "reason": res.reason,
            "retry_same_turn": client.count == 3, "row_written": res.row is not None}


def empty_ties():
    fits = [("s1", "a1", 10, 5, 0, 10), ("s0", "a0", 10, 5, 0, 10)]
    out = []
    for cells, budget, elig in [(fits, 0, {}), (fits, 10, {"s0": False, "s1": False}),
                                (fits, 10, {}), (list(reversed(fits)), 10, {})]:
        sb = make_sb(cells, budget=budget, eligible=elig)
        r = solve(sb, {}, [], "max_projected_outcomes", Decimal(budget))
        out.append((r["status"], str(r["total_usd"]), [a["ad_id"] for a in r["allocations"]]))
    assert out == [("optimal", "0", []), ("optimal", "0", []), ("optimal", "10", ["a0"]), ("optimal", "10", ["a0"])]
    return out


async def main():
    assert not os.environ.get("AUDIT_SEALED_DIR")
    base = RUNS / "rt-boundary"
    base.mkdir(parents=True, exist_ok=True)
    ds = Dataset(DATA)
    reqs = {q.case_id: q for q in ds.requests(DATA / "sample_marketing_requests.csv")}
    sb = ds.sandbox(reqs["case_01"])
    photo = next(m.path for a in sb.ads for m in a.media if m.kind == "image")
    attempt = Path(tempfile.mkdtemp(prefix="probe-", dir=base))
    out = {"runner": runner_probe(attempt / "runner"), "stale_media": stale_media(sb, DATA, photo),
           "media": await media_probe(sb, attempt / "media-probe"), "verify": await verifier_probe(),
           "cache": await cache_probe([sb, ds.sandbox(reqs["case_05"])], attempt / "cache"),
           "provider": await provider_probe(sb), "empty_ties": empty_ties()}
    (Path(__file__).parent / "boundary.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out))


if __name__ == "__main__":
    if len(sys.argv) > 1:
        asyncio.run(runner_child(sys.argv[1], Path(sys.argv[2])))
    else:
        asyncio.run(main())
