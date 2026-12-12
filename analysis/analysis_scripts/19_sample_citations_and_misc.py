"""(a) Verify every source_id cited in sample_output exists, and is visible at as_of. (b) rounding-sensitive threshold cases. (c) non-English copy/locale."""
import sys, os, re, csv, json, collections; sys.path.insert(0, os.path.dirname(__file__))
from evidence import *
c_ = con(); req = {r['case_id']: r for r in requests(True)}
out = list(csv.DictReader(open(os.path.join(DS, "sample_output.csv"), encoding="utf-8", newline="")))
TAB = {"outcome-report": ("outcome_reports.outcome_reports", "report_id", "reported_on"), "secondary-report": ("secondary_reports.secondary_reports", "report_id", "reported_on"),
       "video-segment": ("video_segment_metrics.video_segment_metrics", "segment_report_id", "reported_on"), "ad-limit": ("ad_limits.ad_limits", "limit_id", "effective_on"),
       "delivery": ("delivery_report.delivery_report", "delivery_id", "delivery_date"), "scope": ("case_scopes.case_scopes", "scope_id", None), "ad": ("ads.ads", "ad_id", None), "ab-test": ("ab_tests.ab_tests", "comparison_id", "reported_on")}
cnt = collections.Counter(); bad = []; refs_per = []
for r in out:
    cid = r['case_id']; asof = req[cid]['as_of']; refs = json.loads(r['evidence_refs_json']); refs_per.append(len(refs))
    for e in refs:
        sid = e['source_id']; m = re.match(r"([a-z\-]+)_\d+$", sid)
        if sid == cid: cnt["case_id"] += 1; continue
        if not m or m.group(1) not in TAB: cnt["unrecognized_prefix"] += 1; bad.append((cid, sid, "prefix")); continue
        t, k, dcol = TAB[m.group(1)]
        row = q(c_, f"select * from {t} where {k}=?", (sid,))
        if not row: cnt["missing_in_db"] += 1; bad.append((cid, sid, "missing")); continue
        cnt[m.group(1) + " ok"] += 1
        if dcol and row[0][dcol] > asof: cnt["CITES_FUTURE_ROW"] += 1; bad.append((cid, sid, "future", row[0][dcol], asof))
print("citation checks:", dict(cnt)); print("issues:", bad[:10]); print("refs per case min/med/max:", min(refs_per), sorted(refs_per)[len(refs_per)//2], max(refs_per))
# (b) rounding sensitivity: rate within 0.005pp of threshold but not equal; or round-to-integer flips
near = []; eq = []
for r in requests() + requests(True):
    scopes, cells, lim = case_cells(r)
    for k, cell in cells.items():
        m = cell_metrics(cell, r)
        if m['rate'] is None: continue
        thr = float(r['secondary_limit_pct'])
        if abs(m['rate'] - thr) < 1e-9: eq.append((r['case_id'], k))
        elif abs(m['rate'] - thr) < 0.05: near.append((r['case_id'], k, round(m['rate'], 4), thr))
        # round-to-whole flip
        if (round(m['rate']) <= thr) != (m['rate'] <= thr) and r['secondary_operator'] == '<=': near.append((r['case_id'], k, "ROUND_FLIP", round(m['rate'], 3), thr))
print("exact-equality cells:", len(eq), "cases:", len({e[0] for e in eq}), "| near-threshold(<0.05pp) or whole-number-rounding flips:", len(near)); print(near[:6])
# (c) language
con_ = c_
non_en = q(con_, "select scope_id, case_id, language from case_scopes.case_scopes where language is not null and language not like 'en%'")
print("scopes with non-English locale:", len(non_en), collections.Counter(x['language'] for x in non_en))
ads = q(con_, "select ad_id, ad_copy from ads.ads where ad_copy is not null")
nonlat = [a['ad_id'] for a in ads if re.search(r"[ऀ-ॿఀ-౿぀-ヿ가-힯一-鿿]", a['ad_copy'])]
print("ads with non-Latin script copy:", len(nonlat), nonlat[:6])
es = [a['ad_id'] for a in ads if re.search(r"\b(para|tu|compra|envío|gratis|hoy|con)\b", a['ad_copy'], re.I)]
print("ads w/ likely Spanish words:", len(es), es[:6])
