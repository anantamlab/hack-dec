"""Print creative recommendations of given cases: show_recs.py <output.csv> case_a,case_b"""
import csv, json, sys
csv.field_size_limit(10**9)
out = {r["case_id"]: r for r in csv.DictReader(open(sys.argv[1], encoding="utf-8"))}
for c in sys.argv[2].split(","):
    for x in json.loads(out[c]["creative_recommendations_json"] or "[]"):
        print(c, "|", x.get("ad_variant_id"), "|", x.get("element"), "|", str(x.get("reference"))[:160], "|", str(x.get("reason"))[:260])
