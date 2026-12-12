"""Helper: print a compact view of expected results for given cases (oracle development aid)."""
import json, sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
rs = {}
for l in open(os.path.join(HERE, 'expected.jsonl'), encoding='utf-8'):
    r = json.loads(l); rs[r['case_id']] = r
sys.path.insert(0, HERE)
import data as D
d = D.Data()
for cid in sys.argv[1:]:
    r = rs[cid]; q = d.requests[cid]
    print('=' * 3, cid, r['archetype'], q['objective'], 'B', q['budget_usd'], q['secondary_metric'], q['secondary_operator'], q['secondary_limit_pct'], 'as_of', q['as_of'])
    print('Q:', q['question'])
    for k, c in r['cells'].items():
        print('  ', k, 'E' if c['eligible'] else 'x', c['deliveries'], 'sp', c['spend'], 'o', c['outcomes'], c['o_status'], 'cpo', c['cpo'], 'sec', c['sec'], c['sec_rate'], c['s_status'], c['s_pass'], 'cap', c['scope_cap'], 'lim', c['ad_limit'], c['limit_id'], 'NF' if c['not_fundable'] else '', c['not_fundable'])
    lims = {l['limit_id']: l for l in d.limits}
    for k, c in r['cells'].items():
        if c['eligible'] and c['limit_id']:
            print('   LIMIT', k, c['limit_id'], lims[c['limit_id']]['reason'][:500])
        if c['eligible']:
            a = k.split('|')[0]; print('   AD', a, 'CTA', d.ads[a]['cta'], '|', (d.ads[a]['ad_copy'] or '')[:200].replace(chr(10), ' / '), '|', d.ads[a]['media_path'].split('/')[-1][:50])
    print('  OPT', [(a['ad_id'], a['scope_id'], a['amount_usd']) for a in r['optimal_allocations']], r['optimal_value'], 'flags', r['flags'])
    print('  UNPARSED', [u['text'][:90] for u in r['unparsed']])
