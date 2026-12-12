"""Keyword-rule taxonomy of requests (intent flags). Rules are descriptive of request TEXT only (no answer rules)."""
import sys, os, re, collections, json; sys.path.insert(0, os.path.dirname(__file__))
from common import *
RULES = {
 "block_alternative":  r"full-budget alternative|complete block|No partial block|reservation price|signed block|quoted budget",
 "projection":         r"multiplying|rounding down|projected count|Round the projected|project whole|projected",
 "net_value_math":     r"net contribution|net value|contribution|incentive|offer credit",
 "test_pricing":       r"per arm|setup fee|production note|of media|test price|each arm",
 "test_deadline":      r"settle by|settle in time|can both arms settle|before the (review|decision|deadline)|result .* by|report by",
 "completed_ab":       r"A/B report|completed (comparison|arms|test)|finished test|both completed arms|reported .*lift|two delivery blocks|completed Boston|completed .*comparison",
 "propose_test":       r"follow-up|next test|propose|recommend a .*test|draft a controlled|two-arm|sketch|design a|specify the comparison|controlled test|future test",
 "peer_benchmark":     r"peer|benchmark|engagement target|Can we use [A-Z][\w &.\-']+ to set",
 "creative_detail":    r"timestamp|image detail|line of copy|exact cue|artwork|thumbnail|wording|actual copy|opening|first shot|caption|headline|live ads",
 "new_creative_brief": r"\bbrief\b|new creative|make a new|write a new|storyboard",
 "min_evidence":       r"Require at least \d+ confirmed outcomes|unproven option",
 "stale_report":       r"past campaign report|historic|archive|older report|last (quarter|year|campaign)",
 "ref_extract":        r"as the reference extract",
 "account_note":       r"Account note:",
 "stress_what_if":     r"one additional|second substitution|reversed|if one of|one more (return|failure|substitution)|tolerate|cushion|percentage-point|headroom",
 "shared_cap":         r"shared cap|cap covers",
 "pending_evidence":   r"pending|tomorrow|blank|still coming|unfinished|awaiting|not ready|under review|not yet",
 "threshold_equality": r"exactly at|at the (quality )?floor|at the limit|equals? the limit|exactly",
 "audited_rate":       r"audited",
 "draft_awaiting":     r"awaiting approval|draft creative question",
 "language":           r"language|locale|Welsh|Marathi|Telugu|Spanish|Hindi|bilingual|translation",
 "breakdown_agg":      r"breakdown|city name alone|aggregate|combined|pool|market level|one figure|blended",
 "ranking_per_dollar": r"per \$100|per dollar|per \$1|order in which|rank",
 "ineligible_leader":  r"volume leader|most (installs|clicks|confirmed|eligible)|highest|largest number|leader|looks stronger",
 "zero_cap_reopen":    r"reopen|stopped taking|hard stop|cannot get this money|closed|out of .* slots|run out",
 "stock_or_slot_limit":r"stock|slot|capacity|inventory|cap\b",
}
def flags(q): return {k for k, p in RULES.items() if re.search(p, q, re.I)}
out = {}
for label, rq in [("SCORED", requests()), ("SAMPLE", requests(True))]:
    c = collections.Counter(); per = {}
    for r in rq:
        f = flags(r['question']); per[r['case_id']] = sorted(f); c.update(f)
    print(f"\n== {label} n={len(rq)} flag counts"); 
    for k, v in c.most_common(): print(f"  {k}: {v}")
    print("  flags/case dist:", sorted(collections.Counter(len(v) for v in per.values()).items()))
    print("  cases with 0 flags:", [k for k, v in per.items() if not v][:20])
    out[label] = per
json.dump(out, open(os.path.join(os.path.dirname(__file__), "..", "raw", "request_flags.json"), "w"), indent=0)
