"""P5-19 offline replay: shot coverage of recorded overview / played-window sheets, old vs new sampler.

Reads recorded traces (dev + sample cases only; holdout ids are excluded by split.json), rebuilds
each inspect_media call's (path, window), and computes the frames each sampler variant would pick
from the video index (no pixels). Shot labels: Phase 4.5 gt_shots.json.
Run from code/: python ../analysis/redteam_p5/fixes/media-resume/replay_sampler.py
"""
from __future__ import annotations

import json
import math
import sys
from collections import Counter
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "code"))
from orchestrate.gateway import Dataset  # noqa: E402
from orchestrate.media import MediaService, _sample_offsets  # noqa: E402

MAIN = Path("C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26")
AUDIT = Path("C:/Users/arsat/OneDrive/Desktop/hack-dec/wt-audit/runs")


def runs():
    for pat in ("int-p41-*", "cmp-p41-*", "int-rep581-*"):
        yield from sorted(AUDIT.glob(pat))
    for pat in ("p45-int-*", "p5fix-*"):
        yield from sorted((MAIN / "runs").glob(pat))
    yield from sorted((MAIN / "runs" / "rt-p5").glob("rt-*"))


def v1(total, n):
    return [total * (2 * k + 1) / (2 * n) for k in range(n)]


def left_edges(total, n):
    return [total * k / n for k in range(n)]


def ends(total, n):  # start and end both shown, evenly spaced
    if n == 1:
        return [Fraction(0)]
    return [min(total * k / (n - 1), total - Fraction(1, 1000)) for k in range(n)]


VARIANTS = {"v1_midpoints": v1, "v2_opening_plus_midpoints": _sample_offsets, "left_edges": left_edges, "start_and_end": ends}


def picks(media, path, windows, n, offsets):
    p = media._resolve(path)
    idx = media._video_index(p, path)
    union = media._union(idx, windows, path)
    total = sum(b - a for a, b in union)
    out = {}
    for off in offsets(total, n):
        for a, b in union:
            if off < b - a:
                t = a + off
                break
            off -= b - a
        else:
            a, b = union[-1]
            t = b - Fraction(1, 1000)
        t_ms = Fraction(math.floor(t * 1000), 1000)
        if t_ms < a:
            t_ms = t
        i = idx.index_at(t_ms)
        out[i] = tuple(float(x) for x in idx.interval(i))
    return union, sorted(out.values())


def main():
    split = json.loads((ROOT / "analysis/audit_b0/split.json").read_text(encoding="utf-8"))
    holdout = set(split["holdout"])
    gt = json.loads((ROOT / "analysis/autoresearch/phase45/scenedetect/gt_shots.json").read_text(encoding="utf-8"))
    ds = Dataset(ROOT / "dataset")
    reqs = {r.case_id: r for name in ("marketing_requests.csv", "sample_marketing_requests.csv")
            for r in ds.requests(ROOT / "dataset" / name) if r.case_id not in holdout}
    sbs = {}
    calls = []
    for run in runs():
        if not (run / "run.json").is_file() or "annotation-" in run.name:
            continue
        d = json.loads((run / "run.json").read_text(encoding="utf-8"))
        if not d.get("ended_at"):
            continue
        for cid in d["case_ids"]:
            tp = run / "traces" / f"{cid}.jsonl"
            if cid in holdout or cid not in reqs or not tp.is_file():
                continue
            ev = [json.loads(x) for x in tp.read_text(encoding="utf-8").splitlines() if x.strip()]
            args = {(e.get("attempt", 1), c["id"]): c["arguments"] for e in ev if e.get("kind") == "assistant"
                    for c in e.get("tool_calls", []) if c["name"] == "inspect_media"}
            for e in ev:
                if e.get("kind") != "tool" or e.get("name") != "inspect_media" or not e.get("ok"):
                    continue
                a = args.get((e.get("attempt", 1), e["call_id"]))
                if not isinstance(a, dict) or not any("displayed_from_ms" in f for f in e["result"]["frames"]):
                    continue
                mode = a.get("mode", "overview")
                win = e["result"].get("played_window_ms")
                if mode not in ("overview", "played_window"):
                    continue
                if mode == "played_window" and not win:
                    win = None
                if cid not in sbs:
                    sbs[cid] = ds.sandbox(reqs[cid])
                ad = next((x for x in sbs[cid].ads if x.ad_id == a["ad_id"]), None)
                ref = next((m for m in ad.media if m.panel == a.get("panel", 0)), None) if ad else None
                if ref is None or ref.path not in gt:
                    continue
                kind = "played_window" if win else "overview"
                calls.append((run.name, cid, kind, ref.path, [tuple(w) for w in win] if win else None))
    media = MediaService(ROOT / "dataset", Path(HERE / "_cache_unused"))
    res = {}
    for name, fn in VARIANTS.items():
        c = Counter()
        per = []
        for _, _, kind, path, win in calls:
            union, frames = picks(media, path, win, 8, fn)
            a0, b0 = float(union[0][0]), float(union[-1][1])
            shots = [s for s in gt[path]["shots"] if s[0] < b0 and s[1] > a0]
            cov = [any(f[0] < s[1] and f[1] > s[0] for f in frames) for s in shots]
            c[f"{kind}_calls"] += 1
            c[f"{kind}_opening_covered"] += cov[0]
            c[f"{kind}_shots"] += len(shots)
            c[f"{kind}_shots_covered"] += sum(cov)
            c[f"{kind}_frames"] += len(frames)
            if len(shots) > 1:
                c[f"{kind}_later_shots"] += len(shots) - 1
                c[f"{kind}_later_shots_covered"] += sum(cov[1:])
            per.append(cov)
        res[name] = (c, per)
    base = res["v1_midpoints"][1]
    out = {"calls": len(calls), "variants": {}}
    for name, (c, per) in res.items():
        lost = sum(1 for p0, p1 in zip(base, per) for x, y in zip(p0, p1) if x and not y)
        gained = sum(1 for p0, p1 in zip(base, per) for x, y in zip(p0, p1) if y and not x)
        lost_later = sum(1 for p0, p1 in zip(base, per) for x, y in zip(p0[1:], p1[1:]) if x and not y)
        out["variants"][name] = {**dict(sorted(c.items())), "shot_pairs_lost_vs_v1": lost,
                                 "later_shot_pairs_lost_vs_v1": lost_later, "shot_pairs_gained_vs_v1": gained}
    (HERE / "replay_sampler.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
