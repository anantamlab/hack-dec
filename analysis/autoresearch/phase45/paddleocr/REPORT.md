# Phase 4.5: PaddleOCR / RapidOCR (PP-OCR) for creative-compliance text — report

Decision: **REJECT** (no integration, no dependency change). The scripts stay in this folder as an offline audit aid.

Base `main` @ `2e8384a` (p4.1). Evidence: p4.1 reference traces on the 30 creative-compliance dev cases (no new live run, $0 API cost), hand-verified real frames, synthetic fixtures. No holdout case was read or run. Details and commands: `EXPERIMENTS.md`. Metrics: `metrics.json`, `real_eval.json`, `synth_*.json`, `required_text.json`.

## Measured results

| Question | Result |
| --- | --- |
| Compliance cases whose requirement depends on on-screen text | 12 / 30 (the Telugu cases need body copy, not image text: OCR does not apply) |
| p4.1 decisions on 11 text cases x 5 runs | 54 / 55 equal to B0 / oracle; the miss is `case_456` (`cmp-p41-2`) |
| Known p4.1 abstentions that OCR would change | 0 / 2. `case_456`: the model read "Quick Share" correctly and judged it an overlay; the in-screen label is about 4 px high and OCR cannot read it (native, 2x, 4x crop). `case_581`: multipack packaging, a visual judgement |
| Model quotes of on-screen text vs OCR (60 case runs, 174 displayed frames) | 0 misreads in 65 unique media quotes; 63 agree with OCR; the 2 others are OCR word merges ("andjoin") and ad copy |
| Requirement phrases found by OCR but not named by the model | 0 / 70 phrase x case-run checks |
| Text that OCR reads and the model never reports | 1 case: `case_595`, footer of `ad_71` gives a Sambhajinagar address (the request wants Panchvati, Nashik wording). 0 / 5 p4.1 runs mention it; all 5 fund `ad_71` (= oracle). Evidence gain with allocation risk |
| OCR accuracy, 11 hand-verified real frames, main text (156 tokens) | native: recall 0.904, precision 0.818; 256 px cell: recall 0.705, precision 0.926 |
| Same, fine print (91 tokens) | native recall 0.538; 256 px cell 0.209 |
| Synthetic Latin text on dataset frames (48 images; 360x450 / 360x640 / 640x360; JPEG q70) | native recall 0.74 (8 px font), 0.88–0.96 (10–30 px); 256 px cell 0.13 (8 px) to 0.87 (30 px). Precision is understated: the backgrounds carry their own text |
| Multilingual | One real Indic sign (`case_595` "अमूल"): default model misreads it, the Devanagari model (download) reads it but degrades Latin lines. Synthetic recall native / 256 px: Devanagari 0.28 / 0.14, Telugu 0.69 / 0.30. No requirement depends on Indic image text |
| CPU time per frame (4 ORT threads, shared 12-CPU host) | p50 2.5 s, p95 4.4 s, mean 3.2 s (174 frames); 37–57 s with default ORT threads; p75 22 s under heavy contention |
| Latency per compliance case run if OCR ran on every inspected frame | 12.7 unique frames x 3.2 s ≈ 40 s of CPU, against a p4.1 case wall p50 of 25.5 s |
| Install size added (RapidOCR) | 224 MB (opencv-python-headless 132, onnxruntime 50.5, rapidocr 32.5 incl. 31 MB weights) |
| Install size (PaddleOCR 3.4.1 + paddlepaddle 3.3.1 CPU) | 720 MB, 64 packages, + 92 MB PP-OCRv5 server weights downloaded at first use |
| PaddleOCR run on Windows CPU | default oneDNN path fails (`NotImplementedError ConvertPirAttribute2RuntimeAttribute`); with `enable_mkldnn=False` correct text, 38–131 s per image |

## Why reject

1. No correctness headroom that OCR reaches: the model already reads required text correctly in every checked quote, and the two p4.1 abstentions are an interpretation error (`case_456`) and a visual error (`case_581`) that OCR does not fix.
2. The only new evidence (`case_595` address footer) is one dev case. Surfacing it can move the model away from the oracle allocation that p4.1 already gets 5/5, so it is a risk to the scored metric, not a measured gain.
3. OCR is weaker than the model on stylised and small text (wrapper script "Affogato" → "yoflie"; word merges; fine-print recall 0.54), so an `ocr` field can add wrong text that the model must then overrule.
4. Cost: about 40 s of CPU per compliance case run on this host (more than the whole p50 case wall time) and +224 MB install; non-Latin scripts need one more model download and a second pass.

Under the Phase 4.5 rule (integrate only on measured gain on compliance dev cases vs p4.1), the integration and the >= 2-repeat live comparison were not started.

## Licence, pins, reproducibility

| Item | Licence | Pin / note |
| --- | --- | --- |
| rapidocr | Apache-2.0 | 3.10.1; bundles PP-OCRv6 small det/rec + PP-OCRv4 cls ONNX (offline) |
| PP-OCR model weights (PaddlePaddle) | Apache-2.0 | other languages / versions download from modelscope.cn into `site-packages/rapidocr/models` on first use |
| onnxruntime | MIT | 1.32.0; set `intra_op_num_threads` (the default -1 oversubscribes the CPU here) |
| opencv-python-headless | Apache-2.0 | 5.1.0.95 (rapidocr dependency) |
| paddleocr / paddlepaddle | Apache-2.0 | 3.4.1 / 3.3.1, scratch venv only |

`code/requirements*.txt` and `code/DEPENDENCIES.md` are unchanged (the Phase 3 removal of rapidocr stays correct).

To reproduce (own venv): `uv pip install rapidocr==3.10.1 onnxruntime==1.32.0`, then from this folder `extract_obs.py obs.json` → `ocr_frames.py obs.json ocr.json CACHE` → `required_text.py` / `compare_quotes.py`; `eval_real.py`, `synth_eval.py --script latin|devanagari|telugu`, `indic_real.py`. The traces are read from the p4.1 reference run folder named in `extract_obs.py`.

## Limitations

- Accuracy was measured on 11 hand-labelled frames and 48 synthetic Latin images (+ small Indic sets): small samples.
- The model readings come from traces: "the model reads correctly" means that the quoted text matches OCR or my labels, not that the model looked at every text element.
- Timing is from a host shared with four other agents. A quiet host is faster, but the cost per frame stays in seconds with these models on CPU.
- I did not test an OCR-on-crop tool or a pre-computed OCR cache. A pre-computed cache removes the latency, but not reasons 1–3.

## Open risk carried forward

`case_595` (dev): the approved `ad_71` image shows a Sambhajinagar address, while the request wants Panchvati, Nashik wording. p4.1 never reports it. This is an evidence gap in the creative recommendation, independent of OCR. The owner can decide if a separate prompt-level test is worth it.
