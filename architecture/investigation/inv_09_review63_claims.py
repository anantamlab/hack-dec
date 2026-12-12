"""Verification of claims made in the second independent review (Astra 6.3). Read-only."""
from _h import *
import collections, csv, hashlib
R = reqs(); S = reqs(True); c = con()

def show_q(cid, n=1500):
    r = R.get(cid) or S[cid]
    print(f"== {cid} as_of={r['as_of']} deadline={r['decision_deadline']} budget={r['budget_usd']} label={LABELS.get(cid)}")
    print("  Q:", r["question"][:n])
    return r

# (a) Finding 1: cases 642/643, worst-case authorization and the two named reports.
for cid in ["case_642", "case_643"]:
    r = show_q(cid)
    rows = q(c, """select s.report_id, s.delivery_id, d.scope_id, d.ad_id, s.metric, s.numerator, s.denominator, s.window_days, s.reported_on, s.settles_on
                   from secondary_reports.secondary_reports s join delivery_report.delivery_report d using(delivery_id)
                   join case_scopes.case_scopes cs using(scope_id) where cs.case_id=? order by s.delivery_id, s.metric, s.reported_on""", (cid,))
    for x in rows:
        vis = "visible" if x["reported_on"] <= r["as_of"] else "FUTURE"
        print("  ", vis, dict(x))
# How many scored cases have a visible latest secondary row (request metric) with NULL numerator and non-NULL denominator on an eligible scope?
pend = collections.Counter(); bounded = collections.Counter()
for cid, r in R.items():
    rows = q(c, """select s.delivery_id, s.numerator, s.denominator, s.reported_on from secondary_reports.secondary_reports s
                   join delivery_report.delivery_report d using(delivery_id) join case_scopes.case_scopes cs using(scope_id)
                   where cs.case_id=? and cs.eligible=1 and s.metric=? and s.reported_on<=? order by s.reported_on""", (cid, r["secondary_metric"], r["as_of"]))
    latest = {}
    for x in rows: latest[x["delivery_id"]] = x
    if any(x["numerator"] is None and x["denominator"] is not None for x in latest.values()):
        pend[LABELS[cid]] += 1
        ql = r["question"].lower()
        if any(w in ql for w in ["worst case", "worst-case", "unresolved", "at most", "upper bound", "adjudicat", "even if"]):
            bounded[LABELS[cid]] += 1
print("== scored cases with a latest visible NULL-numerator secondary row on an eligible scope:", sum(pend.values()), dict(pend))
print("== of these, request text has bounding wording (count only, not a routing rule):", sum(bounded.values()), dict(bounded))

# (b) Finding 3: equal segment-window unions on distinct media paths.
segs = q(c, """select v.delivery_id, d.ad_id, a.media_path, min(v.segment_start_ms) lo, max(v.segment_end_ms) hi,
               group_concat(distinct v.segment_start_ms || '-' || v.segment_end_ms) parts
               from video_segment_metrics.video_segment_metrics v join delivery_report.delivery_report d using(delivery_id)
               join ads.ads a using(ad_id) group by v.delivery_id""")
by_win = collections.defaultdict(set); by_path = collections.defaultdict(set)
for x in segs:
    key = tuple(sorted(set(x["parts"].split(","))))
    by_win[(x["lo"], x["hi"], key)].add(x["media_path"]); by_path[x["media_path"]].add((x["lo"], x["hi"]))
multi = {k: v for k, v in by_win.items() if len(v) > 1}
print("== deliveries with segments:", len(segs), "| distinct window sets:", len(by_win), "| window sets on more than one media path:", len(multi))
for (lo, hi, _), paths in sorted(multi.items()):
    hs = []
    for p in sorted(paths):
        fp = os.path.join(ROOT, "dataset", p) if not os.path.isabs(p) else p
        hs.append((p[-40:], hashlib.sha256(open(fp, "rb").read()).hexdigest()[:12] if os.path.exists(fp) else "missing"))
    print("  ", lo, hi, hs)
print("== media paths used by more than one window:", sum(len(v) > 1 for v in by_path.values()), "of", len(by_path))
ads = q(c, "select media_path, count(*) n from ads.ads where media_path is not null and media_path<>'' group by media_path having n>1")
print("== media paths shared by more than one ad:", len(ads))

# (c) Finding 2: case_91 rollout-before-test wording; count of the same family.
show_q("case_91", 1800)
fam = collections.Counter(LABELS[cid] for cid, r in R.items() if "before" in r["question"].lower() and "test" in r["question"].lower())
print("== scored requests with both 'before' and 'test' (count only):", sum(fam.values()), dict(fam))

# (d) Finding 7: case_36 two contribution values in one request.
r = R["case_36"]; i = r["question"].find("$")
print("== case_36 text near first $:", r["question"][max(0, i - 300): i + 300])

