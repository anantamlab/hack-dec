"""Replay every recorded accepted final plan through the verifier of a given code tree (offline).

usage: python replay.py <code_dir> <out.json> <media_cache_dir>
Rebuilds each case state the way analysis/redteam_p5/fresh_verify.py does: fresh sandbox, the attempt's
register_obligations calls in order, the attempt's recorded ledger, then submit_plan (dry run) on the accepted
plan. Holdout cases are skipped by id; runs on another dataset are skipped by sandbox digest.
Also scans the traces for record_judgments refs that are not in the ledger and inspect_media calls whose
delivery is not the ad's delivery.
"""
import asyncio
import json
import sys
from pathlib import Path

CODE = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(CODE))
ROOT = Path(__file__).resolve().parents[4]
MAIN = Path("C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26")
AUDIT = Path("C:/Users/arsat/OneDrive/Desktop/hack-dec/wt-audit/runs")
DATA = MAIN / "dataset"

from orchestrate.agent.loop import build_state  # noqa: E402
from orchestrate.config import Settings  # noqa: E402
from orchestrate.contracts.metrics import DerivedValue  # noqa: E402
from orchestrate.contracts.obligations import Judgment  # noqa: E402
from orchestrate.gateway import Dataset  # noqa: E402
from orchestrate.ledger import Ledger  # noqa: E402
from orchestrate.media import MediaService  # noqa: E402
from orchestrate.obligations import Register  # noqa: E402
from orchestrate.tools import CaseTools  # noqa: E402

RUN_NAMES = ["int-p41-1-d", "int-p41-2-d", "int-p41-1-s", "int-p41-2-s", "cmp-p41-1", "cmp-p41-2", "cmp-p41-3",
             *[f"int-rep581-{i}" for i in range(1, 6)]]


def runs():
    for n in RUN_NAMES:
        yield AUDIT / n
    for n in ("p45-int-s", "p45-int-cmp", "p5fix-1", "p5fix-2",
              "p5-int-1-d", "p5-int-2-d", "p5-int-1-s", "p5-int-2-s",
              "p5-render/p5-render-full-d", "p5-render/p5-render-full-s"):  # p5.0 integration runs (review P5 re-check)
        yield MAIN / "runs" / n
    yield from sorted(p for p in (MAIN / "runs" / "rt-p5").glob("rt-*") if p.is_dir())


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


async def replay(sb, events, scan, media):
    acc = [e for e in events if e.get("kind") == "tool" and e.get("name") == "submit_plan"
           and (e.get("result") or {}).get("status") == "accepted"]
    if not acc:
        return None
    last = acc[-1]
    att = last.get("attempt", 1)
    ev = [e for e in events if e.get("attempt", 1) == att]
    calls = {c["id"]: c for e in ev if e.get("kind") == "assistant" for c in e.get("tool_calls", [])}
    ledgers = [e for e in ev if e.get("kind") == "ledger"]
    if not ledgers:
        return {"skip": "no ledger"}
    lg = ledger_from(ledgers[-1]["jsonl"])
    deliveries = {d.delivery_id: d for d in sb.deliveries}
    for c in calls.values():  # static scans
        a = c.get("arguments") if isinstance(c.get("arguments"), dict) else {}
        if c["name"] == "record_judgments":
            for j in a.get("judgments", []) or []:
                for r in j.get("evidence_refs", []) or []:
                    if isinstance(r, str) and r[:1] in "MDJ" and r[1:].isdigit() and not lg.has(r):
                        scan["judgment_ref_missing"].append([sb.request.case_id, r])
        if c["name"] == "inspect_media" and a.get("delivery_id"):
            scan["inspect_with_delivery"] += 1
            d = deliveries.get(a["delivery_id"])
            if d is None or d.ad_id != a.get("ad_id"):
                scan["inspect_wrong_delivery"].append([sb.request.case_id, a.get("ad_id"), a.get("delivery_id")])
    st, _ = build_state(sb, Settings(), media, Ledger, Register)
    tools = CaseTools(st)
    for e in ev:
        if e is last:
            break
        if e.get("kind") == "tool" and e.get("name") == "register_obligations":
            c = calls.get(e.get("call_id"))
            if c:
                await tools.call("register_obligations", c["arguments"], c["id"])
    st.ledger = lg
    plan = calls[last["call_id"]]["arguments"]["plan"]
    res, _ = await tools.call("submit_plan", {"plan": plan, "dry_run": True}, "replay")
    return {"accepted": str(res.get("status", "")).startswith("accepted"),
            "violations": [[v["code"], v["message"][:300]] for v in res.get("violations", [])],
            "notices": [[v["code"], v["message"][:300]] for v in res.get("notices", [])],
            "creative_advisories": [[v["code"], v["path"], v["message"][:300]] for v in res.get("advisories", [])
                                    if v["code"] in ("CITATION_UNKNOWN", "CITATION_NOT_VISIBLE")],
            "placement_funded_cells": sum(1 for r in st.register.binding() if r.body.type == "PlacementRequirement"
                                          for x in r.body.cells if any(
                                              a.get("scope_id") == x.scope_id and a.get("ad_variant_id") == x.ad_id
                                              and float(a.get("allocation_usd", 0)) > 0 for a in plan["allocations"]))}


