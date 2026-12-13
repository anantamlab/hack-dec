# r2 helper: print the submitted row of one case (step B only).
import csv, json, sys
csv.field_size_limit(10**9)
p = 'C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26/runs/b0-full-muse-01/output.csv'
for r in csv.DictReader(open(p, encoding='utf-8')):
    if r['case_id'] == sys.argv[1]:
        for k, v in r.items():
            if k.endswith('_json'):
                try:
                    print(f'--{k}:'); [print('  ', json.dumps(x, ensure_ascii=False)) for x in json.loads(v)]
                except Exception as e: print(k, 'PARSE ERROR', e, v[:300])
            else: print(f'--{k}: {v}')
