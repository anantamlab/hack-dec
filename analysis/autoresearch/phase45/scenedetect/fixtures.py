"""Synthetic clips with known shot boundaries (PyAV/libx264), and detector accuracy on them.

Each clip is a list of segments; a segment is a textured "scene" (seeded noise texture + colour,
panning slowly so frames are not static). Known boundary = first frame of the next scene, in ms
(frame_index * 1000 / fps; checked against decoded pts). Also: cross-fades, fade through black,
a single white flash frame (not a cut), fast motion without a cut, and a 3-frame shot.

Usage: python fixtures.py <out_dir> <metrics.json>
"""
from __future__ import annotations

import json
import sys
import time
from fractions import Fraction
from pathlib import Path

import av
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import shotlab  # noqa: E402

W, H = 320, 568


def scene(seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    base = rng.integers(0, 256, size=(H // 8 + 2, (W + 400) // 8 + 2, 3), dtype=np.uint8)
    tex = np.kron(base, np.ones((8, 8, 1), dtype=np.uint8))
    tint = rng.integers(40, 216, size=3)
    return ((tex.astype(np.int16) // 2 + tint // 2)).clip(0, 255).astype(np.uint8)


def frame(tex: np.ndarray, k: int, speed: int = 2) -> np.ndarray:
    x = (k * speed) % 400
    return tex[:H, x:x + W]


CLIPS = {
    # name: (fps, [(kind, n_frames, seed, extra)])  kinds: shot, xfade (n frames blend into next), black, flash, fast
    "hard_25": (Fraction(25), [("shot", 40, 1), ("shot", 30, 2), ("shot", 55, 3), ("shot", 3, 4), ("shot", 40, 5)]),
    "hard_2997": (Fraction(30000, 1001), [("shot", 45, 11), ("shot", 20, 12), ("shot", 61, 13), ("shot", 30, 14)]),
    "xfade_30": (Fraction(30), [("shot", 45, 21), ("xfade", 15, 22), ("shot", 45, 22), ("xfade", 8, 23), ("shot", 40, 23)]),
    "fadeblack_30": (Fraction(30), [("shot", 45, 31), ("black", 20, 32), ("shot", 45, 32)]),
    "flash_motion_30": (Fraction(30), [("shot", 40, 41), ("flash", 1, 41), ("shot", 40, 41), ("fast", 60, 42)]),
}


def build(name: str, out_dir: Path) -> tuple[Path, list[dict], Fraction]:
    fps, segs = CLIPS[name]
    frames: list[np.ndarray] = []
    truth: list[dict] = []
    k = 0
    for j, seg in enumerate(segs):
        kind, n, seed = seg
        tex = scene(seed)
        if kind == "shot":
            if frames:
                prev = segs[j - 1][0]
                if prev == "shot":
                    truth.append({"frame": len(frames), "kind": "hard"})
            for _ in range(n):
                frames.append(frame(tex, k)); k += 1
        elif kind == "xfade":  # blend previous scene into the next over n frames
            a = scene(segs[j - 1][2])
            start = len(frames)
            for i in range(n):
                al = (i + 1) / (n + 1)
                frames.append((frame(a, k) * (1 - al) + frame(tex, k) * al).astype(np.uint8)); k += 1
            truth.append({"frame": start + n // 2, "kind": "gradual", "range": [start, start + n]})
        elif kind == "black":  # fade out to black and in to the next scene
            a = scene(segs[j - 1][2])
            start = len(frames)
            half = n // 2
            for i in range(half):
                frames.append((frame(a, k) * (1 - (i + 1) / half)).astype(np.uint8)); k += 1
            for i in range(n - half):
                frames.append((frame(tex, k) * ((i + 1) / (n - half))).astype(np.uint8)); k += 1
            truth.append({"frame": start + half, "kind": "gradual", "range": [start, start + n]})
        elif kind == "flash":
            frames.append(np.full((H, W, 3), 250, np.uint8)); k += 1
        elif kind == "fast":  # same scene, fast pan (40 px/frame): not a cut
            tex2 = scene(seed)
            if frames:
                truth.append({"frame": len(frames), "kind": "hard"})
            for i in range(n):
                frames.append(frame(tex2, i, speed=40)); k += 1
    path = out_dir / f"{name}.mp4"
    with av.open(str(path), "w") as c:
        s = c.add_stream("libx264", rate=fps)
        s.width, s.height, s.pix_fmt = W, H, "yuv420p"
        s.options = {"crf": "20", "g": "60"}
        for arr in frames:
            for pk in s.encode(av.VideoFrame.from_ndarray(arr, format="rgb24")):
                c.mux(pk)
        for pk in s.encode():
            c.mux(pk)
    return path, truth, fps


def scenedetect_seconds(path: str, kind: str) -> list[float]:
    from scenedetect import AdaptiveDetector, ContentDetector, SceneManager, open_video
    v = open_video(path, backend="pyav")
    sm = SceneManager()
    sm.add_detector(ContentDetector() if kind == "content" else AdaptiveDetector())
    sm.detect_scenes(v, show_progress=False)
    return [tc.get_seconds() * 1000 for tc in sm.get_cut_list()]


def main(out_dir: str, metrics: str) -> None:
    od = Path(out_dir)
    od.mkdir(parents=True, exist_ok=True)
    res = {}
    for name in CLIPS:
        path, truth, fps = build(name, od)
        pts_ms, arr, dec_cpu = shotlab.decode(str(path))
        frame_ms = [i * 1000 / float(fps) for i in range(len(pts_ms))]
        pts_offset = max(abs(a - b) for a, b in zip(pts_ms, frame_ms))
        t0 = time.perf_counter()
        sc = shotlab.diff_scores(arr)
        npc = shotlab.numpy_cuts(sc)
        np_wall = time.perf_counter() - t0
        det = {"numpy": (npc, dec_cpu + np_wall)}
        sd_tc = {}
        for kind in ("content", "adaptive"):
            t0 = time.perf_counter()
            cuts, _ = shotlab.scenedetect_cuts(str(path), kind)
            det[kind] = (cuts, time.perf_counter() - t0)
            sd_tc[kind] = scenedetect_seconds(str(path), kind)
        row = {"fps": str(fps), "n_frames": len(pts_ms), "truth": truth, "pts_vs_index_ms_max": round(pts_offset, 3)}
        for k, (cuts, secs) in det.items():
            used, hits = set(), []
            for t in truth:
                a, b = t.get("range", [t["frame"], t["frame"]])
                m = [x for x in cuts if a - 2 <= x <= b + 2 and x not in used]
                if m:
                    x = min(m, key=lambda x: abs(x - t["frame"]))
                    used.add(x)
                    hits.append({"truth_ms": round(pts_ms[t["frame"]], 3), "found_ms": round(pts_ms[x], 3),
                                 "err_ms": round(pts_ms[x] - pts_ms[t["frame"]], 3), "kind": t["kind"]})
                else:
                    hits.append({"truth_ms": round(pts_ms[t["frame"]], 3), "found_ms": None, "kind": t["kind"]})
            row[k] = {"cuts": cuts, "false_pos": [x for x in cuts if x not in used], "hits": hits,
                      "wall_s": round(secs, 3)}
            if k in sd_tc:  # scenedetect's own timecode vs our pts for the same cut frame
                row[k]["timecode_minus_pts_ms"] = [round(tc - pts_ms[f], 3) for tc, f in zip(sd_tc[k], cuts)]
        res[name] = row
        print(name, {k: (row[k]["cuts"], row[k]["false_pos"]) for k in det}, [t["frame"] for t in truth])
    Path(metrics).write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:])
