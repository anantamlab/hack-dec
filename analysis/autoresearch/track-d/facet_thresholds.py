"""Precision / recall of each ScaleDown facet at several thresholds (B0 advisor-on runs; heuristic truth).

Usage: python facet_thresholds.py <runs_dir> <run_id> [...]   (samples + dev cases only)
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
M = Path("C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26")
sys.path.insert(0, str(HERE.parents[1] / "audit_b0/ablation"))
from analyze_ablation import FLAG_TRUTH  # noqa: E402

flags = json.loads((M / "analysis/raw/request_flags.json").read_text(encoding="utf-8"))
hold = set(json.loads((HERE.parents[1] / "audit_b0/split.json").read_text(encoding="utf-8"))["holdout"])
obs = []  # (facet, score, truth)
runs = Path(sys.argv[1])
for rid in sys.argv[2:]:
    part = "SAMPLE" if rid.endswith("-s") else "SCORED"
    for p in (runs / rid / "traces").glob("case_*.jsonl"):
        assert p.stem not in hold
        fl = set(flags[part].get(p.stem, []))
        starts = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if '"kind": "start"' in l]
        adv = (starts[-1].get("advisor") or {}) if starts else {}
        for f, v in (adv.get("facets") or {}).items():
            if f in FLAG_TRUTH and v is not None:
                obs.append((f, v, bool(fl & FLAG_TRUTH[f])))
ths = (0.6, 0.7, 0.8, 0.9, 0.95)
print("facet            n  pos | " + " | ".join(f"P/R@{t}" for t in ths))
for f in FLAG_TRUTH:
    xs = [(v, t) for g, v, t in obs if g == f]
    pos = sum(t for _, t in xs)
    cells = []
    for th in ths:
        sel = [t for v, t in xs if v >= th]
        tp = sum(sel)
        cells.append(f"{(tp / len(sel)) if sel else float('nan'):.2f}/{(tp / pos) if pos else float('nan'):.2f}({len(sel)})")
    print(f"{f:16s} {len(xs):3d} {pos:3d} | " + " | ".join(cells))
