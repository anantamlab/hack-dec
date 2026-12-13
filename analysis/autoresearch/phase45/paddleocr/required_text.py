"""Per case run: is each requirement phrase (from the in-force ad_limits reason) found by OCR in the frames the
model inspected, and does the model's own text after inspection mention it? Usage: required_text.py obs.json ocr.json OUT"""
import json, re, sys
from collections import Counter, defaultdict
from pathlib import Path

# Phrases that the requirement names as visible on-screen text (hand-read from ad_limits.reason, dev cases).
REQUIRED = {
    "case_86": ["salted caramel"],
    "case_216": ["quick share", "samsung presents"],
    "case_456": ["quick share", "samsung presents"],
    "case_241": ["financial services"],
    "case_268": ["highlights"],
    "case_376": ["payment links"],
    "case_536": ["payment links"],
    "case_612": ["same phones", "25", "4 lines"],
    "case_595": ["parbhani", "nashik"],
}


def norm(s):
    return " ".join(re.findall(r"[a-z0-9]+", s.lower()))


def main(obs_p, ocr_p, out_p):
    obs = json.loads(Path(obs_p).read_text(encoding="utf-8"))
    ocr = json.loads(Path(ocr_p).read_text(encoding="utf-8"))
    by = defaultdict(list)
    for o in obs:
        if o["case"] in REQUIRED:
            by[(o["run"], o["case"])].append(o)
    rows = []
    for (run, case), os_ in sorted(by.items()):
        keys = {f"{o['path']}|img" for o in os_ if o["image"]} | {f"{o['path']}|{f['from_ms']}" for o in os_ for f in o["frames"]}
        missing = [k for k in keys if k not in ocr]
        ocr_text = norm(" ".join(ln[0] for k in keys if k in ocr for ln in ocr[k]["native"]))
        model_text = norm(os_[0]["after_text"])
        for ph in REQUIRED[case]:
            p = norm(ph)
            rows.append({"run": run, "case": case, "phrase": ph, "ocr": f" {p} " in f" {ocr_text} ",
                         "model": f" {p} " in f" {model_text} ", "frames": len(keys), "frames_missing_ocr": len(missing)})
    Path(out_p).write_text(json.dumps(rows, indent=0), encoding="utf-8")
    c = Counter((r["case"], r["phrase"], r["ocr"], r["model"]) for r in rows)
    for k, v in sorted(c.items()):
        print(k, v)
    print("totals (ocr, model):", Counter((r["ocr"], r["model"]) for r in rows))


if __name__ == "__main__":
    main(*sys.argv[1:4])
