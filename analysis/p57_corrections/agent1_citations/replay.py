"""Phase 5.7 agent 1 (review HIGH-1): re-assemble every accepted draft of p5f-1-d / p5f-2-d offline.

usage: python replay.py <code_dir> <out.json> <media_cache_copy_dir>
No model calls. For each dev case: fresh sandbox, the attempt's register_obligations calls in order, the
attempt's recorded ledger, then submit_plan (not a dry run) on the accepted plan with the code of <code_dir>;
the row it assembles is compared with the recorded output.csv row. Holdout cases are skipped by id; sealed
labels are never read. Also measures creative references (69-case classification, quotes, timestamps).
The media cache argument must be a copy: runs/ is read-only for this script.
"""
import asyncio
import csv
import json
import re
import sys
from pathlib import Path

CODE = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(CODE))
MAIN = Path("C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26")
DATA = MAIN / "dataset"
RUNS = ["p5f-1-d", "p5f-2-d"]
COLS = ["case_id", "allocations_json", "unallocated_budget_usd", "decision_metrics_json",
        "creative_recommendations_json", "comparisons_json", "evidence_refs_json", "rationale"]
CREATIVE_KINDS = ("ad_", "delivery_", "video-segment_")

from orchestrate.agent.loop import build_state  # noqa: E402
from orchestrate.config import Settings  # noqa: E402
from orchestrate.contracts.metrics import DerivedValue  # noqa: E402
from orchestrate.contracts.obligations import Judgment  # noqa: E402
from orchestrate.gateway import Dataset  # noqa: E402
from orchestrate.ledger import Ledger  # noqa: E402
from orchestrate.media import MediaService  # noqa: E402
from orchestrate.obligations import Register  # noqa: E402
from orchestrate.tools import CaseTools  # noqa: E402

csv.field_size_limit(10**9)
QUOTE_RE = re.compile(r"[\"\u201c\u201d]([^\"\u201c\u201d]{3,})[\"\u201c\u201d]|'([^']{6,})'")


def ledger_from(jsonl):
    lg = Ledger()
    for row in map(json.loads, jsonl.splitlines()):
        k = row["kind"]
        if k == "surface":
            lg.surface(row["source_ids"], by=row["by"])
        elif k == "value":
            lg.add_value(DerivedValue.model_validate(row["value"]))
        elif k == "observation":
            lg.add_observation(row["observation"])
        elif k == "judgment":
            lg.add_judgment(Judgment.model_validate(row["judgment"]))
    return lg


def accepted_call(events):
    """Last non-dry-run submit_plan call whose tool result is accepted."""
    calls = {c["id"]: (e, c) for e in events if e.get("kind") == "assistant" for c in e.get("tool_calls", [])}
    acc = [e for e in events if e.get("kind") == "tool" and e.get("name") == "submit_plan"
           and str((e.get("result") or {}).get("status", "")).startswith("accepted")
           and not (calls.get(e.get("call_id"), (None, {}))[1].get("arguments") or {}).get("dry_run")]
    return (acc[-1], calls) if acc else (None, calls)


def _norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[\u2018\u2019]", "'", s or "")).strip().lower().rstrip(".!?")


async def replay(sb, events, media):
    last, calls = accepted_call(events)
    if last is None:
        return None
    att = last.get("attempt", 1)
    ev = [e for e in events if e.get("attempt", 1) == att]
    ledgers = [e for e in ev if e.get("kind") == "ledger"]
    st, _ = build_state(sb, Settings(), media, Ledger, Register)
    tools = CaseTools(st)
    for e in ev:
        if e is last:
            break
        if e.get("kind") == "tool" and e.get("name") == "register_obligations":
            c = calls.get(e.get("call_id"))
            if c:
                await tools.call("register_obligations", c[1]["arguments"], c[1]["id"])
    st.ledger = ledger_from(ledgers[-1]["jsonl"])
    plan = calls[last["call_id"]][1]["arguments"]["plan"]
    res, _ = await tools.call("submit_plan", {"plan": plan, "dry_run": False}, "replay")
    return st, plan, res


