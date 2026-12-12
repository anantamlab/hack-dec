"""Sensitivity of a simple greedy allocation to each evidence trap. ANALYSIS ONLY: a baseline planner (visible evidence,
eligible scopes, confirmed passing secondary, scope + ad caps) is perturbed by one 'naive mistake' at a time; we count
how many request-level allocations change. This quantifies how decision-relevant each trap is; it is not the agent."""
import sys, os, re, json, collections; sys.path.insert(0, os.path.dirname(__file__))
from evidence import *
c_ = con()
SPECIAL = r"full-budget alternative|complete block|No partial block|reservation price|contribution per qualifying|signed contribution"
def build(r, vis_asof=True):
    """cells with latest snapshot <= as_of (vis_asof) or latest overall (leaky)."""
    asof = r['as_of'] if vis_asof else "9999-12-31"
    scopes = {s['scope_id']: s for s in q(c_, "select * from case_scopes.case_scopes where case_id=?", (r['case_id'],))}
    dels = q(c_, "select d.* from delivery_report.delivery_report d join case_scopes.case_scopes s using(scope_id) where s.case_id=? order by delivery_id", (r['case_id'],))
    cells = collections.OrderedDict()
    for d in dels:
        cell = cells.setdefault((d['scope_id'], d['ad_id']), {"spend": 0.0, "n": 0, "num": 0, "den": 0, "pend": False, "missing_o": False, "missing_s": False, "spend_known": True, "pend_s": False, "cnt": 0})
        o = [x for x in q(c_, "select * from outcome_reports.outcome_reports where delivery_id=? and event=? and reported_on<=? order by reported_on", (d['delivery_id'], r['success_event'], asof))]
        s = [x for x in q(c_, "select * from secondary_reports.secondary_reports where delivery_id=? and metric=? and reported_on<=? order by reported_on", (d['delivery_id'], r['secondary_metric'], asof))]
        cell['spend'] += d['spend_usd']; cell['cnt'] += 1
        if not o: cell['missing_o'] = True
        elif o[-1]['count'] is None: cell['pend'] = True
        else: cell['n'] += o[-1]['count']
        if not s: cell['missing_s'] = True
        elif s[-1]['numerator'] is None: cell['pend_s'] = True
        else: cell['num'] += s[-1]['numerator']; cell['den'] += s[-1]['denominator']
    return scopes, cells
def limits(r, mode):
    asof = r['as_of']; out = {}
    for l in q(c_, "select l.* from ad_limits.ad_limits l join case_scopes.case_scopes s using(scope_id) where s.case_id=? order by l.effective_on, l.reported_on", (r['case_id'],)):
        if mode == "visible" and (l['effective_on'] > asof or l['reported_on'] > asof): continue
        if mode == "eff_only" and l['effective_on'] > asof: continue
        out[(l['scope_id'], l['ad_id'])] = l['max_spend_usd']
    return out
def plan(r, *, vis=True, elig=True, sec="strict", lim="visible", nullcap="unlimited", minev=True, objective_rank=True):
    scopes, cells = build(r, vis); B = float(r['budget_usd']); lmt = limits(r, lim) if lim != "none" else {}
    thr = float(r['secondary_limit_pct']); op = r['secondary_operator']
    mm = re.search(r"Require at least (\d+) confirmed outcomes", r['question']); nreq = int(mm.group(1)) if (mm and minev) else 0
    cand = []
    for (sid, aid), c in cells.items():
        s = scopes[sid]
        if elig and not s['eligible']: continue
        if c['missing_o'] or c['pend'] or c['n'] <= 0: continue
        if c['n'] < nreq: continue
        if sec == "strict":
            if c['missing_s'] or c['pend_s'] or c['den'] == 0: continue
            rate = 100.0 * c['num'] / c['den']
            if not ((rate <= thr) if op == "<=" else (rate >= thr)): continue
        elif sec == "optimistic_pending":
            if not (c['missing_s'] or c['pend_s']):
                if c['den'] == 0: continue
                rate = 100.0 * c['num'] / c['den']
                if not ((rate <= thr) if op == "<=" else (rate >= thr)): continue
        elif sec == "ignore": pass
        score = c['spend'] / c['n'] if r['objective'] == 'cost_per_outcome' else -c['n']
        cand.append((score, sid, aid))
    cand.sort(); rem = B; srem = {}
    for k, s in scopes.items():
        cp = s['max_spend_usd']
        srem[k] = (cp if cp is not None else (1e18 if nullcap == "unlimited" else 0.0)) if elig else 1e18
    res = []
    for score, sid, aid in cand:
        cap = min(rem, srem[sid], lmt.get((sid, aid), 1e18))
        if cap > 0: res.append((aid, sid, round(cap, 2))); rem -= cap; srem[sid] -= cap
    return tuple(sorted(res))
variants = {
 "no_asof_filter(leak: latest snapshots)": dict(vis=False),
 "ignore_eligibility": dict(elig=False),
 "ignore_secondary_limit": dict(sec="ignore"),
 "treat_pending_secondary_as_pass": dict(sec="optimistic_pending"),
 "ignore_ad_limits": dict(lim="none"),
 "ad_limits_effective_only(ignore reported_on)": dict(lim="eff_only"),
 "ad_limits_all_versions_latest(leak)": dict(lim="latest_any"),
 "null_scope_cap=>0 (unfundable)": dict(nullcap="zero"),
 "ignore_min_evidence_clause": dict(minev=False),
}
reqs = [r for r in requests() if r['objective'] in ("cost_per_outcome", "max_confirmed_outcomes") and not re.search(SPECIAL, r['question'])]
print("scored cases analysed:", len(reqs), "of", len(requests()))
base = {r['case_id']: plan(r) for r in reqs}
zero = [k for k, v in base.items() if not v]; 
tot = {k: sum(x[2] for x in v) for k, v in base.items()}
Bq = {r['case_id']: float(r['budget_usd']) for r in reqs}
print("baseline: zero allocation:", len(zero), "| partial (<budget):", sum(1 for k in base if 0 < tot[k] < Bq[k]), "| full:", sum(1 for k in base if tot[k] >= Bq[k] - 1e-9))
print("baseline alloc rows/case:", collections.Counter(len(v) for v in base.values()))
print("zero-allocation cases:", zero[:25])
res = {}
for name, kw in variants.items():
    chg = [r['case_id'] for r in reqs if plan(r, **kw) != base[r['case_id']]]
    res[name] = chg; print(f"{name:48s} changes {len(chg):4d}/{len(reqs)}  e.g. {chg[:4]}")
json.dump({"baseline": {k: list(v) for k, v in base.items()}, "changed": res}, open(os.path.join(os.path.dirname(__file__), "..", "raw", "planner_sensitivity.json"), "w"))
