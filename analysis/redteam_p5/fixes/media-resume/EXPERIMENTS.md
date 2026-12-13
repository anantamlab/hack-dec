# P5-19 and P5-13: opening frame in sheets, identity-keyed resume

Date: 2026-12-13 (IST). Branch `phase5/media-resume` from `578bc91`.

## P5-19: overview omits the opening shot

Hypothesis: `MediaService.sample` puts its n times at the midpoints of n equal slices. The first
time is at `total / 2n` (about 0.94 s for a 15 s video and n = 8). An opening shot shorter than that
is never on the sheet.

Reproduction (failing test first):
`code/tests/test_c_media.py::test_sample_includes_opening_displayed_frame_same_budget` failed on the
base code (`AssertionError`, first sampled frame index was not 0).

Change: `code/orchestrate/media/__init__.py`. New `_sample_offsets(total, n)`: offset 0 (the frame
displayed at the window start, `pts <= t < next_pts`) and the midpoints of slices 2..n. The count n
is unchanged, so the sheet size and the image token cost are unchanged. `SAMPLER_VERSION = 2`.
The played-window sheet uses the same rule, so it starts at the window start.

Cache: the pixel cache holds only single frames keyed by `sha256 | exact pts | crop | long_edge`.
No sampled set and no sheet is cached, so a new sampler cannot get an old selection. I did not
add the sampler version to the frame key: the frame bytes do not depend on the sampler, and a new
key would only force re-decodes. The build digest (P5-13) includes `media/__init__.py`, so a
sampler change also invalidates resumed rows.

Measurement: `replay_sampler.py` (offline, video index only, no pixels). It rebuilds every
recorded `inspect_media` overview / played-window call (dev + sample cases only; holdout ids
excluded through `split.json`) from int-p41-*, cmp-p41-*, int-rep581-*, p45-int-*, p5fix-*, rt-*
traces, with Phase 4.5 shot labels (`gt_shots.json`). Output: `replay_sampler.json`.

| variant | overview opening covered (285 calls) | overview later shots covered (2091) | played-window opening covered (209) | played later shots (333) | distinct frames | shot pairs lost vs v1 |
|---|---|---|---|---|---|---|
| v1 midpoints (old) | 248 (37 missed) | 1238 | 197 | 319 | 2280 / 1672 | 0 |
| **v2 opening + midpoints (chosen)** | **285** | 1226 (-12, -0.6 pp) | **209** | 319 | 2280 / 1672 | 12 |
| left edges k/n | 285 | 1250 | 209 | 313 | 2280 / 1672 | 370 |
| start and end evenly | 285 | 1195 | 209 | 313 | 2280 / 1672 | 311 |

All shots covered: overview 1486 -> 1511, played window 516 -> 528. v2 moves one time only, so it
changes the fewest shot-coverage pairs (12 lost, 49 gained). Left edges cover 24 more later shots
but change 370 pairs and lose the closing part; I kept the smaller change.

Decision: v2.

## P5-13: resume reuses a row after a build, configuration, evidence or media change

Hypothesis: `runner._resumable_ok` checks only the config digest (settings + prompt version) and
the sandbox digest (evidence rows and media paths). It does not see the build or the media bytes.

Reproduction (failing test first): `code/tests/test_p5_resume_identity.py` fails on the base code
(`ImportError: cannot import name 'build_digest'`; the base has no identity check at all).

Change:
- `code/orchestrate/pipeline.py`: `build_digest()` = sha256 of every file of the `orchestrate`
  package (no bytecode, CRLF read as LF), computed once per run. `media_identity(sb, media)` =
  content sha256 of every media file of every ad in the case sandbox. The per-case identity is
  `{build, config, evidence, media, media_files}`. `run.json` gets `build_digest`.
- `code/orchestrate/runner/__init__.py`: optional `case_identity` callback. An accepted row is reused
  only when the stored identity equals the new one. The case file stores `identity`, and on a rerun
  `rerun_reason` (for example `identity changed: media, media_files`) and `previous_identity`.
  Checkpoints without an identity rerun (`no identity stored`).
- `code/orchestrate/media/__init__.py`: `content_sha256(path)` uses the existing hash cache
  (path, size, mtime).

Tests (`test_p5_resume_identity.py`): run -> interrupted case -> resume reruns only that case;
unchanged -> nothing reruns; new bytes of one asset at the same path -> only the two cases that see
it rerun; build change -> all rerun; line-ending-only and bytecode changes keep the build digest.

Cost: one package hash per run (about 100 files); media hashes are cached per process, so each
file is read once per run (26 MB dataset).

## Live smoke (run id `p5-media-resume-1`, 5 sample cases with video ads, muse-ember)

1. Run `case_01,case_04,case_07,case_10,case_12`, concurrency 2. Hard kill (Stop-Process -Force)
   after 3 cases were accepted; case_10 and case_12 stayed `running`.
2. Resume, same command: `accepted 5, skipped 3`; case_10 and case_12 reran with
   `rerun_reason = previous status running`.
3. Resume with a config copy whose `dataset` is a copy with new bytes appended to
   `media/att/bring-your-phone-still-1448495016928983.jpg` (only case_07 sees it):
   `accepted 5, skipped 4`; only case_07 reran, `rerun_reason = identity changed: media, media_files`.
4. `main.py evaluate` (harness-v2): 5/5 pass (32 other sample cases not run).
5. Every live overview / played-window sheet starts at `displayed_from_ms = 0.0` (the window start).

Cost: $0.0097 total. Suite: 785 passed, 13 skipped, 1 xfailed.

## False-positive replay

Not applicable: no new verifier rejection. The changes are a sampler time rule and a resume rule.
