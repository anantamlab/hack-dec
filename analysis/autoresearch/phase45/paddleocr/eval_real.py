"""Exact-token recall/precision of RapidOCR (PP-OCRv6 small) on hand-verified real frames (real_fixtures.json),
at native size and at the 256 px contact-sheet cell size. Usage: eval_real.py OUT_JSON CACHE_DIR"""
import json, sys, time
from collections import Counter
from fractions import Fraction
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path.insert(0, str(REPO / "code"))
sys.path.insert(0, str(HERE))
from orchestrate.media import MediaService  # noqa: E402
from ocr_frames import make_engine, thumb  # noqa: E402
from synth_eval import norm_tokens  # noqa: E402


def load(ms, fx):
    p = ms._resolve(fx["path"])
    if fx["from_ms"] is None:
        return Image.open(p).convert("RGB")
    idx = ms._video_index(p, fx["path"])
    i = idx.index_at(Fraction(str(fx["from_ms"])) + Fraction(1, 10000))
    assert abs(float(idx.interval(i)[0]) - fx["from_ms"]) < 0.01, (fx["path"], float(idx.interval(i)[0]))
    return ms._decode_frame(p, fx["path"], idx, i)


def main(out, cache):
    fxs = json.loads((HERE / "real_fixtures.json").read_text(encoding="utf-8"))["fixtures"]
    eng = make_engine()
    rows, agg = [], Counter()
    with MediaService(REPO / "dataset", Path(cache)) as ms:
        for fx in fxs:
            img = load(ms, fx)
            for view, im in (("native", img), ("thumb256", thumb(img))):
                t = time.perf_counter()
                r = eng(np.asarray(im))
                dt = time.perf_counter() - t
                pred = Counter(norm_tokens(" ".join(r.txts or [])))
                gm, gf = Counter(norm_tokens(" ".join(fx["main"]))), Counter(norm_tokens(" ".join(fx["fine"])))
                hm, hf = sum((gm & pred).values()), sum((gf & pred).values())
                hp = sum((pred & (gm + gf)).values())
                agg.update({f"{view}|hit_main": hm, f"{view}|n_main": sum(gm.values()), f"{view}|hit_fine": hf,
                            f"{view}|n_fine": sum(gf.values()), f"{view}|hit_pred": hp, f"{view}|n_pred": sum(pred.values())})
                rows.append({"path": fx["path"], "from_ms": fx["from_ms"], "view": view, "pred": list(r.txts or []),
                             "recall_main": round(hm / max(1, sum(gm.values())), 3),
                             "recall_fine": round(hf / max(1, sum(gf.values())), 3) if gf else None,
                             "precision": round(hp / max(1, sum(pred.values())), 3), "s": round(dt, 2)})
                print(rows[-1]["path"][-40:], view, rows[-1]["recall_main"], rows[-1]["recall_fine"], rows[-1]["precision"], rows[-1]["s"], flush=True)
    summ = {v: {"recall_main": round(agg[f"{v}|hit_main"] / agg[f"{v}|n_main"], 3),
                "recall_fine": round(agg[f"{v}|hit_fine"] / agg[f"{v}|n_fine"], 3),
                "precision": round(agg[f"{v}|hit_pred"] / max(1, agg[f"{v}|n_pred"]), 3),
                "n_main_tokens": agg[f"{v}|n_main"], "n_fine_tokens": agg[f"{v}|n_fine"]} for v in ("native", "thumb256")}
    Path(out).write_text(json.dumps({"summary": summ, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summ))


if __name__ == "__main__":
    main(*sys.argv[1:3])
