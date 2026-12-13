"""Run the supplementary layer on the 300 dev rows of p5f-1-d and p5f-2-d (read-only) and list incorrect claims."""
import json, sys
from collections import Counter
from pathlib import Path
HERE = Path(__file__).resolve()
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "code"))
from evaluation import supplementary as S  # noqa: E402
RUNS = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "runs"
dev = set(json.loads((ROOT / "analysis/audit_b0/split.json").read_text())["dev"])
data = S.load_data(ROOT / "dataset")
out = {}
for run in ("p5f-1-d", "p5f-2-d"):
    res = S.verify_rows(ROOT / "dataset", ROOT / "dataset/marketing_requests.csv", RUNS / run / "output.csv",
                        RUNS / run, dev, data)
    tot = Counter(); kinds = Counter()
    for r in res:
        tot.update(r["counts"])
    inc = [(r["case_id"], x["claim"], x["reason"]) for r in res for x in r["claims"] if x["status"] == "incorrect"]
    warn = [(r["case_id"], x["claim"], x["reason"]) for r in res for x in r["claims"] if x["reason"].startswith("WARNING")]
    out[run] = {"cases": len(res), "verdicts": dict(Counter(r["verdict"] for r in res)), "claims": dict(tot),
                "incorrect": inc, "warnings": warn}
    print(run, out[run]["cases"], out[run]["verdicts"], out[run]["claims"])
    for x in inc:
        print("  INC", *x)
    for x in warn:
        print("  WARN", *x)
(HERE.parent / "calibration.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
