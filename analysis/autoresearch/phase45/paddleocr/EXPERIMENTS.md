# Phase 4.5 candidate: PaddleOCR (PP-OCR family) — experiment log

Base `main` @ `2e8384a` (build p4.1). Branch `phase45/paddleocr`. Own venv `code/.venv` (not committed) with `requirements-dev.txt` + `rapidocr==3.10.1`, `onnxruntime==1.32.0`. PaddleOCR itself in a scratch venv outside the repository. No live model run, no API cost. No holdout case was read or run (`extract_obs.py` asserts that the compliance list and every trace case are outside `split.json` `holdout`).

All times IST, 2026-12-13. Host: Windows 11, 12 logical CPUs, 16 GB RAM, shared with four other Phase 4.5 agents (CPU and memory contention during every measurement).

## E1 07:58 — Existing capability and gaps

- Hypothesis: the model misreads or skips required on-screen text, because contact sheets show each video frame as a 256 px cell.
- Setup: `extract_obs.py` collects every successful `inspect_media` call from the p4.1 reference traces on the 30 creative-compliance dev cases (`cmp-p41-1..3`, `int-p41-1-d`, `int-p41-2-d`, `int-rep581-1..5`): 405 observations, 155 case runs, 35 assets. Modes: `played_window` 183, `image` 129, `times` 49, `overview` 35, `crop` 9. So 218 of 276 video observations reach the model as 256 px contact-sheet cells.
- Requirement text (hand-read from `ad_limits.reason`): 12 of the 30 cases have a requirement on visible text: `case_86` (legible Salted Caramel Creme wrapper), `case_126` (group-chat text), `case_192` (training caption), `case_216`/`case_456` (screen labelled Quick Share; "Samsung presents"), `case_241` (no "for Financial Services" label), `case_249` (order-ahead message), `case_268` (Highlights section), `case_376`/`case_536` (readable Payment Links card, payment-method list), `case_612` ("Same phones"; price and four-line qualifier legible), `case_595` (Panchvati, Nashik wording). The Telugu cases (`case_388`, `case_455`) require Telugu *body copy* (`ads.ad_copy`); the reason says the image does not count, so OCR does not apply.
- Result (decisions): on the 11 text cases with 5 p4.1 runs each, 54/55 case runs have the majority (= B0 / oracle) allocation. The only deviation is `case_456` in `cmp-p41-2`.
- Result (the two known p4.1 abstentions):
  - `case_456` (`cmp-p41-2`): the model read "Quick Share" correctly, then judged it a title overlay, not a label on the Fold8 screen. The screen does show a Quick Share share sheet, but its title is about 4 px high at the native 360x450. OCR reads the overlay title (conf 1.00) and not the in-screen label, at native size, at 2x, or on a 4x crop of the dialog. OCR would not have changed this reading.
  - `case_581` (`int-p41-2-d`): the stricter reading is about "featured multipack packaging" (two loose cans on a sleigh). This is a visual judgement, not text. OCR does not apply.
- Decision: the correctness headroom that OCR can address on these dev cases is 0 of 2 known errors.

## E2 08:00 — Install, licence, reproducibility

