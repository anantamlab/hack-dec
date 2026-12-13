"""Track C, H3: COMPARISON_STATUS_KEYS rejections per run (run from M/runs). Usage: python scan_comparison_keys.py [run ...]"""
import json,glob,collections,sys
runs=sys.argv[1:] or ['b0-full-muse-01','abl-on-1-s','abl-on-1-d','abl-on-2-s','abl-on-2-d','abl-off-1-s','abl-off-1-d','abl-off-2-s','abl-off-2-d','b0-samples-muse-02']
for run in runs:
    n=0; hit=0; extra=0; paths=collections.Counter(); withcmp=0; omitted_first=0
    for f in glob.glob(run+'/traces/*.jsonl'):
        L=[json.loads(l) for l in open(f,encoding='utf-8')]
        n+=1; h=0; first=True
        for e in L:
            if e.get('kind')=='assistant':
                for c in e.get('tool_calls') or []:
                    if c.get('name')=='submit_plan' and isinstance(c.get('arguments'),dict):
                        cs=(c['arguments'].get('plan') or {}).get('comparisons') or []
                        if first and cs:
                            withcmp+=1
                            if any(('finding' not in x and x.get('status')=='analyzed') or ('decision_rule' not in x and x.get('status')=='proposed') for x in cs if isinstance(x,dict)): omitted_first+=1
                        first=False
            if e.get('kind')=='tool' and e.get('name')=='submit_plan':
                r=e.get('result') or {}
                vs=[v for v in r.get('violations') or [] if v.get('code')=='COMPARISON_STATUS_KEYS']
                if vs and 'dry' not in str(r.get('status')): h+=1; paths.update(v['path'].split('.')[-1] for v in vs)
        if h: hit+=1; extra+=h
    print(run, 'cases',n,'cases_with_CSK',hit,'CSK_rejections',extra, dict(paths), 'first_submit_with_cmp',withcmp,'first_submit_omits_key',omitted_first)