# (e) Q2: sample primary statuses; funded sample cells; fits_deadline in samples.
st = collections.Counter(); fd = []
with open(os.path.join(ROOT, "dataset", "sample_output.csv"), encoding="utf-8", newline="") as f:
    for row in csv.DictReader(f):
        for m in json.loads(row["decision_metrics_json"]):
            st[(m.get("primary") or {}).get("status")] += 1
        if "fits_deadline" in row["comparisons_json"]: fd.append(row["case_id"])
        if row["case_id"] in ("case_636", "case_637"):
            print("  ", row["case_id"], "deadline:", S[row["case_id"]]["decision_deadline"], "| comparisons:", row["comparisons_json"][:420])
print("== sample primary status counts:", dict(st), "| samples emitting fits_deadline:", fd)
# Non-integer allocation amounts in samples.
ni = 0; tot = 0
with open(os.path.join(ROOT, "dataset", "sample_output.csv"), encoding="utf-8", newline="") as f:
    for row in csv.DictReader(f):
        for a in json.loads(row["allocations_json"]):
            tot += 1; ni += float(a["allocation_usd"]) != int(float(a["allocation_usd"]))
print("== sample allocations:", tot, "non-integer:", ni)

# (f) Arm labels and multi-delivery arms.
arms = q(c, "select comparison_id, arm_id, count(distinct delivery_id) n from ab_tests.ab_tests group by comparison_id, arm_id")
print("== comparisons:", len({a["comparison_id"] for a in arms}), "| distinct arm labels:", sorted({a["arm_id"] for a in arms}), "| arms with more than one delivery:", sum(a["n"] > 1 for a in arms))

# (g) Finding 5: completed comparisons visible in a case whose arms touch the case scopes; and equal-date conflicting versions (Q8).
dup = q(c, """select delivery_id, event, stage, reported_on, count(*) n, count(distinct coalesce(count,-1)) v from outcome_reports.outcome_reports
              group by delivery_id, event, stage, reported_on having n>1""")
print("== outcome rows with same delivery/event/stage/reported_on:", len(dup), "| with differing counts:", sum(d["v"] > 1 for d in dup))
dup2 = q(c, """select delivery_id, metric, reported_on, count(*) n, count(distinct coalesce(numerator,-1) || '/' || coalesce(denominator,-1)) v
               from secondary_reports.secondary_reports group by delivery_id, metric, reported_on having n>1""")
print("== secondary rows with same delivery/metric/reported_on:", len(dup2), "| with differing values:", sum(d["v"] > 1 for d in dup2))
dup3 = q(c, "select * from ad_limits.sqlite_master where type='table'")
t = dup3[0]["name"]; cols = [x["name"] for x in q(c, f"pragma ad_limits.table_info({t})")]
dup4 = q(c, f"select scope_id, ad_id, effective_on, reported_on, count(*) n, count(distinct coalesce(max_spend_usd,-1)) v from ad_limits.{t} group by scope_id, ad_id, effective_on, reported_on having n>1")
print("== ad limit rows with same scope/ad/effective_on/reported_on:", len(dup4), "| with differing caps:", sum(d["v"] > 1 for d in dup4), "| columns:", cols)

# (h) Finding 3 with the reviewer's method: merged interval union per delivery.
rows = q(c, """select v.delivery_id, a.media_path, v.segment_start_ms s, v.segment_end_ms e from video_segment_metrics.video_segment_metrics v
              join delivery_report.delivery_report d using(delivery_id) join ads.ads a using(ad_id) order by v.delivery_id, s""")
by = collections.defaultdict(list); path = {}
for x in rows: by[x["delivery_id"]].append((x["s"], x["e"])); path[x["delivery_id"]] = x["media_path"]
un = collections.defaultdict(set)
for d, iv in by.items():
    m = []
    for s, e in sorted(iv):
        if m and s <= m[-1][1]: m[-1] = (m[-1][0], max(m[-1][1], e))
        else: m.append((s, e))
    un[tuple(m)].add(path[d])
print("== distinct merged unions:", len(un), "| unions on more than one media path:", sorted(k for k, v in un.items() if len(v) > 1))

# (i) Sample status shapes; integer caps and budgets (whole-dollar policy).
z = collections.Counter()
with open(os.path.join(ROOT, "dataset", "sample_output.csv"), encoding="utf-8", newline="") as f:
    for row in csv.DictReader(f):
        for m in json.loads(row["decision_metrics_json"]):
            s = m.get("secondary") or {}
            z[(s.get("status"), "null" if s.get("value") is None else "num", str(s.get("meets_limit")))] += 1
print("== sample secondary (status, value, meets_limit):", dict(z))
ni = q(c, "select count(*) n from ad_limits.ad_limits where max_spend_usd is not null and max_spend_usd<>cast(max_spend_usd as integer)")[0]["n"]
ns = q(c, "select count(*) n from case_scopes.case_scopes where max_spend_usd is not null and max_spend_usd<>cast(max_spend_usd as integer)")[0]["n"]
nb = sum(float(r["budget_usd"]) != int(float(r["budget_usd"])) for r in R.values())
print("== non-integer values: ad limit caps", ni, "| scope caps", ns, "| scored budgets", nb)
