"""Build hand-verified shot ground truth for the 28 dataset videos and score the detectors on it.

Ground truth = (a) cuts where all three detectors agree (spot-checked on 1 fps review strips),
(b) disputed candidates judged by eye on adjudication sheets (frames i-2..i+1; DISPUTED below),
(c) gradual transitions (fades, slides, motion-graphics card changes) found by eye on the review
strips and missed or partly missed by the detectors (GRADUAL below, frame ranges).
Boundary frame of a gradual transition = frame of maximum numpy diff score inside its range.

Usage: python gt.py <detect.json> <candidates.json> <out_gt.json> <out_metrics.json>
"""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

# candidate id (adjudicate.py numbering) -> real shot boundary?  Gradual ones are covered by GRADUAL.
DISPUTED_TRUE = {1, 2, 3, 6, 7, 8, 10, 12, 13, 14, 15, 16, 17, 20, 22, 23, 26, 28, 29, 30, 33, 34, 35, 37, 38,
                 39, 48, 49, 53, 54, 56, 57, 59, 60, 66, 71, 72}
DISPUTED_GRADUAL = {4, 51, 52, 63}  # inside a GRADUAL range
# everything else in candidates.json is a false positive (motion, flash, caption/overlay change, UI animation)

GRADUAL = {  # video index -> frame ranges [a, b] of a gradual transition
    2: [[34, 59], [121, 150], [151, 180], [211, 240]],
    3: [[297, 312]],
    11: [[1, 30], [1141, 1199], [1381, 1410], [1411, 1440], [1441, 1470]],
    18: [[1, 30], [151, 176], [371, 390]],
    20: [[93, 107]],
    21: [[93, 107]],
    24: [[91, 120]],
    25: [[221, 240]],
    26: [[1, 30], [181, 210], [541, 570], [721, 750]],
}
KEYS = ("numpy", "content", "adaptive")
TOL = 2  # frames, hard-cut match tolerance


def peak(scores: list[float], f: int, w: int = 2) -> int:
    lo, hi = max(1, f - w), min(len(scores) - 1, f + w)
    return max(range(lo, hi + 1), key=lambda i: scores[i])


def build(det: dict, cands: list[dict]) -> dict:
    by_vi: dict[int, list[dict]] = {}
    for c in cands:
        by_vi.setdefault(c["vi"], []).append(c)
    gt = {}
    for vi, (p, r) in enumerate(det.items()):
        sc, pts = r["scores"], r["pts_ms"]
        steps = sorted(b - a for a, b in zip(pts, pts[1:]))
        end_ms = pts[-1] + steps[len(steps) // 2]
        disputed = {f for c in by_vi.get(vi, []) for f in c["frames"]}
        hard = set()
        allc = sorted(set().union(*(r[k]["cuts"] for k in KEYS)))
        for f in allc:  # agreed groups: every detector has a cut within TOL
            if f in disputed:
                continue
            if all(any(abs(f - x) <= TOL for x in r[k]["cuts"]) for k in KEYS):
                hard.add(peak(sc, f))
        for c in by_vi.get(vi, []):
            if c["id"] in DISPUTED_TRUE:
                hard.add(peak(sc, c["frames"][0]))
        bounds = [{"frame": f, "kind": "hard", "range": [f, f]} for f in sorted(hard)]
        for a, b in GRADUAL.get(vi, []):
            f = max(range(a, b + 1), key=lambda i: sc[i])
            bounds.append({"frame": f, "kind": "gradual", "range": [a, b]})
        bounds.sort(key=lambda x: x["frame"])
        for bd in bounds:
            bd["ms"] = pts[bd["frame"]]
        edges = [0.0] + [bd["ms"] for bd in bounds] + [end_ms]
        gt[p] = {"vi": vi, "n_frames": len(pts), "end_ms": end_ms, "boundaries": bounds,
                 "shots": [[a, b] for a, b in zip(edges, edges[1:])]}
    return gt


def score(det: dict, gt: dict) -> dict:
    out = {}
    for k in KEYS:
        tp = fp = fn = 0
        g_tp = g_fn = 0
        errs: list[float] = []
        cpu = 0.0
        for p, r in det.items():
            pts = r["pts_ms"]
            preds = sorted(set(r[k]["cuts"]))
            used = set()
            cpu += r[k]["cpu_s"]
            for bd in gt[p]["boundaries"]:
                a, b = bd["range"]
                lo, hi = a - TOL, b + TOL
                m = [x for x in preds if lo <= x <= hi and x not in used]
                if m:
                    x = min(m, key=lambda x: abs(x - bd["frame"]))
                    used.add(x)
                    tp += 1
                    if bd["kind"] == "hard":
                        errs.append(abs(pts[x] - pts[bd["frame"]]))
                    else:
                        g_tp += 1
                else:
                    fn += 1
                    g_fn += bd["kind"] == "gradual"
            fp += len([x for x in preds if x not in used])
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        out[k] = {"tp": tp, "fp": fp, "fn": fn, "precision": round(prec, 3), "recall": round(rec, 3),
                  "f1": round(2 * prec * rec / (prec + rec), 3) if prec + rec else 0.0,
                  "gradual_found": g_tp, "gradual_missed": g_fn,
                  "hard_err_ms_mean": round(statistics.mean(errs), 1) if errs else None,
                  "hard_err_ms_max": round(max(errs), 1) if errs else None,
                  "hard_exact_frame": sum(e < 1e-6 for e in errs), "cpu_s_total": round(cpu, 1)}
    return out


if __name__ == "__main__":
    det = json.loads(Path(sys.argv[1]).read_text())
    cands = json.loads(Path(sys.argv[2]).read_text())
    gt = build(det, cands)
    Path(sys.argv[3]).write_text(json.dumps({Path(p).as_posix().split("dataset/")[-1]: v for p, v in gt.items()},
                                            indent=1))
    met = score(det, gt)
    nb = sum(len(v["boundaries"]) for v in gt.values())
    ng = sum(bd["kind"] == "gradual" for v in gt.values() for bd in v["boundaries"])
    met["_gt"] = {"videos": len(gt), "boundaries": nb, "gradual": ng, "shots": sum(len(v["shots"]) for v in gt.values())}
    Path(sys.argv[4]).write_text(json.dumps(met, indent=1))
    print(json.dumps(met, indent=1))
