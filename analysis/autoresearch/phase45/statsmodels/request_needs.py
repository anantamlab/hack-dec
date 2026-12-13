"""Count statistical needs in DEV and SAMPLE request texts only (holdout excluded by split.json)."""
import csv, json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[4]
split = json.loads((ROOT / "analysis/audit_b0/split.json").read_text())
dev = set(split["dev"])
PAT = {
    "significance/p-value": r"signific|p-value|p value|statistically",
    "confidence/uncertainty interval": r"confidence|uncertain|interval|margin of error|error bar",
    "power/MDE": r"\bpower\b|minimum detectable|detectable|\bmde\b|lift of at least",
    "sample size per arm": r"sample size|per arm|each arm|recipients|impressions per|people per",
    "multiple comparison": r"bonferroni|multiple comparison|false discovery|several variants|three arms|3 arms",
    "winner/which ad to fund": r"which (ad|creative|version)|winner|fund|renew",
    "test deadline": r"deadline|by (the )?\w+ \d|result(s)? (by|before)|in time",
    "cost per outcome": r"cost per|cost-per|\bcpa\b|\bcpi\b|per download|per signup|per order",
    "test price": r"setup fee|per arm|test (costs|price)|media (cost|price)",
}
def rows(p):
    with open(p, newline="", encoding="utf-8") as f:
        yield from csv.DictReader(f)
out = {}
for name, path, keep in [("dev", ROOT/"dataset/marketing_requests.csv", lambda cid: cid in dev),
                         ("sample", ROOT/"dataset/sample_marketing_requests.csv", lambda cid: True)]:
    res = {k: [] for k in PAT}; n = 0
    for r in rows(path):
        cid = r.get("case_id") or r.get("id")
        if not keep(cid):
            continue
        n += 1
        text = " ".join(v for k, v in r.items() if k != "case_id" and v).lower()
        for k, p in PAT.items():
            if re.search(p, text):
                res[k].append(cid)
    out[name] = {"cases": n, **{k: {"count": len(v), "ids": v[:8]} for k, v in res.items()}}
json.dump(out, sys.stdout, indent=1)
