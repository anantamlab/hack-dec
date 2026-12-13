"""Phase 4.5 faster-whisper: audio inventory and speech presence (VAD) per video.

Run from the repository root with the experiment venv:
  HF_HOME=<cache> code/.venv/Scripts/python.exe analysis/autoresearch/phase45/faster-whisper/inventory_vad.py
Writes vad_inventory.json next to this script. No model download: Silero VAD v6 ships inside faster-whisper.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

import av
import numpy as np
from faster_whisper.audio import decode_audio
from faster_whisper.vad import VadOptions, get_speech_timestamps

ROOT = Path(__file__).resolve().parents[4]
DS = ROOT / "dataset"
OUT = Path(__file__).with_name("vad_inventory.json")
SR = 16000


def played_windows() -> dict[str, list[tuple[str, int, int]]]:
    """media_path -> [(delivery_id, start_ms, end_ms)] played windows (union of segment rows)."""
    ads = dict(sqlite3.connect(DS / "ads.sqlite").execute("select ad_id, media_path from ads"))
    d2a = dict(sqlite3.connect(DS / "delivery_report.sqlite").execute("select delivery_id, ad_id from delivery_report"))
    out: dict[str, list] = {}
    q = "select delivery_id, min(segment_start_ms), max(segment_end_ms) from video_segment_metrics group by delivery_id"
    for did, s, e in sqlite3.connect(DS / "video_segment_metrics.sqlite").execute(q):
        p = ads.get(d2a.get(did))
        if p:
            out.setdefault(p, []).append((did, s, e))
    return out


def overlap_ms(spans: list[tuple[int, int]], s: int, e: int) -> int:
    return sum(max(0, min(b, e) - max(a, s)) for a, b in spans)


def main() -> None:
    con = sqlite3.connect(DS / "ads.sqlite")
    rows = con.execute("select ad_id, media_path from ads where media_path like '%.mp4'").fetchall()
    by_path: dict[str, list[str]] = {}
    for ad, p in rows:
        by_path.setdefault(p, []).append(ad)
    pw = played_windows()
    result = []
    for path in sorted(by_path):
        f = DS / path
        sha = hashlib.sha256(f.read_bytes()).hexdigest()
        with av.open(str(f)) as c:
            a = next((s for s in c.streams if s.type == "audio"), None)
            v = next(s for s in c.streams if s.type == "video")
            dur_ms = round(float(v.duration * v.time_base) * 1000) if v.duration else None
            ainfo = None if a is None else {"codec": a.codec_context.name, "rate": a.rate, "channels": a.channels,
                                            "start_ms": round(float((a.start_time or 0) * a.time_base) * 1000)}
            vstart = round(float((v.start_time or 0) * v.time_base) * 1000)
        audio = decode_audio(str(f), sampling_rate=SR)
        rms_db = float(20 * np.log10(np.sqrt(np.mean(audio**2)) + 1e-12)) if audio.size else None
        spans = [(int(t["start"] / SR * 1000), int(t["end"] / SR * 1000))
                 for t in get_speech_timestamps(audio, VadOptions(), sampling_rate=SR)]
        speech_ms = sum(b - a for a, b in spans)
        windows = [{"delivery_id": d, "start_ms": s, "end_ms": e, "speech_ms_in_window": overlap_ms(spans, s, e)}
                   for d, s, e in sorted(pw.get(path, []))]
        result.append({"media_path": path, "ad_ids": sorted(by_path[path]), "sha256": sha,
                       "video_duration_ms": dur_ms, "video_start_ms": vstart, "audio": ainfo,
                       "audio_len_ms": round(len(audio) / SR * 1000), "rms_dbfs": round(rms_db, 1) if rms_db else None,
                       "vad_speech_spans_ms": spans, "speech_ms": speech_ms,
                       "speech_ratio": round(speech_ms / max(1, len(audio) / SR * 1000), 3),
                       "played_windows": windows})
        print(f"{path[:60]:60s} dur={dur_ms} rms={result[-1]['rms_dbfs']} speech={speech_ms}ms "
              f"win_with_speech={sum(1 for w in windows if w['speech_ms_in_window'] > 0)}/{len(windows)}")
    OUT.write_text(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
