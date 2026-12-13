# Phase 4.5 candidate: Faster Whisper (`faster-whisper`) — experiment log

Build under test: p4.1 (main @2e8384a). Branch `phase45/faster-whisper`. Own venv `code/.venv` in this worktree.
Model cache: `HF_HOME=C:/Users/arsat/.hack-dec/fw-cache` (outside git). Holdout: not read, not run.
All scripts run from the repository root unless noted. All times IST, 2026-12-13.

## 1. 07:58 Gap: does any dev decision or citation depend on speech or audio?

Hypothesis: some dev placement rules or requests can only be decided with the audio track.

Setup / commands:
- `python analysis/autoresearch/phase45/faster-whisper/gap_rules.py`: regex over all 792 `ad_limits.reason` rows
  (silent, dialog, voice, spoken, music, audio, performer, interview, discussion, narrat, presenter, mute, talk, …), mapped
  to cases through `case_scopes`.
- Same regex over `marketing_requests.csv` (500), `sample_marketing_requests.csv` (37), `ads.ad_copy`,
  `ab_tests.changed_element/held_fixed`, `video_segment_metrics`, and `campaign_briefs/`.
- `python analysis/autoresearch/phase45/faster-whisper/gap_video_cases.py <out>`: p4.1 harness-v2 verdicts of every
  dev case with an MP4 ad in scope (reference runs `int-p41-1-d`, `int-p41-2-d`).

Result:
- Requests, A/B `changed_element`, briefs, segment rows: 0 audio terms (only hit: sample `case_32` "designer says").
  `ads.ad_copy`: 1 hit (`@jblaudio` handle), not a rule.
- Rules with an audio-related word map to 6 dev cases. Reading each in-force (signed) rule:

| Dev case | Ads | Rule words | In-force requirement | Needs audio? |
| --- | --- | --- | --- | --- |
| case_237 | ad_21, ad_23 | silent, performer | "Use the silent graphic cut … A live performer opening is outside this booking" | Partly: "silent" can be read as an audio property |
| case_379 | ad_206, ad_207 | dialogue, interview, presenter | signed: "presenter visibly at an open laptop … discussion-only framing is outside" (the dialogue/interview text is in the superseded and next-window rows) | No (visual) |
| case_216, case_456 | ad_194, ad_195 | cast-led, presents | "'Samsung presents' introduction must be visible" / "Fold8 screen explicitly labeled Quick Share" | No (visual) |
| case_268 | ad_202, ad_203 | dialog | "automation setup dialog and its trigger fields" (UI dialog box) | No (visual) |
| case_86 | ad_208, ad_209 | (mute) | regex false positive: "com**mute**r-story" | No |

- 142 of 300 dev cases have an MP4 ad in scope. p4.1 run 1: 142/142 harness-v2 `correct`, regret 0. Run 2: 141/142;
  the miss is `case_581` (regret $32.34), whose requirement is visual ("festive get-together multipack video").
- `case_237` in p4.1: both runs fund ad_23 $135 (the optimum, `pass`, `correct`, high confidence) and reject ad_21
  citing frames ("00:00.600 … gift promise and search line", "opens with a live performer").

Decision: the decision gap on dev is zero cases; one case (`case_237`) could gain a corroborating audio citation.
Per the brief this is "very few": continue only with cheap measurements to document the capability and its
risks; do not integrate unless a measured gain appears.

## 2. 08:05 Install, pins, licences, size, offline use

Command: `uv pip install --python code/.venv/Scripts/python.exe faster-whisper` (after `requirements-dev.txt`).

Result:
- Pins: faster-whisper 1.2.1 (MIT), ctranslate2 4.9.3 (MIT), onnxruntime 1.32.0 (MIT), tokenizers 0.23.3
  (Apache-2.0), huggingface-hub 2.7.0 (Apache-2.0), av 18.1.1 (BSD-3, already a dependency). Silero VAD v6 ONNX is
  bundled inside the wheel (MIT).
- Installed size of the new packages: ctranslate2 66 MB + onnxruntime 49 MB + tokenizers 8 MB + faster_whisper 1.5 MB.
- Weights are not in the wheel. First `WhisperModel(name)` downloads from Hugging Face. Repos and revisions (licence tag
  `mit` on all): `Systran/faster-whisper-tiny` d90ca5fe, `-base` ebe41f70, `-small` 536b0662,
  `mobiuslabsgmbh/faster-whisper-large-v3-turbo` 0a363e91. Original OpenAI Whisper weights: MIT (GitHub repo).
  Cache sizes: tiny 75 MB, base 142 MB, small 464 MB, large-v3-turbo about 1.6 GB.
