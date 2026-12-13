"""Track B helper: allocation agreement of a run with a reference CSV, plus agent cost and case latency.

usage: python agree.py <run_dir> <reference.csv> [cases.txt]
Agreement = share of cases whose allocation set {(scope, ad, usd)} equals the reference row.
Cost = agent-purpose cost per case (usage.json); latency = case wall time (cases/*.json): p50, p95.
Holdout rows are ignored.
"""
from __future__ import annotations

import csv
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HOLD = set(json.loads((ROOT / "analysis/audit_b0/split.json").read_text(encoding="utf-8"))["holdout"])


def allocs(cell: str) -> frozenset:
    out = set()
    for a in json.loads(cell or "[]"):
        out.add((a["scope"]["scope_id"], a["ad_variant_id"], round(float(a["allocation_usd"]), 2)))
    return frozenset(out)


def rows(path: Path) -> dict[str, dict]:
    with open(path, encoding="utf-8", newline="") as f:
        return {r["case_id"]: r for r in csv.DictReader(f) if r["case_id"] not in HOLD}


def main() -> None:
    run, ref = Path(sys.argv[1]), Path(sys.argv[2])
    want = set(Path(sys.argv[3]).read_text().split()) if len(sys.argv) > 3 else None
    out = run / "output.csv"
    if not out.is_file():
        out = run / "output.partial.csv"
    got, exp = rows(out), rows(ref)
    ids = [c for c in got if c in exp and (want is None or c in want)]
    same = [c for c in ids if allocs(got[c]["allocations_json"]) == allocs(exp[c]["allocations_json"])]
    diff = sorted(set(ids) - set(same))
    walls = []
    for c in ids:
        f = run / "cases" / f"{c}.json"
        if f.is_file():
            walls.append(float(json.loads(f.read_text(encoding="utf-8")).get("wall_s") or 0))
    usage = json.loads((run / "usage.json").read_text(encoding="utf-8")) if (run / "usage.json").is_file() else {}
    pc = usage.get("per_case", {})
    cost = sum(pc[c]["cost_usd"] for c in ids if c in pc)
    walls.sort()
    p95 = walls[min(len(walls) - 1, int(round(0.95 * (len(walls) - 1))))] if walls else 0
    print(f"agree {len(same)}/{len(ids)} = {len(same) / max(1, len(ids)):.3f}  diff={diff[:8]}{'...' if len(diff) > 8 else ''}")
    print(f"cost/case {cost / max(1, len(ids)):.5f} (incl. advisor)  wall p50 {statistics.median(walls) if walls else 0:.1f}s p95 {p95:.1f}s  rows {len(got)}")


if __name__ == "__main__":
    main()
