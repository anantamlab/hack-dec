"""A/B comparisons: arm composition, confounder disclosures, contamination, spend/impression balance, outcome/secondary status at as_of."""
import sys, os, re, json, collections; sys.path.insert(0, os.path.dirname(__file__))
from evidence import *
c_ = con(); req = {r['case_id']: r for r in requests() + requests(True)}; sample = {r['case_id'] for r in requests(True)}
rows = q(c_, "select a.*, d.scope_id, d.ad_id, d.spend_usd, d.impressions, d.delivery_date, s.case_id, s.eligible from ab_tests.ab_tests a join delivery_report.delivery_report d using(delivery_id) join case_scopes.case_scopes s using(scope_id)")
g = collections.defaultdict(list)
for r in rows: g[r['comparison_id']].append(r)
def cat(texts):
    t = " ".join(texts); k = []
    if re.search(r"CTA difference", t): k.append("confound:CTA_differs")
    if re.search(r"different advertised PDF edition", t): k.append("confound:edition_and_destination")
    if re.search(r"different languages", t): k.append("confound:caption_language")
    if re.search(r"automatic audience expansion|never used the first-install assignment roster", t): k.append("contaminated_assignment:audience_expansion")
    if re.search(r"second treatment batch|Second treatment delivery", t): k.append("three_delivery_pooled_arms")
    if re.search(r"pilot audit|mutually exclusive", t) and not k: k.append("clean_owner_signed_pilot_audit")
    if re.search(r"drew its control group at random|randomized share", t) and not k: k.append("clean_randomized_split_with_explicit_change")
    return k or ["other"]
cc = collections.Counter(); out = {}
for cid_, v in sorted(g.items()):
    case = v[0]['case_id']; r = req[case]; asof = r['as_of']
    cats = cat([x['assignment_method'] + " " + x['changed_element'] + " " + x['held_fixed'] for x in v])
    arms = collections.defaultdict(list)
    for x in v: arms[x['arm_id']].append(x)
    arm_info = {}
    for a, xs in arms.items():
        sp = sum(x['spend_usd'] for x in xs); im = sum(x['impressions'] for x in xs)
        n = 0; pend = False; miss = False; num = den = 0; spend_known = True; spend_pend = False
        for x in xs:
            o = q(c_, "select * from outcome_reports.outcome_reports where delivery_id=? and event=? and reported_on<=? order by reported_on", (x['delivery_id'], r['success_event'], asof))
            s = q(c_, "select * from secondary_reports.secondary_reports where delivery_id=? and metric=? and reported_on<=? order by reported_on", (x['delivery_id'], r['secondary_metric'], asof))
            if not o: miss = True
            elif o[-1]['count'] is None: pend = True
            else: n += o[-1]['count']
            if not s: spend_pend = True
            elif s[-1]['numerator'] is None: spend_pend = True
            else: num += s[-1]['numerator']; den += s[-1]['denominator']
        arm_info[a] = dict(deliveries=len(xs), spend=round(sp, 2), imps=im, n=None if (pend or miss) else n, out_status="missing" if miss else "pending" if pend else "confirmed", sec_status="pending/missing" if spend_pend else "confirmed", rate=None if (spend_pend or not den) else round(100 * num / den, 2), all_eligible=all(x['eligible'] for x in xs))
    A = list(arm_info.values())
    if len(A) == 2:
        if abs(A[0]['spend'] - A[1]['spend']) > 0.01: cats.append("unequal_arm_spend")
        if abs(A[0]['imps'] - A[1]['imps']) / max(A[0]['imps'], A[1]['imps']) > 0.05: cats.append("unequal_arm_impressions_gt5pct")
        if A[0]['out_status'] != 'confirmed' or A[1]['out_status'] != 'confirmed': cats.append("arm_outcome_not_confirmed")
        if A[0]['sec_status'] != 'confirmed' or A[1]['sec_status'] != 'confirmed': cats.append("arm_secondary_pending_or_missing")
        if not all(a['all_eligible'] for a in A): cats.append("arm_in_ineligible_scope")
    if any(x['reported_on'] > asof for x in v): cats.append("reported_after_as_of")
    scopes_ = {x['scope_id'] for x in v}; ads_ = {x['ad_id'] for x in v}
    cats.append("same_scope" if len(scopes_) == 1 else "different_scopes"); cats.append("same_ad" if len(ads_) == 1 else "different_ads")
    for k in cats: cc[("SAMPLE" if case in sample else "SCORED", k)] += 1
    out[cid_] = dict(case=case, cats=cats, arms=arm_info)
print("comparisons:", len(g), "(sample %d, scored %d)" % (sum(1 for v in out.values() if v['case'] in sample), sum(1 for v in out.values() if v['case'] not in sample)))
for (grp, k), n in sorted(cc.items(), key=lambda x: (x[0][0], -x[1])): print(f"  {grp:6s} {n:4d} {k}")
json.dump(out, open(os.path.join(os.path.dirname(__file__), "..", "raw", "ab_analysis.json"), "w"), indent=0)
for cid_ in ["ab-test_01", "ab-test_249", "ab-test_412", "ab-test_219"]:
    if cid_ in out: print(cid_, out[cid_]['case'], out[cid_]['cats'], json.dumps(out[cid_]['arms'])[:420])
print("cases with >1 comparison:", [k for k, v in collections.Counter(v['case'] for v in out.values()).items() if v > 1][:10])
