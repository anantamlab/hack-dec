"""Phase 4.5 faster-whisper: model agreement, CPU time, on-screen keyword checks -> compare_metrics.json.

  python compare.py   (reads transcripts_<model>.json and vad_inventory.json next to this script)
Reference: small on all 28 files; large-v3-turbo on the transcribe.py SUBSET (host limits).
Segments with no_speech_prob >= 0.6 and avg_logprob < -1 are treated as non-speech
(the faster-whisper default silence rule).
"""
from __future__ import annotations

import json
from pathlib import Path

from common import norm_words, wer

HERE = Path(__file__).parent
MODELS = ["tiny", "base", "small", "large-v3-turbo"]
# On-screen text verified by viewing frames (Read tool on contact sheets, EXPERIMENTS.md entry 7).
ONSCREEN = {"media/cadbury/secret-santa-jeff-6s-1654608049659933.mp4": ["send", "free", "gift", "secretly"],
            "media/red-bull/festive-plans-1-1141689365129194.mp4": ["red", "bull", "gives", "you"],
            "media/samsung/fold8-quick-share-2640137879781161.mp4": ["quick", "share"],
            "media/hersheys/creme-bars-6s-1071196952278470.mp4": ["hershey's"]}


STOCK = ("thank you for watching", "thanks for watching", "thank you", "music playing", "music")


def stock_only(v: dict) -> bool:
    """True when every kept segment is a known Whisper stock hallucination (or there is no segment)."""
    t = " ".join(norm_words(speech_text(v)))
    return all(" ".join(norm_words(s["text"])).startswith(STOCK) or not norm_words(s["text"])
               for s in v["segments"]) and bool(t)


def speech_text(v: dict) -> str:
    return " ".join(s["text"] for s in v["segments"]
                    if not (s["no_speech_prob"] >= 0.6 and s["avg_logprob"] < -1.0))


def agreement(tr: dict, ref_name: str, paths: list[str]) -> dict:
    out = {}
    for m, t in tr.items():
        if m == ref_name:
            continue
        edits = words = 0
        for p in paths:
            _, e, n = wer(speech_text(tr[ref_name]["videos"][p]), speech_text(t["videos"][p]))
            edits, words = edits + e, words + n
        out[m] = {"corpus_wer": round(edits / max(1, words), 3), "ref_words": words}
    return out


def main() -> None:
    tr = {m: json.loads((HERE / f"transcripts_{m}.json").read_text()) for m in MODELS
          if (HERE / f"transcripts_{m}.json").exists()}
    vad = {x["media_path"]: x for x in json.loads((HERE / "vad_inventory.json").read_text())}
    full = [m for m in tr if len(tr[m]["videos"]) == len(vad)]
    out: dict = {"per_model": {}, "per_video": {}}
    for m, t in tr.items():
        vids = t["videos"]
        audio_s = sum(v["duration_ms"] for v in vids.values()) / 1000
        cpu = sum(v["cpu_s"] for v in vids.values())
        out["per_model"][m] = {"videos": len(vids), "load_cpu_s": t["load"]["cpu_s"], "load_wall_s": t["load"]["wall_s"],
                               "cpu_s_total": round(cpu, 1), "cpu_s_per_video": round(cpu / len(vids), 2),
                               "cpu_s_per_audio_s": round(cpu / audio_s, 3),
                               "wall_s_per_video": round(sum(v["wall_s"] for v in vids.values()) / len(vids), 2),
                               "word_ts_errors": sum(1 for v in vids.values() if "word_timestamps_error" in v),
                               "files_stock_hallucination_only": sorted(p.split("/")[-1][:40] for p, v in vids.items()
                                                                        if stock_only(v)),
                               "files_no_segments": sum(1 for v in vids.values() if not v["segments"]),
                               "languages": sorted({v["language"] for v in vids.values()})}
    if "small" in full:
        out["agreement_vs_small_all28"] = agreement({m: tr[m] for m in full}, "small", sorted(vad))
    if "large-v3-turbo" in tr:
        sub = sorted(tr["large-v3-turbo"]["videos"])
        out["agreement_vs_turbo_subset"] = agreement(tr, "large-v3-turbo", sub)
    for p in sorted(vad):
        row = {"ad_ids": vad[p]["ad_ids"], "duration_ms": vad[p]["audio_len_ms"], "rms_dbfs": vad[p]["rms_dbfs"],
               "vad_speech_ms": vad[p]["speech_ms"]}
        for m in tr:
            v = tr[m]["videos"].get(p)
            if v is None:
                continue
            row[m] = {"text": speech_text(v)[:200], "stock_only": stock_only(v),
                      "max_no_speech_prob": max((s["no_speech_prob"] for s in v["segments"]), default=None)}
            if p in ONSCREEN:
                hw = set(norm_words(speech_text(v)))
                row[m]["onscreen_hit"] = f"{sum(w in hw for w in ONSCREEN[p])}/{len(ONSCREEN[p])}"
        out["per_video"][p] = row
    (HERE / "compare_metrics.json").write_text(json.dumps(out, indent=1))
    print(json.dumps({k: v for k, v in out.items() if k != "per_video"}, indent=1))


if __name__ == "__main__":
    main()
