"""Sandbox digest and outcome snapshot roles of every dev and sample request (no holdout request is built).

Usage: <python> digests.py <code_dir> <out.json>
"""
import json, sys
from pathlib import Path

CODE = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(CODE))
ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "dataset"
from orchestrate.gateway import Dataset  # noqa: E402

split = json.loads((ROOT / "analysis/audit_b0/split.json").read_text(encoding="utf-8"))
dev, hold = set(split["dev"]), set(split["holdout"])
ds = Dataset(DATA)
out = {}
for name in ("marketing_requests.csv", "sample_marketing_requests.csv"):
    for q in ds.requests(DATA / name):
        if name.startswith("marketing") and q.case_id not in dev:
            continue  # holdout ids: never built
        assert q.case_id not in hold
        sb = ds.sandbox(q)
        out[f"{name[:6]}:{q.case_id}"] = {"digest": sb.digest,
                                         "roles": {o.report_id: o.snapshot for o in sb.outcomes}}
Path(sys.argv[2]).write_text(json.dumps(out, sort_keys=True), encoding="utf-8")
print(len(out), "requests")
