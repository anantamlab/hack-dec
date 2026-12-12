"""Read-only loader for the raw dataset (ported from analysis/audit_b0/oracle/data.py; the dataset folder is a parameter)."""
import csv, sqlite3, os, re, glob, json
from collections import defaultdict



def _rows(D, db, table):
    c = sqlite3.connect(f"file:{D}/{db}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    out = [dict(r) for r in c.execute(f"select * from {table}")]
    c.close()
    return out


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _opt_csv(path):
    return read_csv(path) if os.path.exists(path) else []


class Data:
    def __init__(self, dataset_dir):
        D = str(dataset_dir).replace("\\", "/")
        self.ads = {r["ad_id"]: r for r in _rows(D, "ads.sqlite", "ads")}
        self.scopes = {r["scope_id"]: r for r in _rows(D, "case_scopes.sqlite", "case_scopes")}
        self.deliveries = {r["delivery_id"]: r for r in _rows(D, "delivery_report.sqlite", "delivery_report")}
        self.outcomes = _rows(D, "outcome_reports.sqlite", "outcome_reports")
        self.secondary = _rows(D, "secondary_reports.sqlite", "secondary_reports")
        self.limits = _rows(D, "ad_limits.sqlite", "ad_limits")
        self.ab = _rows(D, "ab_tests.sqlite", "ab_tests")
        self.video = _rows(D, "video_segment_metrics.sqlite", "video_segment_metrics")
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
        self.requests = {r["case_id"]: r for r in _opt_csv(D + "/marketing_requests.csv")}
        self.samples = {r["case_id"]: r for r in _opt_csv(D + "/sample_marketing_requests.csv")}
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

