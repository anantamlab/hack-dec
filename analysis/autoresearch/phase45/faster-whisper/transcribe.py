"""Phase 4.5 faster-whisper: transcribe every dataset video with one model, record CPU time.

  HF_HOME=<cache> HF_HUB_OFFLINE=1 code/.venv/Scripts/python.exe transcribe.py <model> [<file> ...]
<model>: tiny | base | small | large-v3-turbo (int8, CPU, 4 threads). Without files: all dataset MP4s;
`--subset`: the six SUBSET files only.
Writes transcripts_<model>.json (or prints when files are given). Times are ms from the start of the
decoded audio stream; every dataset audio stream starts at 0 ms (vad_inventory.json), the same origin as
the video pts used by code/orchestrate/media.
"""
from __future__ import annotations

import json
import sqlite3
import sys
import time
from pathlib import Path

from faster_whisper import WhisperModel

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).parent
THREADS = 4
TEMPS = [0.0]  # no temperature fallback; with the n-gram and token caps below this bounds cost on music clips (EXPERIMENTS.md entry 5)
# Subset used under host contention: Cadbury cuts (case_237) + clips with on-screen text verified by eye.
SUBSET = ["media/cadbury/secret-santa-jeff-6s-1654608049659933.mp4",
          "media/cadbury/secret-santa-shushing-santa-10s-4489686971290814.mp4",
          "media/cadbury/secret-santa-jeff-15s-1869056634436699.mp4",
          "media/red-bull/festive-plans-1-1141689365129194.mp4",
          "media/hersheys/creme-bars-6s-1071196952278470.mp4",
          "media/samsung/fold8-quick-share-2640137879781161.mp4"]


def run(model: WhisperModel, path: str) -> dict:
    try:
        return _run(model, path, True)
    except Exception as e:  # faster-whisper 1.2.1 find_alignment IndexError on some inputs
        r = _run(model, path, False)
        r["word_timestamps_error"] = f"{type(e).__name__}: {str(e)[:120]}"
        return r


def _run(model: WhisperModel, path: str, words: bool) -> dict:
    c0, w0 = time.process_time(), time.perf_counter()
    segs, info = model.transcribe(path, beam_size=5, word_timestamps=words, vad_filter=False,
                                  condition_on_previous_text=False, temperature=TEMPS,
                                  no_repeat_ngram_size=3, max_new_tokens=120)
    out = []
    for s in segs:
        out.append({"start_ms": round(s.start * 1000), "end_ms": round(s.end * 1000), "text": s.text.strip(),
                    "avg_logprob": round(s.avg_logprob, 3), "no_speech_prob": round(s.no_speech_prob, 3),
                    "words": [[round(w.start * 1000), round(w.end * 1000), w.word.strip(), round(w.probability, 3)]
                              for w in (s.words or [])]})
    return {"language": info.language, "language_probability": round(info.language_probability, 3),
            "duration_ms": round(info.duration * 1000), "cpu_s": round(time.process_time() - c0, 2),
            "wall_s": round(time.perf_counter() - w0, 2), "segments": out}


def main() -> None:
    name, files = sys.argv[1], sys.argv[2:]
    subset = files == ["--subset"]
    if subset:
        files = []
    c0, w0 = time.process_time(), time.perf_counter()
    model = WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=THREADS)
    load = {"cpu_s": round(time.process_time() - c0, 2), "wall_s": round(time.perf_counter() - w0, 2)}
    if files:
        for f in files:
            print(json.dumps({"file": f, **run(model, f)}, indent=1))
        return
    paths = sorted({p for (p,) in sqlite3.connect(ROOT / "dataset/ads.sqlite").execute(
        "select media_path from ads where media_path like '%.mp4'")})
    if subset:
        paths = SUBSET
    res = {"model": name, "compute_type": "int8", "cpu_threads": THREADS, "load": load, "videos": {}}
    for p in paths:
        r = run(model, str(ROOT / "dataset" / p))
        res["videos"][p] = r
        print(f"{name} {p[:55]:55s} lang={r['language']} cpu={r['cpu_s']}s wall={r['wall_s']}s segs={len(r['segments'])}"
              + (" WORD_TS_ERROR" if "word_timestamps_error" in r else ""), flush=True)
    (HERE / f"transcripts_{name}.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