- Download time here: tiny+base+small 3 min 39 s (about 3 MB/s); large-v3-turbo (1.6 GB) about 9 min.
- Windows without Developer Mode: the HF cache falls back to file copies (symlink warning), no failure.
- Offline: all later runs used `HF_HUB_OFFLINE=1` and succeeded from the cache. A submission would need the weights
  pre-fetched (or vendored, 75–464 MB) plus a pinned revision; network at run time is otherwise required on first use.

## 3. 08:08 Audio inventory and speech presence (VAD)

Command: `code/.venv/Scripts/python.exe analysis/autoresearch/phase45/faster-whisper/inventory_vad.py` → `vad_inventory.json`.

Result (28 MP4s, 564.6 s audio, 270 played windows):
- Every file has one AAC stereo stream (44.1 or 48 kHz). Audio and video streams both start at pts 0 in all 28 files, so
  decoded-audio time equals the original-video time used by `code/orchestrate/media` (audio is 11 ms shorter to 97 ms
  longer than video).
- Silero VAD (default options) marks speech in 19/28 files; in 12 files it marks ≥ 95% of the file, which includes
  music beds (for example Red Bull, Amazon), so VAD alone is not a speech detector for these ads.
- 9/28 files have no VAD speech; one (`cadbury/secret-santa-shushing-santa-10s`, ad_23) is digitally silent
  (RMS −240 dBFS). `cadbury/secret-santa-jeff-6s` (ad_21 and 4 other ads) has VAD speech 1072–6081 ms, so
  3628 ms of speech inside the 0–4700 ms played windows.
- Run time: 56 s wall for all 28 files (decode + VAD), no model download.

## 4. 08:10 Synthetic fixtures with known ground truth

Command: `cd analysis/autoresearch/phase45/faster-whisper && ../../../../code/.venv/Scripts/python.exe fixtures.py <fx> tiny base small`
→ `fixtures_metrics_default_decode.json` (faster-whisper default decode options; entry 6 reruns with the capped options). Inputs: three Windows SAPI ("Microsoft David Desktop", 16 kHz mono) phrases; generator command
in REPORT.md. Built: 5 s digital silence, 5 s 440 Hz tone, 5 s white noise (σ 0.05), a WAV concatenation with
known silence gaps (2000/1500/3000 ms, tail 1000 ms; true onsets 2110, 6915, 13190 ms from waveform energy > −40 dBFS),
the same as MP4 (mpeg4 + AAC), and an MP4 whose audio stream starts at container time ≈1000 ms (first audio pts 936 ms).
Stated tolerance: ±250 ms on the first-word start and last-word end.

Result:

| Fixture | tiny | base | small |
| --- | --- | --- | --- |
| silence 5 s | hallucinated "You" (3580–4980 ms, no_speech_prob 0.83) | "You" (0.73) | "You" (0.86) |
| tone 440 Hz | nothing | nothing | nothing |
| white noise | nothing | nothing | "You" (0.85) |
| concat WAV: phrase WER | 0/0/0 | 0/0/0 | 0/0/0 |
| concat WAV: onset error ms | −210, +145, +210 | −310, −375, −270 | −270, −355, −270 |
| concat WAV: offset error ms | +1350, +155, +30 | −30, −105, −70 | −90, −125, −210 |
| within ±250 ms (both ends) | 2/3 | 0/3 | 0/3 |
| concat MP4 | same as WAV ±40 ms | same ±40 ms | same ±20 ms |
| MP4 audio at +1000 ms, container time | onset −1190…−775 ms | −1210…−730 | −1190…−1170 |

- Word starts are early by a consistent 270–375 ms for base/small (they lie in the silence before each phrase); ends are
  within ±210 ms. The ±250 ms tolerance holds for ends, not for starts; ±400 ms holds for both on base/small.
- Silence and noise produce a one-word hallucination with no_speech_prob 0.73–0.86; the default silence rule
  (no_speech_prob > 0.6 and avg_logprob < −1) does **not** drop it (avg_logprob −0.78 … −0.96). A typed field would need
  an extra filter (for example VAD gating) to avoid a false "speech" fact on the silent Cadbury cut.
- `faster_whisper.decode_audio` ignores the container start pts: with audio starting at 936 ms, all timestamps are ~1 s
  early in the original-video timeline. Dataset files all start at 0 (entry 3), but an integration must add the audio
  stream start offset to stay correct on other inputs.

## 5. 08:15–08:58 Full-corpus transcription: cost blow-up and host limits

Command (first attempt): `transcribe.py <model>` for tiny, base, small, large-v3-turbo; beam 5, word timestamps,
faster-whisper default temperature fallback (0.0 … 1.0), no VAD filter.