def creative_measure(sb, plan, old_row, new_row):
    """Per case: 69-case class and objective reference checks."""
    ads = {a.ad_id: a for a in sb.ads}
    dels = {d.delivery_id: d for d in sb.deliveries}
    segs = {g.segment_report_id: g for g in sb.segments}
    recs = plan.get("creative_recommendations") or []
    old_refs = [r["source_id"] for r in json.loads(old_row["evidence_refs_json"])]
    new_refs = [r["source_id"] for r in json.loads(new_row["evidence_refs_json"])]
    out = {"has_reference": any(r.get("reference") for r in recs)}
    out["old_creative_ref"] = any(s.startswith(CREATIVE_KINDS) for s in old_refs)
    out["new_creative_ref"] = any(s.startswith(CREATIVE_KINDS) for s in new_refs)
    out["other_kinds"] = sorted({s.split("_")[0] for r in recs if r.get("reference") for s in r.get("source_ids") or []}
                                | {s.split("_")[0] for s in old_refs})
    quotes = []
    for r in recs:
        ref = r.get("reference") or ""
        cand = {r.get("ad_variant_id")} - {None}
        for s in r.get("source_ids") or []:
            if s in segs and segs[s].delivery_id in dels:
                cand.add(dels[segs[s].delivery_id].ad_id)
            elif s in dels:
                cand.add(dels[s].ad_id)
            elif s in ads:
                cand.add(s)
        cand |= set(re.findall(r"\bad_\d+\b", ref))
        cand &= set(ads)
        for m in QUOTE_RE.finditer(ref):
            q = m.group(1) or m.group(2)
            texts = [t for a in cand for t in (ads[a].ad_copy, ads[a].cta) if t]
            exact = any(q in t for t in texts)
            normd = exact or any(_norm(q) in _norm(t) for t in texts)
            media = any(ads[a].media for a in cand)
            quotes.append({"quote": q[:80], "ads": sorted(cand), "exact": exact, "normalized": normd,
                           "cited_ads_have_media": media})
    out["quotes"] = quotes
    return out


