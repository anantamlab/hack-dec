import csv, json, sys
csv.field_size_limit(10**9)
O = "C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26/runs/b0-full-muse-01/output.csv"
cases = sys.argv[1].split(','); mode = sys.argv[2] if len(sys.argv) > 2 else 'alloc'
for r in csv.DictReader(open(O, encoding='utf-8')):
    if r['case_id'] not in cases: continue
    if mode == 'alloc':
        a = json.loads(r['allocations_json'])
        print(r['case_id'], [(x.get('ad_variant_id'), x.get('scope', {}).get('scope_id'), x.get('allocation_usd')) for x in a], 'unalloc', r['unallocated_budget_usd'])
    else:
        print('=====', r['case_id'])
        for k in ['decision_metrics_json', 'creative_recommendations_json', 'comparisons_json', 'evidence_refs_json', 'rationale']:
            v = r[k]
            if k.endswith('_json'):
                v = json.dumps(json.loads(v), ensure_ascii=False, separators=(',', ':'))
            print('--', k, len(v)); print(v[:int(sys.argv[3]) if len(sys.argv) > 3 else 3000])
