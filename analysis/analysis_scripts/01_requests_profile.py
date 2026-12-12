"""Profile marketing_requests.csv and sample_marketing_requests.csv (columns, nulls, distinct, top values)."""
import csv, sys, collections
for f in ["dataset/marketing_requests.csv", "dataset/sample_marketing_requests.csv"]:
    rows = list(csv.DictReader(open(f, encoding="utf-8", newline="")))
    print(f"\n=== {f}: {len(rows)} rows; cols={list(rows[0].keys())}")
    for c in rows[0]:
        vals = [r[c] for r in rows]
        empt = sum(1 for v in vals if v == "")
        cnt = collections.Counter(vals)
        lens = [len(v) for v in vals]
        print(f"- {c}: empty={empt} distinct={len(cnt)} len(min/max)={min(lens)}/{max(lens)} top={[(v[:70], n) for v, n in cnt.most_common(4)]}")
