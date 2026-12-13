"""Track B helper: evaluate an output CSV with harness-v2 on a case subset (dev/sample only) and summarize.

usage: python ev.py <output.csv> <requests.csv> <cases.txt|all> <out_dir>
Writes <out_dir>/eval.json and prints verdict counts and warning-code case counts.
Holdout rows are dropped before evaluation (never evaluated or read).
"""
from __future__ import annotations

import collections
import csv
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SPLIT = json.loads((ROOT / "analysis/audit_b0/split.json").read_text(encoding="utf-8"))


def ids_of(split) -> set[str]:
    v = SPLIT[split]
    return set(v if isinstance(v, list) else v.keys())


def main() -> None:
    out_csv, req_csv, cases, out_dir = sys.argv[1:5]
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    hold = ids_of("holdout")
    with open(req_csv, encoding="utf-8", newline="") as f:
        reqs = list(csv.DictReader(f))
    with open(out_csv, encoding="utf-8", newline="") as f:
        rd = csv.DictReader(f)
        fields = rd.fieldnames
        rows = [r for r in rd if r["case_id"] not in hold]
    want = None if cases == "all" else set(Path(cases).read_text().split())
    have = {r["case_id"] for r in rows}
    keep = [r for r in reqs if r["case_id"] not in hold and r["case_id"] in have and (want is None or r["case_id"] in want)]
    kid = {r["case_id"] for r in keep}
    with open(out_dir / "req.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(reqs[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(keep)
    with open(out_dir / "out.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows([r for r in rows if r["case_id"] in kid])
    ds = ROOT / "dataset"
    argv = [sys.executable, "-m", "evaluation.harness", "--requests", str(out_dir / "req.csv"), "--output-csv",
            str(out_dir / "out.csv"), "--dataset", str(ds), "--report", str(out_dir / "eval.md"),
            "--json", str(out_dir / "eval.json"), "--harness-version", "2"]
    if Path(req_csv).name.startswith("sample_"):
        argv += ["--reference-csv", str(ds / "sample_output.csv")]
    subprocess.run(argv, cwd=ROOT / "code", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ev = json.loads((out_dir / "eval.json").read_text(encoding="utf-8"))
    verdicts = collections.Counter(e["verdict"] for e in ev)
    codes = collections.defaultdict(set)
    for e in ev:
        for x in e.get("mechanical_failures", []) + e.get("mechanical_warnings", []):
            codes[x["code"]].add(e["case_id"])
    print(f"n={len(ev)} verdicts={dict(verdicts)}")
    for c, s in sorted(codes.items(), key=lambda kv: -len(kv[1])):
        print(f"  {c}: {len(s)}")
    (out_dir / "codes.json").write_text(json.dumps({c: sorted(s) for c, s in codes.items()}, indent=1))


if __name__ == "__main__":
    main()