async def main():
    split = json.loads((MAIN / "analysis/audit_b0/split.json").read_text(encoding="utf-8"))
    holdout = set(split["holdout"])
    ds = Dataset(DATA)
    reqs = {}
    for name in ("marketing_requests.csv", "sample_marketing_requests.csv"):
        for q in ds.requests(DATA / name):
            if q.case_id not in holdout:
                reqs.setdefault(name, {})[q.case_id] = q
    out = {"plans": {}, "skipped": {}}
    scan = {"judgment_ref_missing": [], "inspect_with_delivery": 0, "inspect_wrong_delivery": []}
    sbs = {}
    media = MediaService(DATA, Path(sys.argv[3]))
    for run in runs():
        if not (run / "run.json").is_file():
            continue
        meta = json.loads((run / "run.json").read_text(encoding="utf-8"))
        name = Path(str(meta.get("requests_csv", "marketing_requests.csv")).replace("\\", "/")).name
        pool = reqs.get(name)
        if pool is None:  # red-team subset csv: same ids; a modified dataset is caught by the digest check
            pool = {**reqs["sample_marketing_requests.csv"], **reqs["marketing_requests.csv"]}
            name = "subset"
        for cid in meta.get("case_ids", []):
            if cid in holdout or cid not in pool:
                out["skipped"][f"{run.name}/{cid}"] = "holdout or unknown"
                continue
            p = run / "traces" / f"{cid}.jsonl"
            if not p.is_file():
                continue
            events = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]
            key = (name if name != "subset" else ("marketing_requests.csv" if cid in reqs["marketing_requests.csv"]
                                                  else "sample_marketing_requests.csv"), cid)
            if key not in sbs:
                sbs[key] = ds.sandbox(pool[cid])
            sb = sbs[key]
            starts = [e for e in events if e.get("kind") == "start"]
            if starts and starts[-1].get("sandbox_digest") not in (None, sb.digest):
                out["skipped"][f"{run.name}/{cid}"] = "sandbox digest differs"
                continue
            try:
                r = await replay(sb, events, scan, media)
            except Exception as e:  # noqa: BLE001
                r = {"error": f"{type(e).__name__}: {e}"[:300]}
            if r is not None:
                out["plans"][f"{run.name}/{cid}"] = r
    out["scan"] = scan
    Path(sys.argv[2]).write_text(json.dumps(out, indent=1), encoding="utf-8")
    plans = out["plans"]
    print(json.dumps({"plans": len(plans), "accepted": sum(1 for v in plans.values() if v.get("accepted")),
                      "errors": sum(1 for v in plans.values() if "error" in v),
                      "skipped": len(out["skipped"]), "judgment_ref_missing": len(scan["judgment_ref_missing"]),
                      "inspect_with_delivery": scan["inspect_with_delivery"],
                      "inspect_wrong_delivery": len(scan["inspect_wrong_delivery"]),
                      "plans_with_placement_funded_cells": sum(1 for v in plans.values() if v.get("placement_funded_cells")),
                      "placement_funded_cells": sum(v.get("placement_funded_cells", 0) for v in plans.values()),
                      "plans_with_creative_advisories": sum(1 for v in plans.values() if v.get("creative_advisories"))}))


if __name__ == "__main__":
    asyncio.run(main())
