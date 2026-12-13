# Phase 4.5 · PySceneDetect (scene detection for visual evidence coverage) · experiment log

Branch `phase45/scenedetect` from main `2e8384a` (build p4.1). Own venv `code/.venv` in this worktree.
All scripts are in this folder. `$S` = a scratch folder outside git (decoded scores, review sheets, synthetic clips).
Holdout: no holdout case was run or read. `extract_calls.py` skips split.json `holdout` ids (0 skipped).

## 2026-12-13 08:00 IST · E0 · setup and install

- Hypothesis: none yet; check cost of the candidate.
- Command: `uv pip install scenedetect==0.6.7.1` into the worktree venv.
- Result: `import scenedetect` fails with `ModuleNotFoundError: OpenCV could not be found` even when only the
  PyAV backend is used. 0.6.7.1 imports `cv2` at package import. Added `opencv-python-headless==5.1.0.95`.
  Sizes: scenedetect 0.9 MB, cv2 126 MB (current venv has av 4.1 MB, numpy 25 MB). Extra deps: click, platformdirs, tqdm.
  No model weights, no download, no network at run time.
- Decision: continue the measurement; the install cost (126 MB) needs a clear gain.

## 08:05 · E1 · current capability and gaps

- `MediaService.sample(path, windows, 8)`: 8 frames at the midpoints of 8 equal slices of the window union
  (played window from `video_segment_metrics`, else the whole video). `inspect_media` modes overview and
  played_window use it; `times`/`crop` give exact frames on request.
- `extract_calls.py`: 409 inspect_media video calls in p4.1 traces (`int-p41-{1,2}-d`, `int-p41-{1,2}-s`,
  `cmp-p41-1..3`): 372 contact-sheet calls (150 with a played window, 222 whole video), 37 times/crop.
- Check: my re-implementation of the sampling rule reproduces the shown frames of 372/372 sheet calls.

## 08:10 · E2 · detectors on the 28 dataset videos

- Command: `python shotlab.py detect $S/detect.json dataset/media/**/*.mp4`.
- Detectors: numpy (mean abs RGB difference of 64x36 frames, threshold 30, local ratio 3, min gap 8 frames);
  PySceneDetect ContentDetector and AdaptiveDetector, defaults, `open_video(..., backend="pyav")`.
- Result: cuts numpy 212, content 213, adaptive 223; 182 candidate groups agree in all three, 73 disputed.

## 08:15 · E3 · hand-verified ground truth

- Method: `filmstrip.py` (1 frame per second plus frame pairs around every candidate, detector votes as
  coloured bars) and `adjudicate.py` (frames i-2..i+1 for each of the 73 disputed candidates, text labels).
  I viewed all 28 strips and 4 adjudication sheets with the Read tool.
- Labels (in `gt.py`): 37 disputed candidates are real cuts, 4 are inside gradual transitions, 32 are false
  (camera motion, colour flash, caption or overlay change, UI animation). 21 gradual transitions
  (fades, slides, motion-graphics card changes) were added by eye; most no detector found.
- GT: 28 videos, 240 boundaries (219 hard, 21 gradual), 268 shots. `gt_shots.json`.
- Bias: hard-cut GT frames are the numpy diff peak, and agreed candidates were spot-checked, not each checked.
  So frame error on real videos favours numpy; use the synthetic fixtures for timing accuracy.

## 08:20 · E4 · detector accuracy on real videos (`gt.py` → `metrics_real.json`)

| Detector | TP | FP | FN | Precision | Recall | Gradual found | Hard-cut error mean / max (ms) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| numpy | 208 | 4 | 32 | 0.981 | 0.867 | 2/21 | 0 / 0 (biased, see E3) |
| ContentDetector | 204 | 9 | 36 | 0.958 | 0.850 | 3/21 | 0.5 / 41.7 |
| AdaptiveDetector | 204 | 19 | 36 | 0.915 | 0.850 | 3/21 | 0.3 / 33.3 |

## 08:25 · E5 · synthetic fixtures (`fixtures.py` → `metrics_fixtures.json`)

