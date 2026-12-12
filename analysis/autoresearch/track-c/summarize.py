"""Summarize Track C runs. Usage: python summarize.py <runs_dir> <run_id> [<run_id> ...] [--ref <run_id>]
Per run: case status, corrections, harness-v2 verdicts and warning codes on the run's own cases,
cost per case and latency p50/p95 per case (from cases/*.json detail), and allocation agreement
with the --ref run (same case ids, same set of (scope, ad, dollars)).
"""
import collections
import csv
import json
import statistics
import sys
from pathlib import Path

csv.field_size_limit(10**9)
args = sys.argv[1:]
ref = None
if "--ref" in args:
    i = args.index("--ref")
    ref = args[i + 1:]
    args = args[:i]
root, runs = Path(args[0]), args[1:]


def allocs(run):
    out = {}
    p = root / run / "cases"
    for f in p.glob("*.json"):
        c = json.loads(f.read_text(encoding="utf-8"))
        if c.get("status") == "accepted" and c.get("row"):
            a = json.loads(c["row"]["allocations_json"])
            out[c["case_id"]] = sorted((x["scope"]["scope_id"], x["ad_variant_id"], float(x["allocation_usd"])) for x in a)
    return out


def pct(v, q):
    v = sorted(v)
    return v[min(len(v) - 1, int(round(q * (len(v) - 1))))] if v else None


for run in runs:
    d = root / run
    cases = [json.loads(f.read_text(encoding="utf-8")) for f in (d / "cases").glob("*.json")]
    ids = {c["case_id"] for c in cases}
    st = collections.Counter(c["status"] for c in cases)
    det = [c.get("detail") or {} for c in cases]
    cost = [((x.get("usage") or {}).get("cost_usd") or 0) for x in det]
    lat = [x.get("latency_s") or 0 for x in det]
    corr = sum(x.get("corrections") or 0 for x in det)
    exhausted = sum(1 for c in cases for h in (c.get("history") or []) if "corrections_exhausted" in json.dumps(h))
    ev = {}
    if (d / "evaluation.json").is_file():
        ev = {e["case_id"]: e for e in json.loads((d / "evaluation.json").read_text(encoding="utf-8")) if e["case_id"] in ids}
    verd = collections.Counter(e["verdict"] for e in ev.values())
    codes = collections.Counter()
    for e in ev.values():
        for w in {w["code"] for w in e["mechanical_warnings"] + e["mechanical_failures"]}:
            codes[w] += 1
    line = {"run": run, "cases": len(cases), "status": dict(st), "corrections": corr, "exhausted_events": exhausted,
            "verdicts": dict(verd), "codes": dict(codes),
            "cost_per_case": round(statistics.mean(cost), 5) if cost else None,
            "lat_p50": round(pct(lat, 0.5), 1) if lat else None, "lat_p95": round(pct(lat, 0.95), 1) if lat else None}
    if ref:
        mine = allocs(run)
        for r in ref:
            other = allocs(r)
            common = sorted(set(mine) & set(other))
            agree = sum(1 for k in common if mine[k] == other[k])
            line[f"agree_{r}"] = f"{agree}/{len(common)}"
            line[f"disagree_{r}"] = [k for k in common if mine[k] != other[k]]
    print(json.dumps(line))
