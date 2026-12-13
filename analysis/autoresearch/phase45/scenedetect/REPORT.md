# Phase 4.5 · PySceneDetect · report

Decision: **REJECT** (no integration, no dependency change). Shot-aware frame selection is also not integrated:
the measured gain on dev is zero. The numpy frame-difference detector stays an experiment script only.

Base: build p4.1, main `2e8384a`. Evidence: p4.1 reference traces (dev and samples only), the 28 dataset videos,
hand-verified shot ground truth, synthetic fixtures. No live runs (spend $0).

## 1. Shot coverage of current sampling (p4.1 traces)

Ground truth: 268 shots, 240 boundaries (219 hard cuts, 21 gradual) in 28 videos, built by viewing frames
(EXPERIMENTS.md E3, `gt_shots.json`). Check: re-computed 8-frame sampling equals the trace frames in 372/372 calls.

| Call set | Calls | Shots in scope | Shots missed by the frames shown | Missed with shot-aware (cap 8) |
| --- | --- | --- | --- | --- |
| played_window with segment rows | 150 | 377 | 20, each a 67 ms (2-frame) sliver at a window edge | 0 |
| whole video (overview, or no segment rows) | 222 | 1911 | 749 (median 933 ms) | 652 |
| compliance subset runs (`cmp-p41-1..3`) | 120 | 535 | 105 (93 whole video; 12 slivers) | 80 |

- In played windows, the current 8-frame sheets already show every shot longer than 2 frames.
- Whole-video sheets miss shots only in long multi-shot videos (71 calls have more than 8 shots in scope, so one
  frame per shot does not fit in 8 cells either).
- Union of all frames seen per case-run (incl. `times`/`crop`): 289 case-runs, 118 with a missed shot, all outside
  the played window or 2-frame slivers.

## 2. Detector accuracy

Real videos (`metrics_real.json`; hard cut matched within 2 frames; gradual = inside the transition range):

| Detector | Precision | Recall | Gradual found | Hard-cut error mean / max |
| --- | --- | --- | --- | --- |
| numpy diff (64x36 RGB) | 0.981 | 0.867 | 2/21 | 0 / 0 ms (GT frame = numpy peak: biased) |
| PySceneDetect ContentDetector | 0.958 | 0.850 | 3/21 | 0.5 / 41.7 ms |
| PySceneDetect AdaptiveDetector | 0.915 | 0.850 | 3/21 | 0.3 / 33.3 ms |

Synthetic fixtures (`metrics_fixtures.json`; 5 PyAV/libx264 clips; known cut frames):

| Case | numpy | Content | Adaptive |
| --- | --- | --- | --- |
| hard cuts (6) | 5/6, error 0 ms | 6/6, error 0 ms | 6/6, error 0 ms |
| 3-frame shot | missed | missed | missed |
| cross-fades (2) | 0/2 | 0/2 | 0/2 |
| fade through black | missed | found, 33 ms early | missed |
| white flash frame (not a cut) | false cut | false cut | correct |
| cut into fast pan | missed | missed | missed |

Timestamps: with the PyAV backend on CFR files, PySceneDetect timecodes equal our pts (0 ms difference) for every
cut. An integration should still map its frame numbers to `pts[i]` (VFR safety).

## 3. Overhead

| Item | numpy diff | PySceneDetect 0.6.7.1 |
| --- | --- | --- |
| New dependency | none (numpy, av already pinned) | scenedetect 0.9 MB + opencv-python-headless 5.1.0.95 (126 MB) + click, platformdirs, tqdm |
| Import | — | `cv2` is imported even with the PyAV backend (0.77 s) |
| Process CPU, 28 videos (563.9 s of video) | 32.3 s (31.5 s full decode, 0.8 s diff) | Content 54.7 s, Adaptive 55.8 s |
| Wall time, 28 videos, shared machine | 63.6 s | Content 104.5 s, Adaptive 103.9 s |
| Licence | — | PySceneDetect BSD-3-Clause; OpenCV Apache 2.0 (wheel bundles FFmpeg, LGPL). No model weights. |
| Network / cache | none | none at run time |

## 4. Decision impact (dev only)

- case_581 and case_456 (the p4.1 compliance abstentions): 0 missed shots in every sheet call of every run.
  The abstentions come from stricter readings of frames the model did see. Shot-aware sampling cannot change them.
- case_126 ("group-chat problem visible before any build workflow"): one whole-video overview missed the opening
  chat card (0–933 ms), but the played-window call (delivery_2015, 0–5200 ms) showed it at 300 ms in all 5 runs.
- Follow-up `times` calls: 9 of 184 requested times fall in a shot no sheet showed; 175 re-inspect shots already
  seen (text, detail). Expected media-call saving: about 0.
- Headroom: p4.1 equals B0 in 89/90 compliance case-runs, and the one miss has full shot coverage. Expected
  decision or citation change on dev: 0. So no integration and no live repeats (rule: integrate only on measured gain).

## 5. Limitations and open risks

- GT: agreed hard cuts were spot-checked on 1 fps strips, not each viewed at frame level. Gradual boundaries are
  approximate (diff-peak frame inside a hand-set range). UI screen recordings count as one shot.
- Holdout rules and windows were not read. A holdout rule that needs a shot outside the 8 uniform frames of a
  whole-video sheet is possible (36/222 whole-video calls missed the opening shot). Low-cost option for the parent:
  always include the first displayed frame of the window. Not measured, not implemented.
- All detectors miss cross-fades and motion-graphics transitions (19–21 of 240 boundaries here).

## 6. Reproduce

```
cd code && uv venv --python 3.11 .venv && uv pip install --python .venv/Scripts/python.exe -r requirements-dev.txt \
  scenedetect==0.6.7.1 opencv-python-headless==5.1.0.95
E=analysis/autoresearch/phase45/scenedetect; S=<scratch dir>; R=<runs dir with p4.1 reference runs>
code/.venv/Scripts/python.exe $E/shotlab.py detect $S/detect.json dataset/media/*/*.mp4
code/.venv/Scripts/python.exe $E/filmstrip.py $S/detect.json $S/strips      # review sheets (viewed by hand)
code/.venv/Scripts/python.exe $E/adjudicate.py $S/detect.json $S/adj
python $E/gt.py $S/detect.json $S/adj/candidates.json $E/gt_shots.json $E/metrics_real.json
code/.venv/Scripts/python.exe $E/fixtures.py $S/fix $E/metrics_fixtures.json
python $E/extract_calls.py $R $S/calls.json int-p41-1-d int-p41-2-d cmp-p41-1 cmp-p41-2 cmp-p41-3 int-p41-1-s int-p41-2-s
python $E/coverage.py $E/gt_shots.json $S/calls.json $E/metrics_coverage.json
```
