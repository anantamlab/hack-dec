"""Count dev (300) and sample (37) requests with opinion / hypothetical / stress-test language. Holdout rows are never read."""
import csv, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
split = json.loads((ROOT / "analysis/audit_b0/split.json").read_text(encoding="utf-8"))
dev = set(split["dev"])
PATTERNS = {
    # a named party's reading, belief or claim about the data or a rule (not a plain "wants a plan")
    "opinion": r"\b(thinks?|believes?|argues?|insists?|says|objects?|is treating|treats?\b[^.]{0,60}\bas a\b|in (his|her|their) view|opinion|sees? a)\b",
    # a counterfactual calculation on the data
    "hypothetical": r"\bwhat if\b|\bhypothetic|\bsuppose\b|\bassum(e|ing)\b|\bif (one|two|another|an additional|a single|\d+)\b[^.]{0,80}\b(failed|were|was|reversed|returned|dropped|added|removed|cancel)|\bwere (reversed|removed|added|returned)|\bwould mean\b",
    "stress_test": r"\bstress[- ]?test|\bworst[- ]case\b|\bsensitivity\b|\bcounting one additional\b|\bone additional (return|failure|reversal|refund)",
}
out = {}
for name, allowed in (("marketing_requests.csv", dev), ("sample_marketing_requests.csv", None)):
    with (ROOT / "dataset" / name).open(encoding="utf-8-sig", newline="") as fp:
        rows = [r for r in csv.DictReader(fp) if allowed is None or r["case_id"] in allowed]
    key = "dev" if allowed else "samples"
    assert len(rows) == (300 if allowed else 37)
    out[key] = {"n": len(rows)}
    for p, rx in PATTERNS.items():
        ids = sorted((r["case_id"] for r in rows if re.search(rx, r["question"], re.I)), key=lambda s: int(s.split("_")[1]))
        out[key][p] = {"count": len(ids), "ids": ids}
json.dump(out, sys.stdout, indent=1)
