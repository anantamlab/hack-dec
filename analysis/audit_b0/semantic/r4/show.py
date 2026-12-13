import csv, json, sys
csv.field_size_limit(10**9)
rows = {r['case_id']: r for r in csv.DictReader(open('C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26/runs/b0-full-muse-01/output.csv', encoding='utf-8'))}
for c in sys.argv[1:]:
    r = rows[c]
    print('#####', c)
    for d in json.loads(r['decision_metrics_json']):
        p, s = d.get('primary') or {}, d.get('secondary') or {}
        print('DM', d.get('ad_variant_id'), (d.get('scope') or {}).get('scope_id'), '| P', p.get('name'), p.get('value'), p.get('status'), '| S', s.get('name'), s.get('value'), s.get('status'), s.get('operator'), s.get('limit'), s.get('meets_limit'), '| extra', {k: v for k, v in d.items() if k not in ('ad_variant_id', 'scope', 'primary', 'secondary')}, {k: v for k, v in s.items() if k not in ('name','value','unit','status','operator','limit','meets_limit')})
    for x in json.loads(r['creative_recommendations_json']):
        print('CR', json.dumps(x, ensure_ascii=True))
    for x in json.loads(r['comparisons_json']):
        print('CMP', json.dumps(x, ensure_ascii=True))
    print('EV', [(e.get('source_id'), e.get('detail')[:90]) for e in json.loads(r['evidence_refs_json'])])
    print('RAT', r['rationale'].encode('ascii', 'replace').decode())
