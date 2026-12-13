"""Compare on-screen text the model quoted after inspect_media (p4.1 compliance traces) with OCR of the same
displayed frames. A quote counts as media text only if it is not ad copy / CTA / ad_limits / question text.

Usage: compare_quotes.py obs.json ocr.json OUT_JSON
"""
import difflib, json, re, sqlite3, sys
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
QUOTE = re.compile(r"(?:^|[\s(\[:,])(?:\"([^\"\n]{2,90})\"|“([^”\n]{2,90})”|'([^'\n]{2,90})'(?![A-Za-z])|‘([^’\n]{2,90})’)")


def strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from strings(v)


def texts(after):
    for line in after.splitlines():
        try:
            yield from strings(json.loads(line))
        except Exception:  # noqa: BLE001
            yield line


def toks(s):
    return re.findall(r"[a-z0-9$%]+", s.lower())


def recall(q, pool):
    qt = toks(q)
    if not qt:
        return 0.0
    hit = sum(1 for t in qt if t in pool or (len(t) > 3 and difflib.get_close_matches(t, pool, n=1, cutoff=0.8)))
    return hit / len(qt)


def main(obs_p, ocr_p, out_p):
    obs = json.loads(Path(obs_p).read_text(encoding="utf-8"))
    ocr = json.loads(Path(ocr_p).read_text(encoding="utf-8"))
    adb = sqlite3.connect(REPO / "dataset/ads.sqlite")
    ads = {a: (c or "") + " " + (t or "") for a, c, t in adb.execute("select ad_id, ad_copy, cta from ads")}
    lim = defaultdict(str)
    for a, r in sqlite3.connect(REPO / "dataset/ad_limits.sqlite").execute("select ad_id, reason from ad_limits"):
        lim[a] += " " + r
    by_run = defaultdict(list)
    for o in obs:
        by_run[(o["run"], o["case"])].append(o)
    res = []
    for (run, case), os_ in sorted(by_run.items()):
        frames = set()
        for o in os_:
            if o["image"]:
                frames.add(f"{o['path']}|img")
            frames.update(f"{o['path']}|{f['from_ms']}" for f in o["frames"])
        ocr_pool = sorted({t for k in frames if k in ocr for ln in ocr[k]["native"] for t in toks(ln[0])})
        case_ads = {o["ad_id"] for o in os_}
        nonmedia = " ".join(ads.get(a, "") + lim.get(a, "") for a in case_ads) + " " + " ".join(o["question"] or "" for o in os_)
        nm_pool = sorted(set(toks(nonmedia)))
        quotes = set()
        for s in texts(os_[0]["after_text"]):
            for m in QUOTE.finditer(s):
                q = next(g for g in m.groups() if g)
                if toks(q):
                    quotes.add(q.strip())
        for q in sorted(quotes):
            r_ocr, r_nm = recall(q, ocr_pool), recall(q, nm_pool)
            cls = "ocr_agrees" if r_ocr >= 0.75 else "non_media_text" if r_nm >= 0.75 else "unverified"
            res.append({"run": run, "case": case, "quote": q, "r_ocr": round(r_ocr, 2), "r_nonmedia": round(r_nm, 2),
                        "class": cls, "n_frames": len(frames)})
    Path(out_p).write_text(json.dumps(res, ensure_ascii=False, indent=0), encoding="utf-8")
    print("case runs", len(by_run), "quotes per case run:", Counter(r["class"] for r in res))
    uniq = {(r["case"], r["quote"]): r for r in res}
    print("unique (case, quote):", Counter(r["class"] for r in uniq.values()))


if __name__ == "__main__":
    main(*sys.argv[1:4])
