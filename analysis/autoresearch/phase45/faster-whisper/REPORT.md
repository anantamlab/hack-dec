# Phase 4.5 — Faster Whisper (timestamped speech evidence): REPORT

Decision: **REJECT** (no integration, no dependency change). Build p4.1 stays as is.
Date 2026-12-13. Branch `phase45/faster-whisper` from main @2e8384a. Holdout not read or run. No live model runs
(integration was gated on a measured gain, and the gap analysis found no case to gain).

## 1. Why: no dev decision depends on audio

| Check | Result |
| --- | --- |
| Requests (500 + 37 samples), A/B `changed_element`/`held_fixed`, briefs, segment rows: audio words | 0 (one sample says "designer says") |
| `ad_limits.reason` rows with an audio-related word, dev cases | 6 cases; 5 are visual rules or regex false positives (`case_86` "com**mute**r") |
| Dev case where an in-force rule can be read as audio | 1: `case_237` "Use the silent graphic cut … A live performer opening is outside this booking" |
| p4.1 on `case_237` (2 runs) | 2/2 fund ad_23 $135, harness-v2 `pass`, `correct`, regret 0; ad_21 rejected from frames |
| p4.1 on the 142 dev cases with a video ad | run 1: 142/142 `correct`; run 2: 141/142 (`case_581`, visual "festive get-together multipack video") |

So the maximum decision gain on dev is 0 cases; the citation gain is one optional corroborating line in one case
(ad_21 says "Send a free gift secretly to someone special."; ad_23 is digitally silent, RMS −240 dBFS).

## 2. Measured capability (28 dataset MP4s, 564.6 s audio, 270 played windows)

| Metric | tiny int8 | base int8 | small int8 | large-v3-turbo int8 |
| --- | --- | --- | --- | --- |
| CPU s per video (process time, 4 threads) | 12.4 | 24.2 | 62.4 | 169.2 (6-file subset) |
| CPU s per audio s | 0.61 | 1.20 | 3.10 | 17.4 (subset) |
| Wall s per video (contended host) | 7.4 | 11.2 | 29.2 | 46.7 (subset) |
| Model load CPU s | 2.1 | 3.2 | 7.7 | 23.0 (first try: `MemoryError`) |
| Weights (HF cache) | 75 MB | 142 MB | 464 MB | 1.6 GB |
| Word error rate vs small (all 28 files, 1140 ref words) | 0.39 | 0.39 | – | – |
| WER vs large-v3-turbo (6-file subset, 106 ref words) | 0.24 | 0.24 | 0.15 | – |
| Files whose only output is a stock hallucination ("Thank you for watching!", "[music]") | 8/28 | 4/28 | 8/28 | 1/6 |
| Digitally silent ad_23 (`case_237`) | no segment | no segment | **hallucinated Georgian characters 0–9980 ms** (no_speech_prob 0.82, avg_logprob −0.74: kept by the default filter) | **"Thank you."** (no_speech_prob 0.00) |
| On-screen words also spoken (Cadbury 6 s / Hershey 6 s / Samsung Quick Share / Red Bull tagline) | 4/4, 1/1, 2/2, 0/4 | 4/4, 1/1, 1/2, 0/4 | 4/4, 1/1, 1/2, 0/4 | 4/4, 1/1, 2/2, 0/4 |
| Language mis-detections on music clips | km, nn | cy, km | nn | none (subset) |

Decode options: beam 5, word timestamps, temperature 0 only, `no_repeat_ngram_size=3`, `max_new_tokens=120`,
`condition_on_previous_text=False`, no VAD filter. With the faster-whisper defaults (temperature fallback, no caps)
cost was unbounded on sung or music clips (Red Bull 6 s: 39–60 CPU s with tiny; looping "push it, push it, …").
Red Bull: the sung lyric ("It's Christmas time") is not the on-screen tagline, so on-screen text is only a partial
ground truth. Host caveat: four other agents ran at the same time (CPU load 56–64%, 1.7 GB free RAM); wall times are inflated.

Speech presence (Silero VAD v6, bundled): VAD marks speech in 19/28 files and ≥ 95% of 12 files, music included, so it
does not separate speech from music beds here. Whisper's `no_speech_prob` does not separate them either: real speech
segments reach 0.86 (Calico Critters, base) while stock hallucinations span 0.25–0.73 (all three models, 378 segments).

Timestamp alignment (synthetic fixtures: SAPI speech at known offsets, ground truth from waveform energy; capped and
default decode options gave the same numbers within 40 ms). Word starts are early by a steady 270–375 ms on base/small:

