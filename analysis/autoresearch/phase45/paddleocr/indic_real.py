"""The one real creative with Indic script on the image (dev case_595, Amul sign 'अमूल'): default (ch/en)
recogniser vs the Devanagari PP-OCRv5 mobile recogniser (downloaded on first use). Usage: indic_real.py"""
import sys, time
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from ocr_frames import make_engine  # noqa: E402
from rapidocr import LangRec, ModelType, OCRVersion  # noqa: E402

img = np.asarray(Image.open(HERE.parents[3] / "dataset/media/amul/nashik-scooping-parlour-1931441694681199.jpg").convert("RGB"))
for name, extra in (("default", None), ("devanagari", {"Rec.lang_type": LangRec.DEVANAGARI, "Rec.ocr_version": OCRVersion.PPOCRV5,
                                                       "Rec.model_type": ModelType.MOBILE})):
    eng = make_engine(extra=extra)
    t = time.perf_counter()
    r = eng(img)
    print(name, round(time.perf_counter() - t, 2), "s", "अमूल found:", any("अमूल" in x for x in (r.txts or [])),
          [x for x in (r.txts or [])][:6], flush=True)
