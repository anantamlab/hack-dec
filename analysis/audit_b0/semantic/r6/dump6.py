# r6 helper: dump one case's evidence. Marks rows dated after as_of with '!FUTURE'.
import sqlite3, csv, sys, os, glob, re
M = 'C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26/dataset/'
cid = sys.argv[1]
req = next(r for r in csv.DictReader(open(M+'marketing_requests.csv', encoding='utf-8')) if r['case_id'] == cid)
asof = req['as_of']
for k, v in req.items(): print(f'{k}: {v}')
def db(n): return sqlite3.connect(f'file:{M}{n}.sqlite?mode=ro', uri=True)
for f in glob.glob(M+'campaign_briefs/*.md'):
    t = open(f, encoding='utf-8').read()
    if re.search(r'`'+req['campaign_id']+r'`', t):
        print('--- BRIEF', os.path.basename(f)); print(t.strip())
def fut(d): return ' !FUTURE' if d and d[:10] > asof[:10] else ''
print('--- SCOPES')
sc = db('case_scopes').execute('select * from case_scopes where case_id=?', (cid,)).fetchall()
for r in sc: print(r)
sids = [r[0] for r in sc]
q = ','.join('?'*len(sids))
dl = db('delivery_report').execute(f'select * from delivery_report where scope_id in ({q}) order by scope_id,ad_id', sids).fetchall()
print('--- DELIVERIES (id,scope,date,impr,clicks,inter,vstarts,spend,ad)')
for r in dl: print(r, fut(r[2]))
dids = [r[0] for r in dl]; qd = ','.join('?'*len(dids))
ads = sorted({r[8] for r in dl})
print('--- ADS')
for r in db('ads').execute(f'select * from ads where ad_id in ({",".join("?"*len(ads))}) or (campaign_id=? and ad_source="peer")', ads+[req['campaign_id']]): print(r)
print('--- OUTCOMES (id,deliv,event,stage,count,reported,settles,def)')
for r in db('outcome_reports').execute(f'select * from outcome_reports where delivery_id in ({qd}) order by delivery_id,event,reported_on', dids): print(r, fut(r[5]))
print('--- SECONDARY (id,deliv,metric,num,den,win,reported,settles)')
for r in db('secondary_reports').execute(f'select * from secondary_reports where delivery_id in ({qd}) order by delivery_id,metric,reported_on', dids): print(r, fut(r[6]))
print('--- AD_LIMITS (id,scope,ad,max,remaining,effective,reported,reason)')
for r in db('ad_limits').execute(f'select * from ad_limits where scope_id in ({q}) order by scope_id,ad_id,effective_on', sids): print(r, fut(r[5]) or fut(r[6]))
print('--- AB_TESTS')
for r in db('ab_tests').execute(f'select * from ab_tests where delivery_id in ({qd}) order by comparison_id,arm_id', dids): print(r, fut(r[6]))
print('--- VIDEO SEGMENTS (id,deliv,start,end,pb_start,pb_end,cta,reported)')
for r in db('video_segment_metrics').execute(f'select * from video_segment_metrics where delivery_id in ({qd}) order by delivery_id,segment_start_ms', dids): print(r, fut(r[7]))
