# r2 helper: dump all dataset rows for one case (no output.csv, no evaluation).
import sqlite3, csv, sys, os, glob, re
M = 'C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26/dataset'
cid = sys.argv[1]
def db(n):
    return sqlite3.connect(f'file:{M}/{n}.sqlite?mode=ro', uri=True)
req = [r for r in csv.DictReader(open(f'{M}/marketing_requests.csv', encoding='utf-8')) if r['case_id'] == cid][0]
asof = req['as_of']
for k, v in req.items(): print(f'{k}: {v}')
print('== BRIEF')
for f in glob.glob(f'{M}/campaign_briefs/*.md'):
    t = open(f, encoding='utf-8').read()
    if req['campaign_id'] in t:
        print(os.path.basename(f)); print(t.strip())
def late(d): return ' **AFTER_ASOF**' if d and d[:10] > asof[:10] else ''
print('== SCOPES')
sc = db('case_scopes')
scopes = sc.execute('select * from case_scopes where case_id=?', (cid,)).fetchall()
cols = [d[0] for d in sc.execute('select * from case_scopes limit 0').description]
for s in scopes: print(dict(zip(cols, s)))
sids = [s[0] for s in scopes]
q = ','.join('?'*len(sids))
dr = db('delivery_report')
dcols = [d[0] for d in dr.execute('select * from delivery_report limit 0').description]
dels = dr.execute(f'select * from delivery_report where scope_id in ({q}) order by scope_id, ad_id', sids).fetchall()
print('== DELIVERIES')
for d in dels: print(dict(zip(dcols, d)), late(d[2]))
dids = [d[0] for d in dels]; adids = sorted(set(d[-1] for d in dels))
qd = ','.join('?'*len(dids))
print('== OUTCOMES')
for r in db('outcome_reports').execute(f'select delivery_id,event,stage,count,reported_on,settles_on,measurement_definition,report_id from outcome_reports where delivery_id in ({qd}) order by delivery_id,event,reported_on', dids):
    print(r, late(r[4]))
print('== SECONDARY')
for r in db('secondary_reports').execute(f'select delivery_id,metric,numerator,denominator,window_days,reported_on,settles_on,report_id from secondary_reports where delivery_id in ({qd}) order by delivery_id,metric,reported_on', dids):
    print(r, late(r[5]))
print('== AD_LIMITS')
for r in db('ad_limits').execute(f'select limit_id,scope_id,ad_id,max_spend_usd,remaining_capacity,effective_on,reported_on,reason from ad_limits where scope_id in ({q}) order by scope_id,ad_id,effective_on', sids):
    print(r, late(r[5]) or late(r[6]))
print('== AB_TESTS')
for r in db('ab_tests').execute(f'select * from ab_tests where delivery_id in ({qd}) order by comparison_id,arm_id', dids):
    print(r, late(r[6]))
print('== VIDEO_SEGMENTS')
for r in db('video_segment_metrics').execute(f'select * from video_segment_metrics where delivery_id in ({qd}) order by delivery_id,segment_start_ms', dids):
    print(r, late(r[7]))
print('== ADS')
ad = db('ads')
for r in ad.execute(f"select ad_id,ad_source,brand,cta,media_path,ad_copy from ads where ad_id in ({','.join('?'*len(adids))})", adids):
    print(r)
print('== PEER ADS same campaign')
for r in ad.execute("select ad_id,brand,cta,media_path,ad_copy from ads where campaign_id=? and ad_source='peer'", (req['campaign_id'],)):
    print(r)
