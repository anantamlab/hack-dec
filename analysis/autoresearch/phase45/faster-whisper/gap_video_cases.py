"""Gap step 2: p4.1 harness-v2 verdicts of the dev cases with an MP4 ad in scope. Run from repo root;
argument: output path for the case list."""
import sqlite3,json,ast,collections,sys
R='C:/Users/arsat/OneDrive/Desktop/hack-dec/wt-audit/runs'
dev=set(json.load(open('analysis/audit_b0/split.json'))['dev'])
cs=sqlite3.connect('dataset/case_scopes.sqlite')
case_sc=collections.defaultdict(set)
for s,c in cs.execute('select scope_id,case_id from case_scopes where case_id is not null'): case_sc[c].add(s)
dr=sqlite3.connect('dataset/delivery_report.sqlite'); lim=sqlite3.connect('dataset/ad_limits.sqlite')
ads=dict(sqlite3.connect('dataset/ads.sqlite').execute('select ad_id,media_path from ads'))
sc_ads=collections.defaultdict(set)
for s,a in dr.execute('select scope_id,ad_id from delivery_report'): sc_ads[s].add(a)
for s,a in lim.execute('select scope_id,ad_id from ad_limits'): sc_ads[s].add(a)
vid_cases=set()
for c in dev:
  if any((ads.get(a) or '').endswith('.mp4') for s in case_sc[c] for a in sc_ads[s]): vid_cases.add(c)
print('dev cases with an mp4 ad in scope:',len(vid_cases),'of',len(dev))
for run in ['int-p41-1-d','int-p41-2-d']:
  ev={e['case_id']:e for e in json.load(open(f'{R}/{run}/evaluation.json'))}
  cnt=collections.Counter(); bad=[]
  for c in vid_cases:
    e=ev[c]; m=ast.literal_eval(e['metrics']) if isinstance(e['metrics'],str) else e['metrics']
    cnt[(e['verdict'],m.get('v2_verdict'))]+=1
    if m.get('v2_regret',0) or m.get('v2_verdict')!='correct' or e['verdict']=='fail': bad.append((c,e['verdict'],m.get('v2_verdict'),m.get('v2_regret')))
  print(run,dict(cnt),'non-correct/regret:',bad)
json.dump(sorted(vid_cases,key=lambda x:int(x.split('_')[1])),open(sys.argv[1],'w'))
