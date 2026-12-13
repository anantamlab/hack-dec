"""OCR every frame/image the model inspected (obs.json), at native resolution and at the contact-sheet
thumbnail size the model saw (256 px long edge). Uses RapidOCR (PP-OCR ONNX models bundled in the wheel).

Output ocr.json: {key: {"path", "from_ms", "w", "h", "native": [[text, conf, box]], "thumb": [...],
"t_native_s", "t_thumb_s"}} with key = "path|from_ms" (from_ms = "img" for images).
"""
import json, os, sys, time
from fractions import Fraction
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO / "code"))
from orchestrate.media import MediaService  # noqa: E402
from rapidocr import RapidOCR  # noqa: E402


def run(eng, img):
    t = time.perf_counter()
    for i in range(3):  # the shared host ran out of commit memory once; retry
        try:
            r = eng(np.asarray(img.convert("RGB")))
            break
        except MemoryError:
            if i == 2:
                raise
            time.sleep(5)
    dt = time.perf_counter() - t
    lines = []
    if r.txts:
        for txt, sc, box in zip(r.txts, r.scores, r.boxes):
            lines.append([txt, round(float(sc), 3), [[int(x), int(y)] for x, y in box]])
    return lines, dt


def make_engine(threads=4, extra=None):
    # Defaults (intra_op_num_threads=-1, no memory arena) took 37-57 s per 600x338 image on this host
    # (thread oversubscription); 4 threads + arena: about 3 s. PP-OCRv6 small det/rec ship in the wheel.
    return RapidOCR(params={"EngineConfig.onnxruntime.intra_op_num_threads": threads,
                            "EngineConfig.onnxruntime.inter_op_num_threads": 1,
                            "EngineConfig.onnxruntime.enable_cpu_mem_arena": True, **(extra or {})})


def thumb(img, edge=256):
    im = img.copy()
    im.thumbnail((edge, edge), Image.Resampling.LANCZOS)
    return im


def main(obs_path, out_path, cache):
    obs = json.loads(Path(obs_path).read_text(encoding="utf-8"))
    keys = {}
    for o in obs:
        if o["image"]:
            keys[f"{o['path']}|img"] = (o["path"], None)
        for f in o["frames"]:
            keys[f"{o['path']}|{f['from_ms']}"] = (o["path"], f["from_ms"])
    eng = make_engine()
    part = Path(str(out_path) + ".jsonl")  # resumable: one line per frame, skipped on rerun
    out = {}
    if part.exists():
        for line in part.read_text(encoding="utf-8").splitlines():
            out.update(json.loads(line))
    with MediaService(REPO / "dataset", Path(cache)) as ms:
        for k, (path, t) in sorted(keys.items()):
            if k in out:
                continue
            p = ms._resolve(path)
            if t is None:
                img = Image.open(p).convert("RGB")
            else:
                idx = ms._video_index(p, path)
                i = idx.index_at(Fraction(str(t)) + Fraction(1, 10000))
                img = ms._decode_frame(p, path, idx, i)
                assert abs(float(idx.interval(i)[0]) - t) < 0.01, (k, float(idx.interval(i)[0]))
            nat, tn = run(eng, img)
            th, tt = (run(eng, thumb(img)) if os.environ.get("OCR_THUMB") else ([], 0.0))
            out[k] = {"path": path, "from_ms": t, "w": img.width, "h": img.height, "native": nat, "thumb": th,
                      "t_native_s": round(tn, 4), "t_thumb_s": round(tt, 4)}
            with part.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({k: out[k]}, ensure_ascii=False) + "\n")
            print(k, round(tn, 2), len(nat), flush=True)
    Path(out_path).write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    tn = sorted(v["t_native_s"] for v in out.values())
    print(len(out), "frames; native OCR s p50 %.3f p95 %.3f; with text native %d thumb %d" % (
        tn[len(tn) // 2], tn[int(len(tn) * .95)], sum(bool(v["native"]) for v in out.values()),
        sum(bool(v["thumb"]) for v in out.values())))


if __name__ == "__main__":
    main(*sys.argv[1:4])
