"""Snapshot of harness v1 and v2 verdicts (dev and sample rows only) for the harness-v2.1 regression test.

Run it on the evaluator code of tag `harness-v2` (equal to commit 53c891b for code/evaluation):

    git archive harness-v2 code/evaluation code/orchestrate | tar -x -C <tmp>
    python analysis/harness_v21/snapshot_v1_v2.py <tmp>/code . code/tests/data/harness_v1_v2_snapshot.json

Rows: the dev rows of code/tests/data/b0_v1_subset.json (holdout ids from analysis/audit_b0/split.json
are removed before evaluation) and dataset/sample_output.csv. No model call; AUDIT_SEALED_DIR is unset.

Phase 5.5 note: code/tests/data/b0_v1_subset.json was removed from the repository (it held one holdout row).
Its 15 development rows are code/tests/data/b0_dev_subset.json. To run this script again, take the removed
file from the commit b72e6d3.
"""
from __future__ import annotations

import csv
import json
import os
import sys
import tempfile
from pathlib import Path


def key(r) -> list:
    return sorted([v.code, v.path, v.message, v.expected, v.observed] for v in r.mechanical_failures + r.mechanical_warnings)


def main(code_dir: str, repo: str, out: str) -> None:
    os.environ.pop("AUDIT_SEALED_DIR", None)
    sys.path.insert(0, str(Path(code_dir).resolve()))
    from evaluation.data import DatasetView
    from evaluation.harness import evaluate_rows
    from orchestrate.contracts.plan import OUTPUT_COLUMNS

    root = Path(repo).resolve()
    ds = root / "dataset"
    holdout = set(json.loads((root / "analysis/audit_b0/split.json").read_text(encoding="utf-8"))["holdout"])
    sub = json.loads((root / "code/tests/data/b0_v1_subset.json").read_text(encoding="utf-8"))["cases"]
    dev = {c: v["row"] for c, v in sub.items() if c not in holdout}
    view = DatasetView(ds)
    snap: dict = {"dev_cases": sorted(dev), "versions": {}}
    with tempfile.TemporaryDirectory() as tmp:
        dev_csv = Path(tmp) / "dev.csv"
        order = [r["case_id"] for r in csv.DictReader(open(ds / "marketing_requests.csv", encoding="utf-8", newline=""))]
        with open(dev_csv, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=OUTPUT_COLUMNS, lineterminator="\n")
            w.writeheader()
            for cid in order:
                if cid in dev:
                    w.writerow(dev[cid])
        for version in (1, 2):
            got = {}
            res = evaluate_rows(ds, ds / "marketing_requests.csv", dev_csv, view=view, harness_version=version)
            for r in res:
                if r.case_id in dev:
                    got[r.case_id] = {"verdict": r.verdict, "violations": key(r)}
            res = evaluate_rows(ds, ds / "sample_marketing_requests.csv", ds / "sample_output.csv", view=view,
                                harness_version=version)
            for r in res:
                got[r.case_id] = {"verdict": r.verdict, "violations": key(r)}
            snap["versions"][str(version)] = got
    Path(out).write_text(json.dumps(json.loads(json.dumps(snap, default=str)), indent=1, sort_keys=True) + "\n",
                         encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main(*sys.argv[1:4])