| Fixture result | tiny | base | small |
| --- | --- | --- | --- |
| Phrase WER (3 phrases, WAV and MP4) | 0, 0, 0 | 0, 0, 0 | 0, 0, 0 |
| First-word start error (ms) | −230 … +210 | −375 … −270 | −355 … −270 |
| Last-word end error (ms) | +30 … **+1350** | −105 … −30 | −210 … −90 |
| Within ±250 ms / ±400 ms (both ends) | 2/3 / 2/3 | 0/3 / 3/3 | 0/3 / 3/3 |
| 5 s digital silence / 440 Hz tone / white noise | "You" (nsp 0.83) / – / – | "You" (0.73) / – / – | "You" (0.86) / – / "You" (0.85) |
| MP4 with audio stream at +936 ms | starts −1190 … −775 ms: `decode_audio` drops the container start pts | −1210 … −730 | −1190 … −795 |

All 28 dataset files have audio and video starting at pts 0, so on this dataset decoded-audio time equals the
original-video time used by `code/orchestrate/media`; an integration would still need to add the stream start offset.

## 3. Licence, pins, size, offline use

- Code: faster-whisper 1.2.1 MIT; ctranslate2 4.9.3 MIT; onnxruntime 1.32.0 MIT; tokenizers 0.23.3 Apache-2.0;
  huggingface-hub 2.7.0 Apache-2.0; Silero VAD v6 ONNX (bundled) MIT. New install size ≈ 125 MB.
- Weights: `Systran/faster-whisper-{tiny,base,small}` and `mobiuslabsgmbh/faster-whisper-large-v3-turbo`, HF licence tag
  MIT (OpenAI Whisper weights MIT). Revisions: tiny d90ca5fe, base ebe41f70, small 536b0662, turbo 0a363e91.
- Not in the wheel: first use downloads from Hugging Face (about 3 MB/s here: tiny+base+small 3 min 39 s, turbo ≈ 9 min).
  Offline reproducibility needs a pre-filled cache or vendored weights (75–464 MB, not suitable for git) plus pinned
  revisions; all measurements here ran with `HF_HUB_OFFLINE=1` from `HF_HOME=C:/Users/arsat/.hack-dec/fw-cache`.
- Windows without Developer Mode: the HF cache uses file copies (warning only).

## 4. Reliability findings

1. `IndexError` in `find_alignment` (word timestamps) on one dataset clip with default decode options (tiny).
2. `MemoryError` loading large-v3-turbo while the host had 1.7 GB free.
3. Hallucinations on non-speech audio in 4–8 of 28 files per model, plus a false transcript on the digitally silent
   "silent graphic cut" from small (Georgian characters) and from large-v3-turbo ("Thank you.", no_speech_prob 0.00). In `case_237` that false fact contradicts the correct reading of the rule, so the
   feature has a concrete path to a wrong rejection.
4. A spoken mention can differ from what is shown: Samsung `fold8-quick-share` says "Quick Share" in dialogue, while the
   in-force rule of `case_456` requires a screen *visibly* labelled Quick Share. A transcript field invites the wrong
   evidence type for visual rules.

## 5. Decision and what would change it

REJECT: zero dev decisions depend on audio, p4.1 already decides the one audio-adjacent case correctly in both runs, and
the measured failure modes (hallucination on silence and music, unbounded decode cost without caps, word-start bias,
weights download) add risk without a measurable gain. Retain the current frame-based `inspect_media`.

Would change it: requests or rules that name spoken content (voice-over claims, spoken offers or CTAs, audio tags), or a
graded case where p4.1 fails because it cannot hear the creative. Then integrate as an optional `transcript` field on
`inspect_media` (config flag, default off), gated by VAD + `no_speech_prob` + a stock-phrase filter, with the audio stream
start offset added and segments clipped to the played window.

## 6. Files

`EXPERIMENTS.md` (dated log), `gap_rules.py`, `gap_video_cases.py`, `inventory_vad.py` → `vad_inventory.json`,
`transcribe.py` → `transcripts_<model>.json`, `fixtures.py` → `fixtures_metrics.json` (capped options) and
`fixtures_metrics_default_decode.json`, `compare.py` → `compare_metrics.json`, `common.py`.
Fixture speech: Windows SAPI (voice "Microsoft David Desktop", 16 kHz mono, texts in `fixtures.py`); WAV/MP4 fixtures are
regenerated by `fixtures.py` and not committed.