- RapidOCR 3.10.1 (Apache-2.0) runs the PP-OCR models (Apache-2.0, PaddlePaddle) on ONNX Runtime 1.32.0 (MIT). The wheel bundles PP-OCRv6 small det/rec + PP-OCRv4 cls ONNX weights (31 MB), so the default pipeline runs offline. Other languages and PP-OCRv4/v5 models download from modelscope.cn on first use into `site-packages/rapidocr/models` (network at run time unless pre-fetched).
- Added install size over `requirements-dev.txt`: 224 MB (opencv-python-headless 132 MB, onnxruntime 50.5 MB, rapidocr 32.5 MB, shapely 5.3 MB, rest < 2 MB). `uv pip install` time: seconds (wheels).
- PaddleOCR 3.4.1 + paddlepaddle 3.3.1 (CPU) in a scratch venv: installs cleanly with uv in 2 min, 64 packages, 720 MB (paddlepaddle 377 MB, opencv-contrib 127 MB, pandas 39 MB, modelscope 23 MB) and no bundled weights (downloaded from HuggingFace/BOS/ModelScope on first use). Same model family, about 3x the install, plus a runtime download. Smoke test (09:17, `paddle_smoke.py`, AT&T still 338x600): first use downloads the PP-OCRv5 server det/rec models (92 MB into `~/.paddlex`, init 157 s); `predict` then fails with the default oneDNN path (`NotImplementedError: ConvertPirAttribute2RuntimeAttribute not support`, paddlepaddle 3.3.1 on Windows). With `enable_mkldnn=False`: correct text with correct word spacing, but 131 s, 40 s, 38 s per image. RapidOCR is the runtime that installs and reproduces cleanly; the measurements below use it.
- CPU time: with the default ONNX Runtime settings (`intra_op_num_threads=-1`, no memory arena) one 600x338 still took 37–57 s (thread oversubscription on the shared host). With 4 intra-op threads and the arena on: about 3 s (PP-OCRv6 small) and 2–6 s (PP-OCRv4 mobile, which also merges words: "Learnhowtoget"). Over 174 real frames (E3): p50 2.5 s, p95 4.4 s per frame; an earlier pass under heavier contention had p50 3.95 s, p75 22 s.
- One OCR pass of the synthetic set failed with `numpy ArrayMemoryError` (11 MB) when another agent held 2.8 GB; `ocr_frames.py` and `synth_eval.py` now retry on `MemoryError`.

## E3 08:21–09:08 — OCR on the frames the model inspected (p4.1 compliance traces)

- Command: `ocr_frames.py obs_text.json ocr.json cache` (resumable) on the 12 text cases: 138 observations, 60 case runs, 174 unique displayed frames/images (exact pts; the script asserts the decoded frame start equals the traced `displayed_from_ms`). 141/174 have text.
- `required_text.py`: per case run and requirement phrase, does OCR find it in the frames the model inspected, and does the model's text name it? 61 (found, named), 9 (not found, named), 0 (found, not named). The 9: `case_86` "salted caramel" in 4 runs (the inspected frames do not include the 0.17–0.54 s wrapper frames where OCR reads "Salted Caramel Creme"; all 5 runs still decide as B0); `case_595` "nashik" in 5 runs (the image does not say Nashik; see below).
- `compare_quotes.py`: quoted strings in the model's text after inspection, against OCR of the same case run's frames. 179 quote occurrences: 142 agree with OCR, 32 are ad copy / ad_limits / question text, 5 unverified. The unverified ones by hand: `arm_01`/`arm_02` (ids), "Download the app and join" (OCR merges words: "theapp", "andjoin"), "Salted Caramel or Affogato? Take your pick." (ad copy of `ad_129`/`ad_130`). Misread quotes found: 0 of 65 unique media quotes.
- Text omitted by the model and read by OCR: `case_595`, image of `ad_71`: the footer reads "PLOT NO.-29, GUTTA NO-170, MAHAVEER NAGAR CIDCO / WALUJ MAHANAGAR, SAMBHAJINAGAR, MAHARASHTRA-431136" (another city; OCR reads both lines exactly). None of the 5 p4.1 runs mention it; all fund `ad_71` (B0 / oracle allocation). The B0 audit lists this case as "approved image shows another city's address" with an ambiguous allocation. OCR would add evidence here, but it can also move the model away from the oracle allocation.
- Decision: no reading gain on required text; one evidence-completeness gain on one case with an allocation risk.

## E4 — OCR accuracy on hand-verified real frames (`real_fixtures.json`, `eval_real.py`)