async def main():
    split = json.loads((MAIN / "analysis/audit_b0/split.json").read_text(encoding="utf-8"))
    dev = set(split["dev"])
    ds = Dataset(DATA)
    reqs = {q.case_id: q for q in ds.requests(DATA / "marketing_requests.csv") if q.case_id in dev}
    media = MediaService(DATA, Path(sys.argv[3]))
    result = {"runs": {}, "cases": {}}
    for run in RUNS:
        rd = MAIN / "runs" / run
        with open(rd / "output.csv", encoding="utf-8", newline="") as f:
            old = {r["case_id"]: r for r in csv.DictReader(f)}
        meta = json.loads((rd / "run.json").read_text(encoding="utf-8"))
        s = {"cases": 0, "replayed": 0, "rows_changed": 0, "non_evidence_diffs": [], "errors": [],
             "refs_added": 0, "ids_new_to_structured_fields": 0, "rows_with_ids_new_to_structured_fields": 0, "ids_absent_from_whole_row_old": 0,
             "rows_with_ids_absent_old": 0, "ids_absent_from_whole_row_new": 0, "skipped_holdout": 0,
             "dropped_pairs_restored": 0, "cases_with_dropped_ids": 0, "not_accepted_on_replay": []}
        for cid in meta["case_ids"]:
            if cid not in dev:
                s["skipped_holdout"] += 1
                continue
            s["cases"] += 1
            p = rd / "traces" / f"{cid}.jsonl"
            events = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]
            sb = ds.sandbox(reqs[cid])
            try:
                r = await replay(sb, events, media)
            except Exception as e:  # noqa: BLE001
                s["errors"].append([cid, f"{type(e).__name__}: {e}"[:300]])
                continue
            if r is None:
                s["errors"].append([cid, "no accepted draft"])
                continue
            st, plan, res = r
            if st.accepted_row is None:
                s["not_accepted_on_replay"].append([cid, [v["code"] + ": " + v["message"][:200] for v in res.get("violations", [])]])
                continue
            s["replayed"] += 1
            new = st.accepted_row.model_dump()
            o = old[cid]
            diffs = [c for c in COLS if c != "evidence_refs_json" and new[c] != o[c]]
            if diffs:
                s["non_evidence_diffs"].append([cid, diffs])
            if new["evidence_refs_json"] != o["evidence_refs_json"]:
                s["rows_changed"] += 1
            old_ids = [x["source_id"] for x in json.loads(o["evidence_refs_json"])]
            new_refs = json.loads(new["evidence_refs_json"])
            assert new_refs[:len(old_ids)] == json.loads(o["evidence_refs_json"]), cid  # old refs kept, in order
            s["refs_added"] += len(new_refs) - len(old_ids)
            drafted = [sid for rec in plan.get("creative_recommendations") or [] for sid in rec.get("source_ids") or []]
            old_creative = [x.get("source_id") for x in json.loads(o["creative_recommendations_json"])]
            old_in_row = set(old_ids) | set(old_creative)
            dropped = sorted(set(drafted) - old_in_row)
            old_text = "\x1f".join(o[c] for c in COLS)
            new_text = "\x1f".join(new[c] for c in COLS)
            absent_old = sorted({sid for sid in drafted if not re.search(rf"(?<![\w-]){re.escape(sid)}(?![\w-])", old_text)})
            absent_new = sorted({sid for sid in drafted if not re.search(rf"(?<![\w-]){re.escape(sid)}(?![\w-])", new_text)})
            s["ids_absent_from_whole_row_old"] += len(absent_old)
            s["rows_with_ids_absent_old"] += bool(absent_old)
            s["ids_absent_from_whole_row_new"] += len(absent_new)
            # dropped from structured fields = ids not kept as a creative source_id (first id) in their own rec
            lost_pairs = {sid for rec in plan.get("creative_recommendations") or [] for sid in (rec.get("source_ids") or [])[1:]
                          if sid not in set(old_ids) and sid not in old_creative}
            s["dropped_pairs_restored"] += len(lost_pairs)
            s["cases_with_dropped_ids"] += bool(lost_pairs)
            s["ids_new_to_structured_fields"] += len(dropped)
            s["rows_with_ids_new_to_structured_fields"] += bool(dropped)
            m = creative_measure(sb, plan, o, new)
            m["advisories"] = [[v["code"], v["path"], v["message"][:160]] for v in res.get("advisories", [])
                               if v["code"] in ("CITATION_UNKNOWN", "CITATION_NOT_VISIBLE")
                               and v["path"].startswith("creative_recommendations")]
            m["ids_new_to_structured_fields"] = dropped
            result["cases"][f"{run}/{cid}"] = m
        result["runs"][run] = s
    # 69-case classification (reference present, no ad_/delivery_/video-segment_ id in the recorded evidence_refs)
    cls = {}
    for run in RUNS:
        c = {"a_fixed_by_task1": [], "b_other_citation": [], "c_not_grounded": []}
        for k, m in result["cases"].items():
            if not k.startswith(run + "/") or not m["has_reference"] or m["old_creative_ref"]:
                continue
            if m["new_creative_ref"]:
                c["a_fixed_by_task1"].append(k)
            elif m["other_kinds"]:
                c["b_other_citation"].append([k, m["other_kinds"]])
            else:
                c["c_not_grounded"].append(k)
        cls[run] = {**{x: len(v) for x, v in c.items()}, "detail": c}
    result["classification"] = cls
    qs = [q for m in result["cases"].values() for q in m["quotes"]]
    result["quotes"] = {"total": len(qs), "exact": sum(q["exact"] for q in qs),
                        "normalized_only": sum(q["normalized"] and not q["exact"] for q in qs),
                        "unmatched_media_ads": sum(not q["normalized"] and q["cited_ads_have_media"] for q in qs),
                        "unmatched_text_only_ads": sum(not q["normalized"] and not q["cited_ads_have_media"] for q in qs),
                        "unmatched_text_only_examples": [q for q in qs if not q["normalized"] and not q["cited_ads_have_media"]][:20]}
    adv = [a for m in result["cases"].values() for a in m["advisories"]]
    result["timestamp_advisories"] = {"total": len(adv), "cases": sum(1 for m in result["cases"].values() if m["advisories"]),
                                      "by_code": {c: sum(1 for a in adv if a[0] == c) for c in {a[0] for a in adv}}}
    Path(sys.argv[2]).write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"runs": {k: {x: (len(y) if isinstance(y, list) else y) for x, y in v.items()} for k, v in result["runs"].items()},
                      "classification": {k: {x: y for x, y in v.items() if x != "detail"} for k, v in cls.items()},
                      "quotes": {k: v for k, v in result["quotes"].items() if not k.endswith("examples")},
                      "timestamp_advisories": result["timestamp_advisories"]}, indent=1))


if __name__ == "__main__":
    asyncio.run(main())