Result:
- faster-whisper 1.2.1 raised `IndexError` in `find_alignment` (word timestamps) on one dataset clip with tiny; the
  script now records the error and retries that clip without word timestamps (`word_timestamps_error` field).
- large-v3-turbo failed to load: `MemoryError: bad allocation` in `ctranslate2.models.Whisper` (host had 1.7 GB free of
  16 GB while four other agents ran).
- Decoding cost was unbounded on music clips. Example `red-bull/festive-plans-1` (6 s, sung jingle): tiny took 39 CPU s /
  100 s wall with the default fallback; with temperature 0 only it looped "push it, push it, …" to the token limit
  (60 CPU s). `small` on `amazon/grocery-feeding-a-household` (15 s) took 52.6 CPU s / 603 s wall.
- Under the same contention, timing numbers are inflated; CPU seconds (process time) are less affected than wall time.

Decision: bound the decoder (temperature 0 only, `no_repeat_ngram_size=3`, `max_new_tokens=120`): the Red Bull clip then
took 6.3 CPU s / 3.4 s wall with a plausible line. Rerun tiny/base/small on all 28 files with these options, then
large-v3-turbo on a 6-file subset (the Cadbury cuts for `case_237` and clips whose on-screen text was checked by eye).

## 6. 09:20 Fixtures rerun with the capped decode options

Command: `fixtures.py <fx> tiny base small` (same options as `transcribe.py`) → `fixtures_metrics.json`.

Result: identical to entry 4 within 40 ms (no fallback or cap is reached on clean TTS speech). Silence still gives "You"
on all three models; small also on white noise. Decision: the alignment numbers in entry 4 hold for the capped options.

## 7. 09:03–09:28 Full-corpus transcription (bounded decoder) and independent checks

Commands: `transcribe.py tiny|base|small` (28 files), `transcribe.py large-v3-turbo --subset` (6 files),
`python compare.py` → `compare_metrics.json`. All with `HF_HUB_OFFLINE=1`.

Result:

| | tiny | base | small | large-v3-turbo (6 files) |
| --- | --- | --- | --- | --- |
| CPU s per video / per audio s | 12.4 / 0.61 | 24.2 / 1.20 | 62.4 / 3.10 | 169.2 / 17.4 |
| Wall s per video (contended) | 7.4 | 11.2 | 29.2 | 46.7 |
| WER vs small, 28 files (1140 words) | 0.39 | 0.39 | – | – |
| WER vs turbo, 6 files (106 words) | 0.24 | 0.24 | 0.15 | – |
| Files with only stock hallucination | 8 | 4 | 8 | 1 |
| ad_23 (digitally silent "silent graphic cut") | – | – | Georgian characters 0–9980 ms (nsp 0.82) | "Thank you." (nsp 0.00) |
| word-timestamp errors | 0 | 0 | 0 | 0 |

- On-screen text verified by eye (contact sheets of 8 frames, Read tool): Cadbury `jeff-6s` sign "Send a free gift
  secretly"; Hershey 6 s "HERSHEY'S … Creme Bars"; Samsung `fold8-quick-share` "SAMSUNG presents", "Quick Share";
  Red Bull `festive-plans-1` "Red Bull gives you wiiings." Spoken overlap: Cadbury 4/4 words (all models), Hershey 1/1,
  Samsung "quick share" 2/2 (tiny, turbo) or 1/2 (base, small), Red Bull 0/4 (the jingle sings "It's Christmas time").
- Cadbury ad_21 (`jeff-6s`): every model hears "Send a free gift secretly to someone special." (small: 880–4060 ms;
  VAD 1072–6081 ms), inside the 0–4700 ms played windows. This is the only dev-relevant audio fact, and p4.1 already
  rejects ad_21 from frames.
- `no_speech_prob` does not separate speech from hallucination: real speech segments reach 0.86 (Calico Critters, base);
  stock hallucinations span 0.25–0.73; turbo's false "Thank you." on silence has 0.00.
- Music clips get mis-detected languages (km, nn, cy) with tiny/base/small.

Decision: transcript quality is acceptable on clear speech (small vs turbo WER 0.15), but false speech on the silent cut
(small and turbo) would contradict the correct reading of the only audio-adjacent dev rule. No gain to measure end to end.

## 8. 09:30 Decision

REJECT. No integration, no change to `code/`, `requirements*` or `DEPENDENCIES.md`, no live runs (the integration gate
"measured gain vs p4.1 on the affected dev cases" cannot be met: 0 affected decisions). Evidence and numbers in REPORT.md.