- Setup (09:05): 11 frames/images from the compliance traces (`real_fixtures.json`), labelled by hand after viewing each native frame: 156 "main" tokens (text a viewer can read) and 91 "fine" tokens (legal lines, ingredient text). `eval_real.py` asserts the decoded frame starts at the labelled `displayed_from_ms` (a first pass used 9050.717 instead of 9050.718 for the Samsung frame, decoded the previous frame, and scored 0; fixed and rerun).
- Result: native recall main 0.904, fine 0.538, precision 0.818; 256 px cell recall main 0.705, fine 0.209, precision 0.926. Errors: stylised script ("Affogato" → "yoflie" / "Arog"), word merges ("everyday", "CremeBars", "for4lines"), logo type, fine print garbled ("avolable beween select Gatoy").
- Decision: OCR is reliable for large plain overlay text (AT&T, Postman, Amul: recall 0.83–1.0) and weaker than the model on stylised or small text.

## E5 — Synthetic rendered text with known ground truth (`synth_eval.py`)

- Setup (09:10): `synth_eval.py --script latin --n 8`: 48 images, 16 ad phrases (requirement texts such as "Quick Share", "Same phones", "Payment Links", "for Financial Services", prices, CTAs) rendered on real dataset stills resized to 360x450 / 360x640 / 640x360, plate or shadow, blur 0–3, JPEG q70; font height 8–30 px; seed 4517.
- Result, token recall native / 256 px cell: 8 px 0.74 / 0.13; 10 px 0.94 / 0.19; 12 px 0.88 / 0.50; 16 px 0.95 / 0.78; 22 px 0.96 / 0.78; 30 px 0.90 / 0.87. All heights: 0.885 / 0.492 (366 tokens). Precision (0.23–0.61) is understated, because the background stills carry their own text.
- Reading: at native size OCR reads text of 10 px and more; at the 256 px contact-sheet size text under 16 px is mostly lost. The model sees 256 px cells only in `overview`/`played_window`; it can ask for `times` (768 px) or `crop` (1024 px), and p4.1 does that (58 of 276 video observations).

## E6 — Multilingual

- Dataset: one real creative has Indic script on the image (`case_595`, Amul sign "अमूल"); 4 ads have Indic ad copy (text field, not OCR). The Telugu requirements are about body copy.
- `indic_real.py` (09:13): the default recogniser reads "अमूल" as "3HCS"; the Devanagari PP-OCRv5 mobile recogniser (7.9 MB, downloaded from modelscope.cn on first use) reads "अमूल" but degrades the Latin lines ("Rent Mis. Beal fe Crem"). A second pass per frame is needed for mixed scripts (4.0 s → 7.9 s on this image).
- Synthetic (09:16, `--n 3`, words without conjuncts or reordered vowel signs because Pillow here has no raqm shaping): Devanagari recall native 0.275 / 256 px 0.138 (80 tokens); Telugu 0.688 / 0.297 (64 tokens). Most Devanagari misses are detection misses on clearly legible 30 px text (checked by viewing a render).
- Decision: multilingual OCR adds model downloads, a second pass and low recall, for one real Indic sign that no requirement depends on.

## E7 — Decision

- REJECT (09:25). No integration, no config flag, no dependency change, no live run (spend $0). Reasons: 0/2 p4.1 abstentions are OCR-addressable; 0 model misreads in 65 media quotes; the one omission (`case_595` footer) is an evidence gap where OCR may push the model away from the oracle allocation; OCR is weaker than the model on stylised and small text; about 40 s CPU per compliance case run on this host and +224 MB install (PaddleOCR: 720 MB).
- Rejected alternatives: PaddleOCR runtime (3x install, weights at first use, same models); PP-OCRv4 mobile (word merges, not faster here); OCR on 256 px thumbnails (recall 0.49 synthetic / 0.71 real).
- Kept: the existing media path (contact sheets + `times` / `crop` zoom) and the Phase 3 decision to drop rapidocr.
