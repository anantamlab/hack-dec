"""Smoke test of the selected libraries (not a benchmark). Usage: python inv_07_tooling_smoke.py <repo_root> <out_dir>"""
import sys, os, time, json
root, out = sys.argv[1], sys.argv[2]; os.makedirs(out, exist_ok=True); res = {}
# 1. OR-Tools CP-SAT: whole-dollar allocation with a per-ad limit, a shared cap and exact integer objective (case_82-like numbers).
from ortools.sat.python import cp_model
m = cp_model.CpModel(); a = m.NewIntVar(0, 72, "a"); b = m.NewIntVar(0, 53, "b")
m.Add(a + b <= 110); m.Add(a + b <= 125)
m.Maximize(80 * 40745 * a + 50 * 40745 * b)  # outcomes per dollar scaled to integers (same spend 407.45)
s = cp_model.CpSolver(); s.parameters.num_workers = 1; s.parameters.random_seed = 0
st = s.Solve(m); res["cp_sat"] = {"status": s.StatusName(st), "a": s.Value(a), "b": s.Value(b)}
# 2. Exact arithmetic for the block recipe (case_54 numbers from the request recipe).
from fractions import Fraction as F
res["block_projection"] = {"ad_41": int(F(150) / F("1453.08") * 108), "ad_42": int(F(71) / F("1453.08") * 156)}
# 3. scipy: Wilson interval for a small-denominator rate.
from scipy.stats import binomtest
ci = binomtest(1, 25).proportion_ci(method="wilson"); res["wilson_1_of_25"] = [round(ci.low, 4), round(ci.high, 4)]
# 4. PyAV: frames at exact millisecond offsets from the original video.
import av
from PIL import Image
vid = os.path.join(root, "dataset", "media", "jbl", "soundgear-sisters-training-1022795287549995.mp4")
def frame_at(path, ms):
    with av.open(path) as c:
        v = c.streams.video[0]; c.seek(int(ms / 1000 / v.time_base), stream=v, backward=True)
        last = None
        for fr in c.decode(v):
            last = fr
            if fr.time is not None and fr.time * 1000 >= ms: break
        return last.to_image(), round(last.time * 1000), float(c.duration / av.time_base)
t0 = time.time(); tiles = []; times = []
for ms in (400, 2400, 4400, 31700, 33700, 35800):
    im, got, dur = frame_at(vid, ms); im.thumbnail((360, 360)); tiles.append(im); times.append(got)
res["pyav"] = {"duration_s": round(dur, 2), "requested_ms": [400, 2400, 4400, 31700, 33700, 35800], "decoded_ms": times, "seconds": round(time.time() - t0, 2)}
w, h = tiles[0].size; sheet = Image.new("RGB", (w * 3, h * 2))
for i, t in enumerate(tiles): sheet.paste(t, ((i % 3) * w, (i // 3) * h))
sheet.save(os.path.join(out, "jbl_windows_sheet.jpg"), quality=80)
# 5. RapidOCR on one image creative.
from rapidocr import RapidOCR
img = os.path.join(root, "dataset", "media", "draftkings", "football-season-app-1321092556798997.jpg")
t0 = time.time(); r = RapidOCR()(img)
res["rapidocr"] = {"texts": list(r.txts or [])[:12], "seconds": round(time.time() - t0, 2)}
# 6. Imports only.
import pydantic, openai, anthropic, diskcache, tenacity, rapidfuzz, dateutil, numpy, httpx
res["versions"] = {k.__name__: getattr(k, "__version__", "?") for k in (pydantic, openai, anthropic, diskcache, tenacity, rapidfuzz, numpy, httpx, av)}
print(json.dumps(res, indent=1, ensure_ascii=False))
