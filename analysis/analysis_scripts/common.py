"""Shared read-only loaders. All DBs opened with mode=ro so the dataset stays immutable."""
import sqlite3, csv, os
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DS = os.path.join(ROOT, "dataset")
def db(name):
    con = sqlite3.connect(f"file:{os.path.join(DS, name + '.sqlite')}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con
def attach_all():
    """One in-memory connection with every DB attached read-only under its own schema name."""
    con = sqlite3.connect("file::memory:", uri=True); con.row_factory = sqlite3.Row
    for n in ["ab_tests","ad_limits","ads","case_scopes","delivery_report","outcome_reports","secondary_reports","video_segment_metrics"]:
        con.execute(f"attach database 'file:{os.path.join(DS, n + '.sqlite').replace(os.sep, '/')}?mode=ro' as {n}")
    return con
def requests(sample=False):
    f = "sample_marketing_requests.csv" if sample else "marketing_requests.csv"
    return list(csv.DictReader(open(os.path.join(DS, f), encoding="utf-8", newline="")))
def q(con, sql, args=()):
    return [dict(r) for r in con.execute(sql, args)]
def show(rows, maxw=60, limit=None):
    rows = rows[:limit] if limit else rows
    for r in rows:
        print(" | ".join(f"{k}={str(v)[:maxw]}" for k, v in r.items()))
