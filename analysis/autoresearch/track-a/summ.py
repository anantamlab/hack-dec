"""Track A run summary: harness-v2 verdicts and codes, allocation agreement, primary cost, latency.

Usage: python summ.py <run_dir> [--ref <output.csv> ...] [--codes CODE,CODE]
Reads only the run's own files (evaluation.json, output.csv, cases/*.json, usage_records.jsonl).
Counts only cases that are in the run's output.csv.
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

csv.field_size_limit(10**9)


def rows(path: Path) -> dict[str, dict]:
    with open(path, encoding="utf-8", newline="") as f:
        return {r["case_id"]: r for r in csv.DictReader(f)}


def alloc(row):
    try:
        cells = {}
        for a in json.loads(row["allocations_json"] or "[]"):
            k = (a["ad_variant_id"], json.dumps(a.get("scope"), sort_keys=True))
            cells[k] = cells.get(k, 0.0) + float(a["allocation_usd"])
        return {k: v for k, v in cells.items() if v > 0}, float(row["unallocated_budget_usd"] or 0)
    except (ValueError, KeyError, TypeError):
        return None


def same(x, y):
    if x is None or y is None:
        return False
    (cx, ux), (cy, uy) = x, y
    return set(cx) == set(cy) and all(abs(cx[k] - cy[k]) <= 1 for k in cx) and abs(ux - uy) <= 1


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    ap.add_argument("--ref", action="append", default=[])
    ap.add_argument("--codes", default="BREAKDOWN_NO_DIMENSION,METRIC_SOURCE_DASHBOARD,CITATION_SUPERSEDED")
    ap.add_argument("--eval", default=None, help="evaluation.json (default <run_dir>/evaluation.json)")
    ap.add_argument("--output", default=None, help="output.csv (default <run_dir>/output.csv)")
    a = ap.parse_args(argv)
    rd = Path(a.run_dir)
    out = rows(Path(a.output) if a.output else rd / "output.csv")
    ev = json.loads(Path(a.eval or rd / "evaluation.json").read_text(encoding="utf-8"))
    ev = {e["case_id"]: e for e in ev if e["case_id"] in out}
    verdicts = Counter(e["verdict"] for e in ev.values())
    codes = Counter()
    case_codes = {}
    for cid, e in ev.items():
        cs = {w["code"] for w in e["mechanical_warnings"]} | {f["code"] for f in e["mechanical_failures"]}
        case_codes[cid] = cs
        codes.update(cs)
    res = {"cases": len(out), "verdicts": dict(verdicts), "case_counts_per_code": dict(sorted(codes.items()))}
    for c in a.codes.split(","):
        res[f"cases_{c}"] = sorted(k for k, v in case_codes.items() if c in v)
    for ref in a.ref:
        rr = rows(Path(ref))
        common = [c for c in out if c in rr]
        agree = [c for c in common if same(alloc(out[c]), alloc(rr[c]))]
        res[f"agree_vs_{Path(ref).parent.name}/{Path(ref).name}"] = f"{len(agree)}/{len(common)}"
        res[f"disagree_vs_{Path(ref).parent.name}"] = sorted(set(common) - set(agree))
    # primary cost and wall time per case (last attempt record)
    cost = Counter()
    ur = rd / "usage_records.jsonl"
    if ur.is_file():
        for line in ur.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if r.get("purpose") != "advisor" and r.get("case_id") in out:
                cost[r["case_id"]] += float((r.get("usage") or {}).get("cost_usd") or 0)
    walls = []
    for cid in out:
        p = rd / "cases" / f"{cid}.json"
        if p.is_file():
            w = json.loads(p.read_text(encoding="utf-8")).get("wall_s")
            if w is not None:
                walls.append(w)
    if cost:
        res["primary_cost_per_case_usd"] = round(sum(cost.values()) / len(out), 6)
        res["primary_cost_total_usd"] = round(sum(cost.values()), 5)
    if walls:
        walls.sort()
        res["wall_p50_s"] = round(statistics.median(walls), 1)
        res["wall_p95_s"] = round(walls[min(len(walls) - 1, int(0.95 * len(walls)))], 1)
    json.dump(res, sys.stdout, indent=1)
    print()


if __name__ == "__main__":
    main()
