"""Heuristic scan (Track C, H1): dev cases whose B0 proposed test varies an element named in the in-force limit text of a funded cell. Usage: python scanprop.py <output.csv>"""
import csv,json,sqlite3,sys,re
csv.field_size_limit(10**9)
D='C:/Users/arsat/OneDrive/Desktop/hack-dec/wt-track-c-safety/dataset/'
dev=set(json.load(open('C:/Users/arsat/OneDrive/Desktop/hack-dec/wt-track-c-safety/analysis/audit_b0/split.json'))['dev'])
sc=sqlite3.connect(D+'case_scopes.sqlite'); s2c=dict(sc.execute('select scope_id,case_id from case_scopes'))
al=sqlite3.connect(D+'ad_limits.sqlite')
rq={r['case_id']:r for r in csv.DictReader(open(D+'marketing_requests.csv',encoding='utf-8'))}
B={r['case_id']:r for r in csv.DictReader(open(sys.argv[1],encoding='utf-8'))}
LIM=list(al.execute('select limit_id,scope_id,ad_id,effective_on,reported_on,reason from ad_limits'))
KW={'cta':r'\bcta\b|button','copy':r'copy|headline|caption|language|english|telugu|hindi|spanish','image':r'image|still|photo|render|thumbnail|cover','video':r'opening|footage|shot|scene|cut|frame|segment'}
n=0
for c in sorted(dev):
  b=B.get(c)
  if not b: continue
  p=[p for p in json.loads(b['comparisons_json'] or '[]') if p.get('status')=='proposed']
  if not p: continue
  n+=1
  asof=rq[c]['as_of']; best={}
  for lid,sid,ad,eff,rep,reason in LIM:
    if s2c.get(sid)==c and eff<=asof and rep<=asof:
      if (sid,ad) not in best or eff>best[(sid,ad)][1]: best[(sid,ad)]=(lid,eff,reason)
  funded={(a['scope']['scope_id'],a['ad_variant_id']) for a in json.loads(b['allocations_json'])}
  reasons=' '.join(best[k][2] for k in funded if k in best).lower()
  var=' '.join(' '.join(q.get('varied') or []) for q in p).lower()
  flag=[k for k,rx in KW.items() if re.search(rx,var) and re.search(r'(stay|remain|only|must|requires?|needs?)[^.]*('+rx+')',reasons)]
  if flag: print(c, flag, '| VAR:', var[:120], '| LIM:', reasons[:220])
print('dev cases with proposals', n)
