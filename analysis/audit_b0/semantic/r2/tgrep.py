# r2 helper: grep a trace for a pattern, print kind/name and snippets.
import json, sys, re
p = f'C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26/runs/b0-full-muse-01/traces/{sys.argv[1]}.jsonl'
pat = re.compile(sys.argv[2], re.I); w = int(sys.argv[3]) if len(sys.argv) > 3 else 150
for i, l in enumerate(open(p, encoding='utf-8')):
    d = json.loads(l); s = json.dumps(d, ensure_ascii=False).replace('\\n', ' ')
    for m in list(pat.finditer(s))[:4]:
        print(i, d.get('kind'), d.get('name'), '...', s[max(0, m.start()-w):m.end()+w], '\n')
