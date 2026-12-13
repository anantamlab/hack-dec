"""Extract every inspect_media video call from p4.1 reference traces (dev cases and samples only).

Usage: python extract_calls.py <runs_dir> <out.json> run [run ...]
Holdout guard: case ids in analysis/audit_b0/split.json `holdout` are skipped (none are expected).
"""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]


def main(runs_dir: str, out: str, *runs: str) -> None:
    holdout = set(json.loads((ROOT / "analysis/audit_b0/split.json").read_text())["holdout"])
    ads = dict(sqlite3.connect(ROOT / "dataset/ads.sqlite").execute("select ad_id, media_path from ads"))
    calls = []
    skipped = 0
    for run in runs:
        for f in sorted((Path(runs_dir) / run / "traces").glob("*.jsonl")):
            case = f.stem
            if case in holdout:
                skipped += 1
                continue
            args = {}
            for line in f.read_text(encoding="utf-8").splitlines():
                ev = json.loads(line)
                for tc in ev.get("tool_calls") or []:
                    if tc.get("name") == "inspect_media":
                        args[tc["id"]] = tc.get("arguments") or {}
                if ev.get("kind") == "tool" and ev.get("name") == "inspect_media":
                    a = args.get(ev.get("call_id"), {})
                    res = ev.get("result") or {}
                    path = ads.get(a.get("ad_id"), "")
                    if not path.endswith(".mp4"):
                        continue
                    calls.append({"run": run, "case": case, "attempt": ev.get("attempt"), "ad_id": a.get("ad_id"),
                                  "delivery_id": a.get("delivery_id"), "mode": a.get("mode"),
                                  "times_ms": a.get("times_ms"), "question": a.get("question"), "path": path,
                                  "ok": ev.get("ok"), "window_ms": res.get("played_window_ms"),
                                  "obs_id": res.get("observation_id"),
                                  "frames": [[fr.get("displayed_from_ms"), fr.get("displayed_to_ms")]
                                             for fr in res.get("frames") or []]})
    Path(out).write_text(json.dumps(calls))
    print(f"{len(calls)} video calls, holdout files skipped: {skipped}")


if __name__ == "__main__":
    main(*sys.argv[1:])
