"""p4.1 harness-v2 verdicts on dev cases, grouped by whether the case's completed comparison is significant."""
import json, sys
from collections import Counter
from pathlib import Path
ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).parent
RUNS = Path("C:/Users/arsat/OneDrive/Desktop/hack-dec/wt-audit/runs")
dev = set(json.loads((ROOT / "analysis/audit_b0/split.json").read_text())["dev"])
cp = json.loads((HERE / "comparison_power.json").read_text())
sig = {c for x in cp["primary"] if x["p_count"] < 0.05 for c in x["cases"]}
non = {c for x in cp["primary"] if x["p_count"] >= 0.05 for c in x["cases"]} - sig
out = {}
for run in ["int-p41-1-d", "int-p41-2-d"]:
    ev = {e["case_id"]: e for e in json.loads((RUNS / run / "evaluation.json").read_text()) if e["case_id"] in dev}
    grp = {"all_dev": dev, "comparison_significant": sig, "comparison_not_significant": non}
    out[run] = {g: dict(Counter(ev[c]["metrics"].get("v2_verdict") for c in ids if c in ev)) for g, ids in grp.items()}
json.dump({"n_sig_cases": len(sig), "n_nonsig_cases": len(non), **out}, sys.stdout, indent=1)
