"""Count instruction clauses in request questions (scored and sample). Read-only."""
import os, sys, re, collections
sys.path.insert(0, os.path.dirname(__file__))
from common import requests
P = {
 "min_evidence": r"Require at least \d+ confirmed",
 "reference_delivery": r"delivery_\d+",
 "shared_cap": r"shared cap",
 "draft_creative_question": r"draft creative question",
 "compare_or_test": r"\b(A/B|test|comparison|compare|experiment|trial)\b",
 "deadline_date_in_text": r"\b(by|before) (January|February|March|April|May|June|July|August|September|October|November|December) \d+|settle by|report by",
 "split_across": r"\bsplit\b|\bhow (much|many dollars)\b",
 "which_creative": r"\bwhich (creative|version|ad|product|message)\b",
 "claim_credit": r"\bcredit",
 "peer_or_benchmark": r"benchmark|peer|reference extract|set an engagement target",
 "not_spend_conditional": r"\bonly if\b|\bleave the budget unallocated\b|\bSpend only\b",
 "projection": r"round the projected|divide its quoted budget",
 "audit_floor": r"audited rate must",
 "inspect_media": r"\b(footage|clip|frame|wording on|image|video|artwork|framing)\b",
}
for name, rows in (("scored", requests()), ("sample", requests(True))):
    c = collections.Counter()
    for r in rows:
        for k, p in P.items():
            if re.search(p, r["question"], re.I): c[k] += 1
    print(name, len(rows)); [print(f"  {k:26s}{c[k]}") for k in P]