- Five PyAV/libx264 clips (320x568; 25, 29.97, 30 fps) with known boundaries: hard cuts, one 3-frame shot,
  15- and 8-frame cross-fades, fade through black, one white flash frame, a cut into fast panning.
- Result: decoded pts equal frame_index*1000/fps (max diff 0 ms). PySceneDetect timecodes equal our pts for
  every reported cut (CFR files). Every found hard cut is on the exact frame (error 0 ms) for all detectors.
  - hard cuts: content and adaptive 6/6 (excluding the 3-frame shot); numpy 5/6 (a cut between two scenes with
    similar mean colour is lost at 64x36).
  - 3-frame shot: missed by all (min scene length 15 frames in PySceneDetect, 8 in numpy).
  - cross-fades: 0/2 for all. Fade through black: content 1/1 (33 ms early), numpy and adaptive 0/1.
  - white flash: false cut for numpy and content; adaptive none. Cut into fast panning: missed by all.
- Decision: no detector is clearly better; all miss gradual transitions, which are the main misses on real videos.

## 08:30 · E6 · shot coverage of the frames the model received (`coverage.py` → `metrics_coverage.json`)

| Call set | Calls | Calls with a missed shot | Shots in scope | Missed by p4.1 frames | Missed, uniform 12 | Missed, shot-aware cap 8 |
| --- | --- | --- | --- | --- | --- | --- |
| played_window with segment rows | 150 | 20 | 377 | 20 (each 67 ms, 2 frames at a window edge) | 20 | 0 |
| whole video (overview or no rows) | 222 | 129 | 1911 | 749 (median 933 ms) | 499 | 652 |
| compliance runs `cmp-*` | 120 | 39 | 535 | 105 (12 in played windows, all 67 ms) | 51 | 80 |

- Played windows: no shot longer than 67 ms is missed in any of 150 calls. The 20 misses are 2-frame
  slivers of a neighbouring shot that overlap the window start or end (case_192, case_71, case_376, case_536).
- Whole video: misses are in long UGC videos with 40–50 shots (soundgear, stack-leatherette); 71 calls have
  more than 8 shots in scope, so one frame per shot cannot fit in 8 cells either.
- First shot of the scope missed: whole video 36/222 (tools-that-fit-15s 16 calls, opening chat card 0–933 ms),
  played window 10/150 (67 ms slivers).

## 08:35 · E7 · would shot-aware selection change a decision, a citation or a media call?

- Regression cases: case_581 (festive-plans, 4 shots, no segment rows) and case_456 (fold8 quick-share,
  windows 0–5200 and 7800–12000): every sheet call in every p4.1 run saw every shot in scope (0 missed).
  The abstentions follow stricter readings of seen frames, not unseen shots.
- case_126 (rule: "group-chat problem visible before any build workflow"): the whole-video overview missed the
  opening chat card, but the played-window call for delivery_2015 (0–5200 ms) showed it at 300 ms in all runs.
  case_71 (soundgear training, "forward-facing outdoor running"): played windows fully covered.
- Follow-up `times`/`crop` calls: 24 case-runs, 184 requested times; 9 fall inside a shot that no sheet showed.
  The other 175 re-inspect shots already seen (text legibility, detail). Shot-aware sheets would save almost no calls.
- Headroom: on the 30-case compliance subset p4.1 equals B0 in 89/90 case-runs; the only miss (case_456) has
  full shot coverage. So shot-aware sampling has no decision it could fix on dev; expected gain 0.
- Decision: do not integrate, do not run live repeats (no measurable gain possible; spend $0 of the $1.50 cap).

## 08:40 · E8 · cost (wall time, 28 videos, 563.9 s of video)

- Wall time, sequential, machine shared with four other agents: numpy (full PyAV decode + diff) 63.6 s;
  ContentDetector 104.5 s; AdaptiveDetector 103.9 s. `import scenedetect, cv2` 0.77 s.
- Licences from package metadata: scenedetect BSD-3-Clause; opencv-python-headless Apache 2.0.
- Decision: REJECT. Equal accuracy class, 126 MB more install, 1.6x wall time, and no measured coverage gain
  where decisions are made (played windows). numpy detector stays an experiment script only.
