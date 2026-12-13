"""Synthetic OCR fixtures with known ground truth: ad-style text rendered onto real dataset frames at the
dataset video sizes (360x450, 360x640, 640x360), JPEG q=70, at several text heights. Scores exact-token
recall/precision at native size and at the 256 px contact-sheet cell size the model sees.

Usage: synth_eval.py OUT_JSON [--script latin|devanagari|telugu] [--n N]
Ground truth is generated, so no hand labels are needed. Seeded, so reruns give the same images.
"""
import argparse, io, json, random, re, statistics, sys, time
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from ocr_frames import make_engine  # noqa: E402

LATIN = ["Quick Share", "Samsung presents", "Same phones", "Salted Caramel Creme", "Payment Links",
         "for Financial Services", "Starting at $25/mo per line with 4 lines", "Search Cadbury Secret Santa",
         "Order ahead pick up at 8:15", "Highlights", "Terms apply. Offer ends 12/31", "Get 50% off your first order",
         "Learn more", "Shop now", "Free delivery over $35", "Available on Galaxy Z Fold8"]
# Words without vowel-sign reordering or conjuncts: Pillow here has no raqm (no complex shaping).
DEVANAGARI = ["भारत", "कमल", "नगर", "समय", "सरल", "जल", "दस", "महान"]
TELUGU = ["నగరం", "కల", "అమల", "పదం", "వరం", "జలం", "మనం", "సమయం"]
FONTS = {"latin": ["arialbd.ttf", "arial.ttf", "segoeuib.ttf", "verdana.ttf", "impact.ttf"],
         "devanagari": ["Nirmala.ttc"], "telugu": ["Nirmala.ttc"]}
SIZES = [(360, 450), (360, 640), (640, 360)]
HEIGHTS = [8, 10, 12, 16, 22, 30]  # font px


def toks(s):
    s = s.lower().replace(",", " ").replace("'", "").replace("\u2019", "")  # HERSHEY'S == HERSHEYS
    return re.findall(r"[\w$%/:.]+", s, flags=re.UNICODE)


def norm_tokens(s):
    return [t.strip(".:/") for t in toks(s) if t.strip(".:/")]


def score(gt, pred):
    g, p = Counter(norm_tokens(" ".join(gt))), Counter(norm_tokens(" ".join(pred)))
    hit = sum((g & p).values())
    return hit, sum(g.values()), sum(p.values())


def backgrounds(dataset):
    imgs = sorted((dataset / "media").rglob("*.jpg"))
    return imgs


def render(rng, bgs, script, h):
    W, H = rng.choice(SIZES)
    bg = Image.open(rng.choice(bgs)).convert("RGB").resize((W, H)).filter(ImageFilter.GaussianBlur(rng.choice([0, 1, 3])))
    d = ImageDraw.Draw(bg)
    pool = LATIN if script == "latin" else DEVANAGARI if script == "devanagari" else TELUGU
    font = ImageFont.truetype(f"C:/Windows/Fonts/{rng.choice(FONTS[script])}", h)
    gt = []
    y = rng.randint(4, max(5, H // 6))
    for _ in range(rng.randint(1, 3)):
        txt = rng.choice(pool) if script == "latin" else " ".join(rng.sample(pool, 2))
        tw = d.textlength(txt, font=font)
        if tw > W - 8:
            continue
        x = rng.randint(4, int(W - tw - 4))
        # plate behind text half the time (title card / lower third), else shadowed overlay on the image
        fg, sh = ((255, 255, 255), (0, 0, 0)) if rng.random() < .6 else ((20, 20, 20), (240, 240, 240))
        if rng.random() < .5:
            d.rectangle([x - 3, y - 2, x + tw + 3, y + h * 1.3], fill=sh)
        else:
            d.text((x + 1, y + 1), txt, font=font, fill=sh)
        d.text((x, y), txt, font=font, fill=fg)
        gt.append(txt)
        y += int(h * 1.8) + rng.randint(0, H // 4)
        if y > H - h * 2:
            break
    buf = io.BytesIO()
    bg.save(buf, "JPEG", quality=70)
    return Image.open(io.BytesIO(buf.getvalue())).convert("RGB"), gt


def ocr_retry(eng, arr, tries=3):
    # The shared host ran out of commit memory once (other agents' jobs); retry instead of losing the run.
    for i in range(tries):
        try:
            return eng(arr)
        except MemoryError:
            if i == tries - 1:
                raise
            time.sleep(5)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--script", default="latin")
    ap.add_argument("--n", type=int, default=8, help="images per text height")
    a = ap.parse_args()
    dataset = HERE.parents[3] / "dataset"
    rng = random.Random(4517)
    bgs = backgrounds(dataset)
    params = {}
    if a.script != "latin":
        from rapidocr import LangRec, ModelType, OCRVersion  # rec model downloads on first use (modelscope.cn)
        params = {"Rec.lang_type": LangRec.TE if a.script == "telugu" else LangRec.DEVANAGARI,
                  "Rec.ocr_version": OCRVersion.PPOCRV5, "Rec.model_type": ModelType.MOBILE}
    eng = make_engine(extra=params)
    rows = []
    for h in HEIGHTS:
        for k in range(a.n):
            img, gt = render(rng, bgs, a.script, h)
            for view in ("native", "thumb256"):
                im = img
                if view == "thumb256":
                    im = img.copy()
                    im.thumbnail((256, 256), Image.Resampling.LANCZOS)
                t = time.perf_counter()
                r = ocr_retry(eng, np.asarray(im))
                dt = time.perf_counter() - t
                pred = list(r.txts or [])
                hit, ng, npred = score(gt, pred)
                rows.append({"h": h, "k": k, "view": view, "size": img.size, "gt": gt, "pred": pred,
                             "hit": hit, "n_gt": ng, "n_pred": npred, "s": round(dt, 3)})
            print(h, k, rows[-2]["hit"], "/", rows[-2]["n_gt"], "thumb", rows[-1]["hit"], flush=True)
    summ = {}
    for view in ("native", "thumb256"):
        for h in HEIGHTS:
            rs = [r for r in rows if r["view"] == view and r["h"] == h]
            hit, ng, npd = (sum(r[x] for r in rs) for x in ("hit", "n_gt", "n_pred"))
            summ[f"{view}|{h}"] = {"recall": round(hit / max(ng, 1), 3), "precision": round(hit / max(npd, 1), 3),
                                    "image_all_found": round(sum(all(norm_tokens(g)[i] in norm_tokens(" ".join(r['pred'])) for g in r['gt'] for i in range(len(norm_tokens(g)))) for r in rs) / len(rs), 3),
                                    "s_p50": statistics.median(r["s"] for r in rs)}
    Path(a.out).write_text(json.dumps({"script": a.script, "summary": summ, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    for k, v in summ.items():
        print(k, v)


if __name__ == "__main__":
    main()
