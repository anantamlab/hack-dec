"""Gap step 1: ad_limits reasons with audio-related words, mapped to cases (dev flag). Run from repo root.
Note: 'mute' also matches 'commuter' (case_86 is a false positive)."""
import sqlite3,re,json
split=json.load(open('analysis/audit_b0/split.json'))
dev=set(split['dev'])
cs=sqlite3.connect('dataset/case_scopes.sqlite')
s2c=dict(cs.execute('select scope_id,case_id from case_scopes where case_id is not null'))
c=sqlite3.connect('dataset/ad_limits.sqlite')
pat=re.compile(r'silent|dialog|voice|spoken|speak|music|sound(?!gear)|audio|performer|interview|discussion|narrat|presenter|hear|jingle|song|mute|verbal|talk|cast-led|presents',re.I)
hits={}
for lid,sid,aid,r in c.execute('select limit_id,scope_id,ad_id,reason from ad_limits'):
  m=pat.findall(r)
  if m:
    case=s2c.get(sid)
    hits.setdefault((case, case in dev),set()).add((aid,tuple(sorted(set(x.lower() for x in m)))))
for k in sorted(hits, key=str): print(k, sorted(hits[k]))
print('dev cases:',sorted(k[0] for k in hits if k[1]))
