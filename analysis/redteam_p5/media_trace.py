"""Check played intervals, opening-shot coverage and explicit segment timestamp claims."""
from collections import Counter
import json
from pathlib import Path

from evidence import DATA, TIMESTAMP, approved_runs, read_json, trace_events
from live import FIXTURES, ROOT, request_subset, safe_requests
from orchestrate.gateway import Dataset


def intersects(frame, start, end):
    return frame["displayed_from_ms"] < end and frame["displayed_to_ms"] > start


def media_calls(sb, events, gt, counts):
    args = {(e.get("attempt", 1), c["id"]): c["arguments"] for e in events if e.get("kind") == "assistant"
            for c in e.get("tool_calls", []) if c["name"] == "inspect_media"}
    for e in events:
        if e.get("kind") != "tool" or e.get("name") != "inspect_media" or not e.get("ok"):
            continue
        a = args.get((e.get("attempt", 1), e["call_id"]))
        if not isinstance(a, dict):
            continue
        frames = [f for f in e["result"]["frames"] if "displayed_from_ms" in f]
        if not frames:
            continue
        mode = a.get("mode", "overview")
        window = e["result"].get("played_window_ms")
        if mode == "played_window" and window:
            counts["played_calls"] += 1
            segments = [g for g in sb.segments if g.delivery_id == a.get("delivery_id")]
            wrong = any(d.delivery_id == a.get("delivery_id") and d.ad_id != a["ad_id"] for d in sb.deliveries)
            counts["played_wrong_ad"] += wrong
            bad = [f["displayed_from_ms"] for f in frames if not any(intersects(f, g.start_ms, g.end_ms) for g in segments)]
            if bad:
                counts["played_calls_with_outside_frame"] += 1
                yield ("frame", e["call_id"], a["ad_id"], a["delivery_id"], bad)
        if mode == "overview" or mode == "played_window" and not window:
            ad = next((a1 for a1 in sb.ads if a1.ad_id == a["ad_id"]), None)
            ref = next((m for m in ad.media if m.panel == a.get("panel", 0)), None) if ad else None
            if ref is None or ref.path not in gt:
                continue
            start, end = gt[ref.path]["shots"][0]
            counts["overview_calls_with_shot_gt"] += 1
            if not any(intersects(f, start, end) for f in frames):
                counts["overview_missed_opening"] += 1


def timestamp_claims(sb, rec, counts):
    if not rec.get("row"):
        return
    row = rec["row"]
    segments = {s.segment_report_id: s for s in sb.segments}
    deliveries = {d.delivery_id: d for d in sb.deliveries}
    cited = {e["source_id"] for e in json.loads(row["evidence_refs_json"])}
    for item in json.loads(row["creative_recommendations_json"]):
        matches = TIMESTAMP.findall(item.get("reference") or "")
        if not matches:
            continue
        counts["timestamp_recommendations"] += 1
        cited_for_item = cited | set(item.get("source_ids", [])) | {item.get("source_id")}
        related = [s for sid, s in segments.items() if sid in cited_for_item
                   and deliveries[s.delivery_id].ad_id == item.get("ad_variant_id")]
        if not related:
            counts["timestamp_without_same_ad_segment"] += 1
            continue
        counts["timestamp_with_same_ad_segment"] += 1
        for minute, second, frac in matches:
            t = (int(minute) * 60 + int(second)) * 1000 + int(frac.ljust(3, "0") or 0)
            counts["cited_endpoints"] += 1
            seconds_slack = 0 if frac else 999
            def covered(items):
                return any(s.start_ms <= t + seconds_slack and t <= s.end_ms for s in items)
            if covered(related):
                continue
            counts["timestamp_endpoints_outside_cited_segments"] += 1
            source_deliveries = {s.delivery_id for s in related}
            if not covered(s for s in segments.values() if s.delivery_id in source_deliveries):
                counts["timestamp_endpoints_outside_cited_deliveries"] += 1
            if not covered(s for s in segments.values() if deliveries[s.delivery_id].ad_id == item.get("ad_variant_id")):
                counts["timestamp_endpoints_outside_all_same_ad_deliveries"] += 1
                yield ("timestamp", item.get("ad_variant_id"), t, [[s.start_ms, s.end_ms] for s in related])


def main():
    allow = {cid for _, rows in safe_requests().values() for cid in rows}
    FIXTURES.mkdir(parents=True, exist_ok=True)
    req = FIXTURES / "media-allowed.csv"
    request_subset(req, sorted(allow))
    ds = Dataset(DATA)
    sbs = {r.case_id: ds.sandbox(r) for r in ds.requests(req)}
    gt = read_json(ROOT / "analysis/autoresearch/phase45/scenedetect/gt_shots.json")
    stats = Counter()
    findings = []
    for run in approved_runs():
        if not (run / "run.json").is_file() or "annotation-" in run.name:
            continue
        d = read_json(run / "run.json")
        if not d.get("ended_at") or not set(d["case_ids"]) <= allow:
            continue
        for cid in d["case_ids"]:
            p = run / "traces" / f"{cid}.jsonl"
            if not p.is_file():
                continue
            sb = sbs[cid]
            rec = read_json(run / "cases" / f"{cid}.json")
            stats["traces"] += 1
            errors = list(media_calls(sb, trace_events(p), gt, stats)) + list(timestamp_claims(sb, rec, stats))
            findings.extend((run.name, cid, *e) for e in errors)
    out = {"stats": stats, "examples": findings[:20]}
    (Path(__file__).parent / "media_trace.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"stats": stats, "examples": findings[:3]}))


if __name__ == "__main__":
    main()
