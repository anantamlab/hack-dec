"""Systematic per-case edge-case detectors over all 537 cases (500 scored + 37 sample), evidence visible at as_of.
Output: analysis/raw/edge_flags.json (per-case flags) and a count table. Descriptive only; no answer rules."""
import sys, os, re, json, collections; sys.path.insert(0, os.path.dirname(__file__))
from evidence import *
c_ = con()
sample = {r['case_id'] for r in requests(True)}
allreq = requests() + requests(True)
peer_d = {r['delivery_id'] for r in q(c_, "select d.delivery_id from delivery_report.delivery_report d join case_scopes.case_scopes s using(scope_id) where s.case_id is null")}
d2case = {r['delivery_id']: (r['case_id'], r['eligible'], r['scope_id']) for r in q(c_, "select d.delivery_id, s.case_id, s.eligible, s.scope_id from delivery_report.delivery_report d join case_scopes.case_scopes s using(scope_id) where s.case_id is not null")}
flags = {}
import datetime as dt
for r in allreq:
    cid = r['case_id']; asof = r['as_of']; B = float(r['budget_usd']); f = set(); info = {}
    scopes, cells, lim = case_cells(r)
    elig = {k for k, s in scopes.items() if s['eligible']}
    # --- limits visible at as_of
    vis = collections.defaultdict(list)
    for l in lim:
        if l['effective_on'] <= asof and l['reported_on'] <= asof: vis[(l['scope_id'], l['ad_id'])].append(l)
        if l['effective_on'] > asof: f.add("limit_future_effective")
        if l['reported_on'] > asof: f.add("limit_future_reported")
    verlen = collections.Counter((l['scope_id'], l['ad_id']) for l in lim)
    if any(v >= 2 for v in verlen.values()): f.add("limit_multi_version")
    adcap = {k: v[-1]['max_spend_usd'] for k, v in vis.items()}
    if any(v == 0 for v in adcap.values()): f.add("adlimit_zero_visible")
    if any((k in adcap) and scopes[k[0]]['max_spend_usd'] is not None and 0 < adcap[k] < scopes[k[0]]['max_spend_usd'] for k in adcap): f.add("adlimit_below_scope_cap")
    if any(v and any(l['remaining_capacity'] is not None for l in vs) for k, vs in vis.items() for v in [1]): f.add("limit_remaining_capacity_field")
    # --- scopes
    for k in elig:
        s = scopes[k]
        if s['max_spend_usd'] is None: f.add("eligible_cap_null")
        elif s['max_spend_usd'] == 0: f.add("eligible_cap_zero")
    if sum((scopes[k]['max_spend_usd'] or 0) for k in elig) < B and all(scopes[k]['max_spend_usd'] is not None for k in elig): f.add("caps_below_budget")
    if len(elig) < len(scopes): f.add("has_ineligible_scope")
    sc_noliv = [k for k in scopes if not any(kk[0] == k for kk in cells)]
    if sc_noliv: f.add("scope_without_delivery")
    # --- cells
    mets = {k: cell_metrics(c, r) for k, c in cells.items()}
    for k, c in cells.items():
        m = mets[k]
        if len(c['deliveries']) > 1: f.add("multi_delivery_cell")
        if c['future_rows']: f.add("future_dated_rows_present")
        for x in c['deliveries']:
            if x['n_out_snap'] > 1: f.add("outcome_multi_snapshot")
            if x['n_sec_snap'] > 1: f.add("secondary_multi_snapshot")
            o = x['out']
            if o is not None:
                vis_o = [z for z in q(c_, "select * from outcome_reports.outcome_reports where delivery_id=? and event=? and reported_on<=? order by reported_on", (x['d']['delivery_id'], r['success_event'], asof))]
                if len(vis_o) >= 2 and all(z['count'] is not None for z in vis_o): f.add("outcome_restated_visible")
                if len(vis_o) >= 2 and vis_o[-2]['count'] is None and vis_o[-1]['count'] is not None: f.add("outcome_pending_then_settled_visible")
        if m['pstat'] == 'pending': f.add("outcome_pending")
        if m['pstat'] == 'unavailable': f.add("outcome_missing_row")
        if m['sstat'] == 'pending': f.add("secondary_pending")
        if m['sstat'] == 'unavailable': f.add("secondary_unavailable_or_missing")
        if m['pstat'] == 'confirmed' and m['n'] == 0: f.add("zero_outcomes_cpo_undefined")
        if m['sstat'] == 'confirmed' and m['num'] == 0: f.add("secondary_measured_zero")
        if m['sstat'] == 'confirmed' and m['den'] is not None and m['den'] < 20: f.add("secondary_small_denominator_lt20")
        if m['sstat'] == 'confirmed' and abs(100.0 * m['num'] - float(r['secondary_limit_pct']) * m['den']) < 1e-9: f.add("secondary_exact_threshold")
        if m['sstat'] == 'unavailable' and m['den'] == 0: f.add("secondary_zero_denominator")
    # eligibility of leaders
    passing_all = [(m['cpo'], k) for k, m in mets.items() if m['meets'] is True and m['cpo'] is not None]
    passing_el = [(cp, k) for cp, k in passing_all if k[0] in elig]
    if passing_all and passing_el and min(passing_all)[0] < min(passing_el)[0] - 1e-12 and min(passing_all)[1][0] not in elig: f.add("cheapest_passing_is_ineligible_scope")
    el_cells = [(m['cpo'], k) for k, m in mets.items() if k[0] in elig and m['cpo'] is not None]
    if el_cells and passing_el and min(el_cells)[0] < min(passing_el)[0] - 1e-12: f.add("cheapest_eligible_fails_or_unknown_limit")
    el_n = [(m['n'], k) for k, m in mets.items() if k[0] in elig and m['n'] is not None]
    all_n = [(m['n'], k) for k, m in mets.items() if m['n'] is not None]
    if el_n and all_n and max(all_n)[0] > max(el_n)[0]: f.add("volume_leader_in_ineligible_scope")
    if not passing_el: f.add("no_eligible_passing_cell")
    cp_vals = sorted(round(cp, 6) for cp, _ in passing_el)
    if len(cp_vals) >= 2 and cp_vals[0] == cp_vals[1]: f.add("tie_best_cpo_among_eligible_passing")
    # min-evidence clause
    mm = re.search(r"Require at least (\d+) confirmed outcomes", r['question'])
    if mm:
        n_req = int(mm.group(1)); f.add("min_evidence_clause")
        if any(m['n'] is not None and m['n'] < n_req for k, m in mets.items() if k[0] in elig and m['meets'] is True): f.add("min_evidence_binds_on_passing_cell")
    # stale deliveries
    for k, c in cells.items():
        for x in c['deliveries']:
            if (dt.date.fromisoformat(asof) - dt.date.fromisoformat(x['d']['delivery_date'])).days > 180: f.add("stale_delivery_over_180d")
    # referenced delivery
    for dm in re.findall(r"delivery_\d+", r['question']):
        f.add("question_references_delivery")
        if dm in peer_d: f.add("referenced_delivery_is_peer")
        elif dm not in d2case: f.add("referenced_delivery_not_found")
        else:
            cc, el, sid = d2case[dm]
            f.add("referenced_delivery_in_this_case_ineligible_scope" if cc == cid and not el else "referenced_delivery_in_this_case_eligible_scope" if cc == cid else "referenced_delivery_other_case")
    # request-level
    if r['objective'] == 'net_value' and not r['outcome_value_usd']: f.add("net_value_without_unit_value")
    if r['incentive_cost_usd']: f.add("incentive_cost_present")
    if B <= 0: f.add("budget_zero")
    if B < 60: f.add("budget_lt60")
    if r['secondary_operator'] == '>=': f.add("secondary_floor_operator_ge")
    # ab / video presence
    dids = [x['d']['delivery_id'] for c in cells.values() for x in c['deliveries']]
    ph = ",".join("?" * len(dids)) or "''"
    ab = q(c_, f"select * from ab_tests.ab_tests where delivery_id in ({ph})", dids)
    if ab:
        f.add("ab_test_present"); comps = collections.defaultdict(set)
        for a in ab: comps[a['comparison_id']].add(a['arm_id'])
        if any(len(v) < 2 for v in comps.values()): f.add("ab_test_missing_arm_in_case_scope")
        if any(a['reported_on'] > asof for a in ab): f.add("ab_test_reported_after_as_of")
        if any(sum(1 for a in ab if a['comparison_id'] == cm and a['arm_id'] == ar) > 1 for cm in comps for ar in comps[cm]): f.add("ab_arm_spans_multiple_deliveries")
    vid = q(c_, f"select * from video_segment_metrics.video_segment_metrics where delivery_id in ({ph})", dids)
    if vid:
        f.add("video_segments_present")
        if any(v['reported_on'] > asof for v in vid): f.add("video_segment_reported_after_as_of")
        if any(v['cta_clicks'] is None for v in vid): f.add("video_cta_clicks_null")
    ads = q(c_, f"select distinct a.* from ads.ads a join delivery_report.delivery_report d using(ad_id) where d.delivery_id in ({ph})", dids)
    if any(a['media_path'] == '' for a in ads): f.add("ad_without_media")
    if any(a['media_path'].endswith('.mp4') for a in ads): f.add("video_ad_in_case")
    if any(a['ad_copy'] is None for a in ads): f.add("ad_copy_null")
    if any(a['cta'] is None for a in ads): f.add("ad_cta_null")
    flags[cid] = sorted(f)
json.dump(flags, open(os.path.join(os.path.dirname(__file__), "..", "raw", "edge_flags.json"), "w"), indent=0)
cnt = {"SCORED": collections.Counter(), "SAMPLE": collections.Counter()}; ex = collections.defaultdict(list)
for cid, f in flags.items():
    g = "SAMPLE" if cid in sample else "SCORED"
    for x in f: cnt[g][x] += 1; (ex[x].append(cid) if g == "SCORED" and len(ex[x]) < 3 else None)
names = sorted(set(cnt["SCORED"]) | set(cnt["SAMPLE"]))
print(f"{'flag':50s} scored sample  examples")
for n in sorted(names, key=lambda x: -cnt['SCORED'][x]): print(f"{n:50s} {cnt['SCORED'][n]:5d} {cnt['SAMPLE'][n]:5d}  {ex[n]}")
