"""Shot-boundary lab: decode with PyAV (same pts semantics as orchestrate.media), run a plain numpy
frame-difference detector and PySceneDetect (ContentDetector, AdaptiveDetector; PyAV backend).

Times are ms from the start of the original video: pts * time_base * 1000, as in MediaService.
A cut is reported as the pts_ms of the first frame of the new shot.

Usage:
  python shotlab.py detect <out.json> <video> [<video> ...]
"""
from __future__ import annotations

import json
import sys
import time
from fractions import Fraction
from pathlib import Path

import av
import numpy as np


def decode(path: str, w: int = 64, h: int = 36) -> tuple[list[float], np.ndarray, float]:
    """All displayed frames in pts order: (pts_ms list, frames uint8 (N,h,w,3), cpu seconds)."""
    t0 = time.process_time()
    pts: list[int] = []
    frames: list[np.ndarray] = []
    with av.open(path) as c:
        s = c.streams.video[0]
        tb = Fraction(s.time_base)
        for fr in c.decode(s):
            if fr.pts is None:
                continue
            pts.append(fr.pts)
            frames.append(fr.reformat(width=w, height=h, format="rgb24").to_ndarray())
    order = np.argsort(pts, kind="stable")
    pts_ms = [float(pts[i] * tb * 1000) for i in order]
    arr = np.stack([frames[i] for i in order])
    return pts_ms, arr, time.process_time() - t0


def diff_scores(arr: np.ndarray) -> np.ndarray:
    """Score of frame i vs i-1: mean abs difference of 64x36 RGB, 0..255. score[0] = 0."""
    a = arr.astype(np.int16)
    d = np.abs(a[1:] - a[:-1]).mean(axis=(1, 2, 3))
    return np.concatenate([[0.0], d])


def numpy_cuts(scores: np.ndarray, threshold: float = 30.0, ratio: float = 3.0, window: int = 4,
               min_gap: int = 8) -> list[int]:
    """Frame indices that start a new shot.

    Cut at i when score[i] >= threshold, and score[i] >= ratio * mean of scores in +-window frames
    (excluding i), so steady fast motion is not a cut. min_gap frames between cuts.
    """
    cuts: list[int] = []
    n = len(scores)
    for i in range(1, n):
        s = scores[i]
        if s < threshold:
            continue
        lo, hi = max(1, i - window), min(n, i + window + 1)
        nb = [scores[j] for j in range(lo, hi) if j != i]
        base = (sum(nb) / len(nb)) if nb else 0.0
        if s < ratio * max(base, 1.0):
            continue
        if cuts and i - cuts[-1] < min_gap:
            if s > scores[cuts[-1]]:
                cuts[-1] = i
            continue
        cuts.append(i)
    return cuts


def scenedetect_cuts(path: str, kind: str) -> tuple[list[int], float]:
    from scenedetect import AdaptiveDetector, ContentDetector, SceneManager, open_video

    t0 = time.process_time()
    video = open_video(path, backend="pyav")
    sm = SceneManager()
    sm.add_detector(ContentDetector() if kind == "content" else AdaptiveDetector())
    sm.detect_scenes(video, show_progress=False)
    cuts = [int(tc.get_frames()) for tc in sm.get_cut_list()]
    return cuts, time.process_time() - t0


def detect(paths: list[str]) -> dict:
    out = {}
    for p in paths:
        pts_ms, arr, dec_cpu = decode(p)
        t0 = time.process_time()
        sc = diff_scores(arr)
        npc = numpy_cuts(sc)
        np_cpu = time.process_time() - t0
        rec = {"n_frames": len(pts_ms), "pts_ms": pts_ms, "decode_cpu_s": dec_cpu,
               "numpy": {"cuts": npc, "cpu_s": np_cpu + dec_cpu}, "scores": [round(float(x), 2) for x in sc]}
        for kind in ("content", "adaptive"):
            cuts, cpu = scenedetect_cuts(p, kind)
            rec[kind] = {"cuts": cuts, "cpu_s": cpu}
        out[p] = rec
        print(Path(p).name[:40], len(pts_ms), "np", npc, "content", rec["content"]["cuts"], "adaptive",
              rec["adaptive"]["cuts"], file=sys.stderr)
    return out


if __name__ == "__main__":
    if sys.argv[1] == "detect":
        res = detect(sys.argv[3:])
        Path(sys.argv[2]).write_text(json.dumps(res))
