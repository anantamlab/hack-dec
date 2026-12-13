"""Phase 4.5 faster-whisper: synthetic fixtures with known ground truth.

  HF_HOME=<cache> HF_HUB_OFFLINE=1 code/.venv/Scripts/python.exe fixtures.py <fixture_dir> [model ...]
<fixture_dir> must hold tts0.wav, tts1.wav, tts2.wav (16 kHz mono, Windows SAPI voice "Microsoft David
Desktop", texts in PHRASES; see EXPERIMENTS.md). Builds silence, tone, known-offset concatenations (WAV and
MP4, one MP4 with the audio stream starting 1000 ms into the container), transcribes each with every model,
and writes fixtures_metrics.json next to this script. Ground-truth onsets come from the TTS waveform energy,
independent of Whisper.
"""
from __future__ import annotations

import json
import sys
import time
import wave
from fractions import Fraction
from pathlib import Path

import av
import numpy as np
from faster_whisper import WhisperModel
from faster_whisper.audio import decode_audio

from common import wer

HERE = Path(__file__).parent
SR = 16000
PHRASES = ["Order ahead with the app and skip the line today.",
           "Pick up your drink in five minutes at the counter.",
           "Send a free gift in secret to someone special."]
# Layout of the concatenation: (silence_ms_before, phrase index)
LAYOUT = [(2000, 0), (1500, 1), (3000, 2)]
TAIL_MS = 1000
TOL_MS = 250  # stated tolerance for word-boundary alignment


def read_wav(p: Path) -> np.ndarray:
    with wave.open(str(p)) as w:
        assert w.getframerate() == SR and w.getnchannels() == 1
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768


def write_wav(p: Path, x: np.ndarray) -> None:
    with wave.open(str(p), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())


