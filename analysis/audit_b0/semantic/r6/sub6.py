# r6 helper: print submitted row fields for a case (or allocations for all in batch)
import csv, sys, json
csv.field_size_limit(10**9)
O = 'C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26/runs/b0-full-muse-01/output.csv'
rows = {r['case_id']: r for r in csv.DictReader(open(O, encoding='utf-8'))}
if sys.argv[1] == 'alloc':
    for c in open(sys.argv[2]).read().split():
        r = rows[c]
        a = [(x.get('ad_variant_id'), (x.get('scope') or {}).get('scope_id'), x.get('allocation_usd')) for x in json.loads(r['allocations_json'])]
        print(c, a, 'unalloc', r['unallocated_budget_usd'])
else:
    r = rows[sys.argv[1]]
    for k in sys.argv[2:] or r.keys():
        v = r[k]
        try: v = json.dumps(json.loads(v), ensure_ascii=False, separators=(',', ':'))
        except Exception: pass
        print(f'### {k}\n{v}')
