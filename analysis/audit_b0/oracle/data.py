"""Read-only loader for the raw dataset (no agent, evaluator or run files)."""
import csv, sqlite3, os, re, glob, json
from collections import defaultdict

M = "C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26"
D = M + "/dataset"


def _rows(db, table):
    c = sqlite3.connect(f"file:{D}/{db}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    out = [dict(r) for r in c.execute(f"select * from {table}")]
    c.close()
    return out


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


class Data:
    def __init__(self):
        self.ads = {r["ad_id"]: r for r in _rows("ads.sqlite", "ads")}
        self.scopes = {r["scope_id"]: r for r in _rows("case_scopes.sqlite", "case_scopes")}
        self.deliveries = {r["delivery_id"]: r for r in _rows("delivery_report.sqlite", "delivery_report")}
        self.outcomes = _rows("outcome_reports.sqlite", "outcome_reports")
        self.secondary = _rows("secondary_reports.sqlite", "secondary_reports")
        self.limits = _rows("ad_limits.sqlite", "ad_limits")
        self.ab = _rows("ab_tests.sqlite", "ab_tests")
        self.video = _rows("video_segment_metrics.sqlite", "video_segment_metrics")
        self.scopes_by_case = defaultdict(list)
        for s in self.scopes.values():
            if s["case_id"]:
                self.scopes_by_case[s["case_id"]].append(s)
        self.del_by_scope = defaultdict(list)
        for d in self.deliveries.values():
            self.del_by_scope[d["scope_id"]].append(d)
        self.out_by_del = defaultdict(list)
        for r in self.outcomes:
            self.out_by_del[r["delivery_id"]].append(r)
        self.sec_by_del = defaultdict(list)
        for r in self.secondary:
            self.sec_by_del[r["delivery_id"]].append(r)
        self.lim_by_key = defaultdict(list)
        for r in self.limits:
            self.lim_by_key[(r["scope_id"], r["ad_id"])].append(r)
        self.ab_by_del = defaultdict(list)
        self.ab_by_cmp = defaultdict(list)
        for r in self.ab:
            self.ab_by_del[r["delivery_id"]].append(r)
            self.ab_by_cmp[r["comparison_id"]].append(r)
        self.vid_by_del = defaultdict(list)
        for r in self.video:
            self.vid_by_del[r["delivery_id"]].append(r)
        self.requests = {r["case_id"]: r for r in read_csv(D + "/marketing_requests.csv")}
        self.samples = {r["case_id"]: r for r in read_csv(D + "/sample_marketing_requests.csv")}
        self.sample_out = {r["case_id"]: r for r in read_csv(D + "/sample_output.csv")}
        self.briefs = {}
        for p in glob.glob(D + "/campaign_briefs/*.md"):
            t = open(p, encoding="utf-8").read()
            m = re.search(r"Campaign ID\*\*\s*`(campaign_\d+)`", t)
            if m:
                self.briefs[m.group(1)] = t
        # all source ids with their visibility date (reported_on / delivery_date)
        self.source_dates = {}
        for r in self.outcomes:
            self.source_dates[r["report_id"]] = r["reported_on"]
        for r in self.secondary:
            self.source_dates[r["report_id"]] = r["reported_on"]
        for r in self.limits:
            self.source_dates[r["limit_id"]] = r["reported_on"]
        for r in self.video:
            self.source_dates[r["segment_report_id"]] = r["reported_on"]
        for r in self.ab:
            self.source_dates[r["comparison_id"]] = r["reported_on"]
            self.source_dates[r["arm_id"]] = r["reported_on"]
        for d in self.deliveries.values():
            self.source_dates[d["delivery_id"]] = d["delivery_date"]
        for k in list(self.ads) + list(self.scopes):
            self.source_dates[k] = None

    def req(self, cid):
        return self.requests.get(cid) or self.samples.get(cid)


def dump_case(data, cid, as_of_filter=False):
    r = data.req(cid)
    lines = [f"{cid} {r['campaign_id']} as_of={r['as_of']} dl={r['decision_deadline']} B={r['budget_usd']} obj={r['objective']} ev={r['success_event']} val={r['outcome_value_usd']} inc={r['incentive_cost_usd']} sec={r['secondary_metric']}{r['secondary_operator']}{r['secondary_limit_pct']}",
             "Q: " + r["question"]]
    for s in sorted(data.scopes_by_case[cid], key=lambda s: s["scope_id"]):
        lines.append(f" SCOPE {s['scope_id']} elig={s['eligible']} cap={s['max_spend_usd']} {s['country']}/{s['region']}/{s['audience']}/{s['platform']}/{s['channel']}/{s['device']}/{s['os']}/{s['language']}/{s['age_band']}")
        for d in sorted(data.del_by_scope[s["scope_id"]], key=lambda d: d["delivery_id"]):
            lines.append(f"  DEL {d['delivery_id']} {d['ad_id']} {d['delivery_date']} imp={d['impressions']} clk={d['clicks']} int={d['interactions']} vs={d['video_starts']} spend={d['spend_usd']}")
            for o in sorted(data.out_by_del[d["delivery_id"]], key=lambda o: (o['event'], o['reported_on'])):
                lines.append(f"   OUT {o['report_id']} {o['event']}[{o['stage']}] n={o['count']} rep={o['reported_on']} settles={o['settles_on']} def={o['measurement_definition']}")
            for o in sorted(data.sec_by_del[d["delivery_id"]], key=lambda o: (o['metric'], o['reported_on'])):
                lines.append(f"   SEC {o['report_id']} {o['metric']} {o['numerator']}/{o['denominator']} w={o['window_days']} rep={o['reported_on']} settles={o['settles_on']}")
            for o in data.ab_by_del[d["delivery_id"]]:
                lines.append(f"   AB {o['comparison_id']} {o['arm_id']} rep={o['reported_on']} method={o['assignment_method']} changed={o['changed_element']} fixed={o['held_fixed']}")
            vs = data.vid_by_del[d["delivery_id"]]
            if vs:
                lines.append(f"   VID {len(vs)} segs " + "; ".join(f"{v['segment_report_id']} {v['segment_start_ms']}-{v['segment_end_ms']} {v['playbacks_at_start']}->{v['playbacks_at_end']} cta={v['cta_clicks']} rep={v['reported_on']}" for v in vs))
        ads = {d['ad_id'] for d in data.del_by_scope[s['scope_id']]}
        for a in sorted(ads):
            for l in sorted(data.lim_by_key[(s['scope_id'], a)], key=lambda l: l['effective_on']):
                lines.append(f"  LIM {l['limit_id']} {a} max={l['max_spend_usd']} rem={l['remaining_capacity']} eff={l['effective_on']} rep={l['reported_on']} reason={l['reason']}")
    return "\n".join(lines)


if __name__ == "__main__":
    import sys
    d = Data()
    for cid in sys.argv[1:]:
        print(dump_case(d, cid))
        if cid in d.sample_out:
            so = d.sample_out[cid]
            print(" GOLD alloc=", so["allocations_json"], "unalloc=", so["unallocated_budget_usd"])
