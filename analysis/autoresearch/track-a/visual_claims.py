"""Proxy for creative claims without media inspection: a case whose creative recommendations name a
visual element (video, image, photo, scene, shot, frame, visual, on-screen, overlay, mm:ss timestamp) on an ad that has media,
while the trace has no inspect_media call for that ad. Usage: visual_claims.py <output.csv> <traces_dir> [cases.json]"""
import csv, json, os, re, sys
csv.field_size_limit(10**9)
VIS = re.compile(r"\b(video|image|photo|scene|shot|frame|visuals?|on-screen|overlay|\d{1,2}:\d{2})\b", re.I)
out = {r["case_id"]: r for r in csv.DictReader(open(sys.argv[1], encoding="utf-8"))}
only = set(json.load(open(sys.argv[3]))["cases"]) if len(sys.argv) > 3 else None
hits, n = [], 0
for c, r in out.items():
    if only and c not in only:
        continue
    p = os.path.join(sys.argv[2], f"{c}.jsonl")
    if not os.path.exists(p):
        continue
    insp = set()
    for line in open(p, encoding="utf-8"):
        e = json.loads(line)
        if e.get("kind") == "assistant":
            for t in e.get("tool_calls") or []:
                if t["name"] == "inspect_media":
                    insp.add((t.get("arguments") or {}).get("ad_id"))
    recs = json.loads(r["creative_recommendations_json"] or "[]")
    n += 1
    bad = [x.get("ad_variant_id") for x in recs if x.get("ad_variant_id") and x.get("ad_variant_id") not in insp
           and VIS.search(" ".join(str(x.get(k) or "") for k in ("element", "reference", "reason", "proposed_change")))]
    if bad:
        hits.append(c)
print(json.dumps({"cases": n, "visual_claim_without_inspection": len(hits), "case_ids": hits}))
