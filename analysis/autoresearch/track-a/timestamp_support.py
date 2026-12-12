"""Timestamp anchoring: share of mm:ss timestamps cited in creative_recommendations that fall inside a frame
interval the model was actually shown (inspect_media results of the trace; tolerance 50 ms; for mm:ss without
milliseconds, any shown frame inside that whole second counts).
Usage: timestamp_support.py <output.csv> <traces_dir> [cases.json]"""
import csv, json, os, re, sys
csv.field_size_limit(10**9)
TS = re.compile(r"\b(\d{1,2}):(\d{2})(?:\.(\d{1,3}))?\b")
out = {r["case_id"]: r for r in csv.DictReader(open(sys.argv[1], encoding="utf-8"))}
only = json.load(open(sys.argv[3]))["cases"] if len(sys.argv) > 3 else None
tot = anch = cases_ts = 0
unanchored = {}
for c, r in out.items():
    if only and c not in only:
        continue
    p = os.path.join(sys.argv[2], f"{c}.jsonl")
    if not os.path.exists(p):
        continue
    shown = []
    for line in open(p, encoding="utf-8"):
        e = json.loads(line)
        if e.get("kind") == "tool" and e.get("name") == "inspect_media" and e.get("ok"):
            for f in (e.get("result") or {}).get("frames") or []:
                a, b = f.get("displayed_from_ms"), f.get("displayed_to_ms")
                if a is not None and b is not None:
                    shown.append((a, b))
    stamps = []
    for x in json.loads(r["creative_recommendations_json"] or "[]"):
        for m in TS.finditer(str(x.get("reference") or "")):
            ms = (int(m.group(1)) * 60 + int(m.group(2))) * 1000
            frac = m.group(3)
            stamps.append((ms + int(frac.ljust(3, "0")), ms + int(frac.ljust(3, "0")) + 1) if frac else (ms, ms + 1000))
    if not stamps:
        continue
    cases_ts += 1
    for lo, hi in stamps:
        tot += 1
        if any(a - 50 < hi and lo < b + 50 for a, b in shown):
            anch += 1
        else:
            unanchored.setdefault(c, []).append(lo)
print(json.dumps({"cases_with_timestamps": cases_ts, "timestamps": tot, "anchored": anch,
                  "share": round(anch / tot, 3) if tot else None, "unanchored": unanchored}))
