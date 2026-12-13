"""Shot coverage of the frames the model received in p4.1 traces, and of shot-aware sampling.

A shot (from gt_shots.json) is "in scope" when its interval overlaps the call window (played window
or whole video) by more than 0 ms. It is "seen" when a displayed frame interval [pts, next_pts)
overlaps shot ∩ window. Shot-aware simulation: one frame at the midpoint of each clipped shot,
longest shots first when there are more shots than the frame cap.

Usage: python coverage.py <gt_shots.json> <calls.json> <out_metrics.json> [details.json]
"""
from __future__ import annotations

import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

SHEET_MODES = {"overview", "played_window", None}


def clip_shots(shots, wins):
    out = []
    for a, b in shots:
        segs = [(max(a, wa), min(b, wb)) for wa, wb in wins if min(b, wb) > max(a, wa)]
        if segs:
            out.append(((a, b), segs))
    return out


def seen(segs, frames):
    return any(fa < sb and fb > sa for sa, sb in segs for fa, fb in frames)


def uniform_frames(wins, n, step_ms):
    """Same rule as MediaService.sample: midpoints of n equal slices of the window union."""
    total = sum(b - a for a, b in wins)
    fr = []
    for k in range(n):
        off = total * (2 * k + 1) / (2 * n)
        for a, b in wins:
            if off < b - a:
                t = a + off
                break
            off -= b - a
        fr.append((t, t + step_ms))
    return fr


def shot_frames(clipped, cap, step_ms):
    segs = sorted((s for _, ss in clipped for s in ss[:1]), key=lambda s: s[1] - s[0], reverse=True)[:cap]
    return [((a + b) / 2, (a + b) / 2 + step_ms) for a, b in segs]


def main(gt_path, calls_path, out_path, details_path=None):
    gt = json.loads(Path(gt_path).read_text())
    calls = json.loads(Path(calls_path).read_text())
    per_call = []
    union = defaultdict(lambda: {"frames": [], "wins": None, "sheet_calls": 0, "other_calls": 0})
    for c in calls:
        g = gt[c["path"]]
        wins = [tuple(w) for w in c["window_ms"]] if c.get("window_ms") else [(0.0, g["end_ms"])]
        frames = [tuple(f) for f in c["frames"] if f and f[0] is not None]
        key = (c["run"], c["case"], c["path"])
        u = union[key]
        u["frames"] += frames
        if c["mode"] in SHEET_MODES:
            u["sheet_calls"] += 1
            u["wins"] = wins if u["wins"] is None or c.get("window_ms") else u["wins"]
        else:
            u["other_calls"] += 1
        if c["mode"] not in SHEET_MODES or not c["ok"]:
            continue
        cl = clip_shots(g["shots"], wins)
        miss = [s for s, ss in cl if not seen(ss, frames)]
        step = statistics.median(b - a for a, b in frames) if frames else 33.4
        sim8 = shot_frames(cl, 8, step)
        per_call.append({"run": c["run"], "case": c["case"], "path": c["path"], "mode": c["mode"],
                         "window": c.get("window_ms"), "n_frames": len(frames), "shots_in_scope": len(cl),
                         "missed": len(miss), "missed_ms": [round(b - a) for a, b in miss],
                         "missed_clipped_ms": [round(sum(y - x for x, y in ss)) for s, ss in cl if s in miss],
                         "uniform8_recomputed_missed": sum(not seen(ss, uniform_frames(wins, 8, step)) for _, ss in cl),
                         "uniform12_missed": sum(not seen(ss, uniform_frames(wins, 12, step)) for _, ss in cl),
                         "shot8_missed": sum(not seen(ss, sim8) for _, ss in cl),
                         "question": c.get("question")})
    pc = per_call

    def agg(rows):
        if not rows:
            return {}
        return {"calls": len(rows), "calls_with_miss": sum(r["missed"] > 0 for r in rows),
                "shots_in_scope": sum(r["shots_in_scope"] for r in rows), "shots_missed": sum(r["missed"] for r in rows),
                "uniform12_missed": sum(r["uniform12_missed"] for r in rows),
                "shot8_missed": sum(r["shot8_missed"] for r in rows),
                "calls_scope_gt8": sum(r["shots_in_scope"] > 8 for r in rows),
                "missed_shot_ms_median": statistics.median([m for r in rows for m in r["missed_clipped_ms"]] or [0]),
                "check_uniform8_equals_trace": sum(r["uniform8_recomputed_missed"] == r["missed"] for r in rows)}

    out = {"all_sheet_calls": agg(pc),
           "played_window_with_window": agg([r for r in pc if r["window"]]),
           "whole_video": agg([r for r in pc if not r["window"]]),
           "compliance_runs": agg([r for r in pc if r["run"].startswith("cmp")])}
    # per case-run union over every frame the model saw of a video (incl. times/crop calls)
    ur = []
    for (run, case, path), u in union.items():
        if u["wins"] is None:
            continue
        cl = clip_shots(gt[path]["shots"], u["wins"])
        ur.append({"run": run, "case": case, "path": path, "shots": len(cl),
                   "missed": sum(not seen(ss, u["frames"]) for _, ss in cl), "other_calls": u["other_calls"]})
    out["case_run_union"] = {"case_runs": len(ur), "with_miss": sum(r["missed"] > 0 for r in ur),
                             "shots": sum(r["shots"] for r in ur), "missed": sum(r["missed"] for r in ur),
                             "used_times_or_crop": sum(r["other_calls"] > 0 for r in ur)}
    vids = defaultdict(lambda: [0, 0, 0])
    for r in pc:
        v = vids[r["path"].split("/")[-1][:34]]
        v[0] += 1; v[1] += r["shots_in_scope"]; v[2] += r["missed"]
    out["per_video_calls_scope_missed"] = dict(sorted(vids.items()))
    Path(out_path).write_text(json.dumps(out, indent=1))
    if details_path:
        Path(details_path).write_text(json.dumps({"per_call": pc, "case_run_union": ur}))
    print(json.dumps({k: v for k, v in out.items() if k != "per_video_calls_scope_missed"}, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:])
