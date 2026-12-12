"""Deterministic archetype labeler (descriptive, from request wording) + cross-tab with objective and edge flags."""
import sys, os, re, json, collections; sys.path.insert(0, os.path.dirname(__file__))
from common import *
ORDER = [
 ("MIN_EVIDENCE_COMMIT_LAST", r"Require at least \d+ confirmed outcomes"),
 ("PEER_CREATIVE_IDEA", r"Suggest one idea from the peer creative"),
 ("PAST_REPORT_BENCHMARK", r"A past campaign report looks stronger"),
 ("BREAKDOWN_ELIGIBLE_SPLIT", r"Explain which breakdown matters"),
 ("ROOM_ALLOCATION_ACCOUNT_NOTE", r"Use the available room in each approved market"),
 ("CREATIVE_CREDIT_CLAIM", r"What can we claim and where could we repeat it"),
 ("GO_LIVE_COMPLETED_AB_PLUS_FOLLOWUP", r"Report both completed arms and what actually changed"),
 ("CONDITIONAL_FOLLOWUP_ZERO_COUNT", r"only if the current cohort has a settled count of zero"),
 ("PLACEMENT_REVIEW_CREATIVE_REQUIREMENT", r"Which existing ad can we fund under the placement review"),
 ("SHARED_CAP_ROLLOUT", r"shared cap"),
 ("ROLLOUT_PLUS_COMPARISON_SPEND_EFFECT", r"Say whether the proposed creative comparison should affect today"),
 ("INDIVISIBLE_BLOCK_PROJECTION", r"complete block|No partial block"),
 ("AUDITED_RATE_FLOOR", r"audited rate must be at least"),
 ("TEST_COST_AND_FIT", r"A useful comparison requires at least"),
 ("SPECIFY_COMPARISON_AND_REVIEW_DATE", r"Specify the comparison, what would justify switching"),
 ("NEXT_DOLLARS_SIMPLE", r"Where should the next \$\d+ go"),
 ("NET_VALUE_RESERVATION_ALTERNATIVES", r"settled historical secondary rate|full-budget alternative|reservation price"),
 ("CREATIVE_EARNS_NEXT_DOLLARS", r"^Which creative earns the next"),
 ("ADDITIONAL_SPEND_BEFORE_CUTOFF", r"^Which additional spend can we actually use"),
 ("REVIEW_AB_REPORT", r"^Review the A/B report for"),
 ("NET_VALUE_PRODUCT_BLOCK", r"^We can run one more"),
]
def label(qs):
    for n, p in ORDER:
        if re.search(p, qs, re.I | re.M): return n
    return "BESPOKE_LONG_TAIL"
if __name__ == "__main__":
    flags = json.load(open(os.path.join(os.path.dirname(__file__), "..", "raw", "edge_flags.json")))
    rows = requests(); lab = {r['case_id']: label(r['question']) for r in rows}
    by = collections.defaultdict(list)
    for r in rows: by[lab[r['case_id']]].append(r)
    print("archetypes:", len(by), "| scored cases:", len(rows))
    keyflags = ["ab_test_present", "video_segments_present", "limit_future_effective", "outcome_pending", "secondary_pending", "stale_delivery_over_180d", "cheapest_eligible_fails_or_unknown_limit", "eligible_cap_null", "net_value_without_unit_value", "referenced_delivery_is_peer", "outcome_restated_visible", "adlimit_zero_visible"]
    print(f"{'archetype':40s} n   obj(cpo/net/max)  campaigns  " + " ".join(k[:10] for k in keyflags))
    for n, rs in sorted(by.items(), key=lambda x: -len(x[1])):
        o = collections.Counter(r['objective'] for r in rs); cs = len({r['campaign_id'] for r in rs})
        fl = collections.Counter(f for r in rs for f in flags[r['case_id']])
        print(f"{n:40s} {len(rs):3d} {o['cost_per_outcome']:3d}/{o['net_value']:2d}/{o['max_confirmed_outcomes']:2d}  {cs:2d}   " + " ".join(f"{fl[k]:>10d}" for k in keyflags))
    json.dump(lab, open(os.path.join(os.path.dirname(__file__), "..", "raw", "archetype_labels.json"), "w"))
    # complexity = number of edge flags + clause sentences
    comp = {r['case_id']: len(flags[r['case_id']]) for r in rows}
    vals = sorted(comp.values()); print("edge flags per case: min/p25/med/p75/max =", vals[0], vals[125], vals[250], vals[375], vals[-1], "| distribution:", sorted(collections.Counter(vals).items()))
    sl = sorted(len(re.split(r"(?<=[.?!])\s+", r['question'])) for r in rows); print("sentences per question min/med/max:", sl[0], sl[250], sl[-1], "| chars:", sorted(len(r['question']) for r in rows)[250])