def active_span_ms(x: np.ndarray, thr_db: float = -40.0) -> tuple[int, int]:
    """First and last 10 ms frame whose RMS exceeds thr_db: the true speech onset/offset."""
    n = SR // 100
    fr = x[: len(x) // n * n].reshape(-1, n)
    db = 20 * np.log10(np.sqrt((fr**2).mean(axis=1)) + 1e-12)
    idx = np.nonzero(db > thr_db)[0]
    return int(idx[0] * 10), int((idx[-1] + 1) * 10)


def write_mp4(p: Path, x: np.ndarray, audio_start_ms: int = 0) -> None:
    """Black 10 fps video + AAC audio. audio_start_ms shifts the first audio pts inside the container."""
    dur_s = len(x) / SR + audio_start_ms / 1000
    with av.open(str(p), "w") as c:
        vs = c.add_stream("mpeg4", rate=10)
        vs.width, vs.height, vs.pix_fmt = 160, 120, "yuv420p"
        as_ = c.add_stream("aac", rate=SR)
        as_.layout = "mono"
        for i in range(int(dur_s * 10)):
            f = av.VideoFrame.from_ndarray(np.zeros((120, 160, 3), np.uint8), format="rgb24")
            f.pts = i
            for pk in vs.encode(f):
                c.mux(pk)
        for pk in vs.encode():
            c.mux(pk)
        off = int(audio_start_ms * SR / 1000)
        for i in range(0, len(x), 1024):
            chunk = x[i:i + 1024]
            f = av.AudioFrame.from_ndarray(chunk.reshape(1, -1).astype(np.float32), format="fltp", layout="mono")
            f.sample_rate, f.pts, f.time_base = SR, off + i, Fraction(1, SR)
            for pk in as_.encode(f):
                c.mux(pk)
        for pk in as_.encode():
            c.mux(pk)


def first_audio_pts_ms(p: Path) -> int:
    with av.open(str(p)) as c:
        s = c.streams.audio[0]
        for fr in c.decode(s):
            return round(float(fr.pts * fr.time_base) * 1000)
    return 0


def build(fx: Path) -> dict:
    tts = [read_wav(fx / f"tts{i}.wav") for i in range(3)]
    rng = np.random.default_rng(0)
    write_wav(fx / "silence_5s.wav", np.zeros(5 * SR, np.float32))
    t = np.arange(5 * SR) / SR
    write_wav(fx / "tone440_5s.wav", 0.3 * np.sin(2 * np.pi * 440 * t).astype(np.float32))
    write_wav(fx / "noise_5s.wav", (0.05 * rng.standard_normal(5 * SR)).astype(np.float32))
    parts, truth, pos = [], [], 0
    for sil, k in LAYOUT:
        parts.append(np.zeros(sil * SR // 1000, np.float32))
        pos += sil
        on, off = active_span_ms(tts[k])
        truth.append({"phrase": k, "text": PHRASES[k], "onset_ms": pos + on, "offset_ms": pos + off})
        parts.append(tts[k])
        pos += round(len(tts[k]) / SR * 1000)
    parts.append(np.zeros(TAIL_MS * SR // 1000, np.float32))
    x = np.concatenate(parts)
    write_wav(fx / "concat.wav", x)
    write_mp4(fx / "concat.mp4", x)
    write_mp4(fx / "concat_audio_at_1000ms.mp4", x, audio_start_ms=1000)
    return {"truth": truth, "total_ms": round(len(x) / SR * 1000),
            "mp4_first_audio_pts_ms": {n: first_audio_pts_ms(fx / n) for n in
                                       ("concat.mp4", "concat_audio_at_1000ms.mp4")}}


def transcribe(model: WhisperModel, path: Path) -> list[dict]:
    segs, _ = model.transcribe(str(path), beam_size=5, word_timestamps=True, vad_filter=False,
                               condition_on_previous_text=False, language="en", temperature=[0.0],
                               no_repeat_ngram_size=3, max_new_tokens=120)  # same options as transcribe.py
    return [{"start_ms": round(s.start * 1000), "end_ms": round(s.end * 1000), "text": s.text.strip(),
             "avg_logprob": round(s.avg_logprob, 3), "no_speech_prob": round(s.no_speech_prob, 3),
             "words": [[round(w.start * 1000), round(w.end * 1000), w.word.strip()] for w in s.words or []]}
            for s in segs]


def align(truth: list[dict], segs: list[dict], shift_ms: int = 0) -> list[dict]:
    """Match each true phrase to the words inside its true span (+-1 s); report boundary errors."""
    words = [w for s in segs for w in s["words"]]
    out = []
    for t in truth:
        lo, hi = t["onset_ms"] + shift_ms - 1000, t["offset_ms"] + shift_ms + 1000
        ws = [w for w in words if lo <= (w[0] + w[1]) / 2 <= hi]
        if not ws:
            out.append({"phrase": t["phrase"], "found": False})
            continue
        e_on, e_off = ws[0][0] - (t["onset_ms"] + shift_ms), ws[-1][1] - (t["offset_ms"] + shift_ms)
        out.append({"phrase": t["phrase"], "found": True, "onset_err_ms": e_on, "offset_err_ms": e_off,
                    "within_tol": abs(e_on) <= TOL_MS and abs(e_off) <= TOL_MS,
                    "wer": round(wer(t["text"], " ".join(w[2] for w in ws))[0], 3)})
    return out


def main() -> None:
    fx = Path(sys.argv[1])
    models = sys.argv[2:] or ["tiny", "base", "small"]
    meta = build(fx)
    res = {"tolerance_ms": TOL_MS, **meta, "models": {}}
    for m in models:
        wm = WhisperModel(m, device="cpu", compute_type="int8", cpu_threads=4)
        r: dict = {}
        for name in ("silence_5s.wav", "tone440_5s.wav", "noise_5s.wav"):
            segs = transcribe(wm, fx / name)
            r[name] = {"segments": [{k: s[k] for k in ("start_ms", "end_ms", "text", "avg_logprob", "no_speech_prob")}
                                    for s in segs]}
        for name, shift in (("concat.wav", 0), ("concat.mp4", 0), ("concat_audio_at_1000ms.mp4", 1000)):
            t0 = time.process_time()
            segs = transcribe(wm, fx / name)
            r[name] = {"cpu_s": round(time.process_time() - t0, 2),
                       "decoded_len_ms": round(len(decode_audio(str(fx / name))) / SR * 1000),
                       "align_container_time": align(meta["truth"], segs, shift),
                       "align_stream_time": align(meta["truth"], segs, 0) if shift else None,
                       "segments": [{k: s[k] for k in ("start_ms", "end_ms", "text", "no_speech_prob")} for s in segs]}
        res["models"][m] = r
        print(m, json.dumps({k: (v.get("align_container_time") or [s["text"] for s in v["segments"]])
                             for k, v in r.items()}))
    (HERE / "fixtures_metrics.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
