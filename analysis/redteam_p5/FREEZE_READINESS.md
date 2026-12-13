# Phase 5: red-team corrections and freeze readiness

Build `p5.0` on branch `phase5/integration` (base `main` @ `578bc91` = P4.5 + P5-01); freeze candidate = p5.0 + review blocker-2 fix (`c67b934`). Evaluator: frozen `harness-v2` (`code/evaluation/` unchanged since `harness-v2`). Holdout (200 cases): not run, not read, not used.

## 1. Open-source capability investigations (Phase 4.5), final status

| Candidate | Decision | In the build | Evidence |
| --- | --- | --- | --- |
| PaddleOCR | REJECT | nothing | `analysis/autoresearch/phase45/paddleocr/REPORT.md` |
| Faster Whisper | REJECT | nothing | `.../faster-whisper/REPORT.md` |
| PySceneDetect | REJECT | nothing (P5-19 later fixed the opening-frame gap it measured, without the library) | `.../scenedetect/REPORT.md` |
| Statsmodels | REJECT (keep pure-Python stats) | Wilson published-value test | `.../statsmodels/REPORT.md` |
| Z3 | TEST-ONLY | `tests/z3_oracle.py` (dev dependency `z3-solver==5.5.0.0`); cents-mode solver fix | `.../z3/REPORT.md` |

## 2. Red-team findings: resolution, evidence, residual risk

| ID | Sev. | Resolution | Evidence | Residual risk |
| --- | --- | --- | --- | --- |
| P5-01 | high | FIXED (`solver.analyse` reads only `creative_compliance` judgments; merged in PR #21) | regression test fails before / passes after; 6 affected dev cases + case_581 x2: 14/14 equal to B0 | none known |
| P5-02 | high | FIXED (prompt p5.0: one line sorting binding / context / hypothetical statements) | `fixes/p502-prompt/`: old prompt 1/3 case_25, 1/12 opinion fixtures; new 5/5 and 12/12; binding controls still exclude 12/12 + 12/12; what-if 12/12 both | 0/300 dev requests use this language, so the dev run only shows no harm |
| P5-03 | med | RE-MEASURED | over-strict abstention where B0 funds: p4.1 1/600 dev case-runs (case_581), p5.0 1/600 (case_52); case_456 fixed by P5-01 | see section 4 (case_52) |
| P5-04..P5-10 | low | PASS, no change | `FINDINGS.md` | none |
| P5-11 | med | FIXED (judgment evidence ids must exist; compliant placement judgment must cite an M observation of the same ad or same media file, or a copy source id for text-only ads) | `fixes/verify-evidence/`: 9/11 new tests fail before, 11/11 pass after; 883 recorded accepted plans replayed: 0 new rejections | a future copy-only requirement on an ad with media needs one inspect_media call (never seen in 244 recorded cells) |
| P5-12 | low | PASS, no change | `FINDINGS.md` | none |
| P5-13 | med | FIXED (resume reuses an accepted row only when build, config, evidence and media identities all match; identities stored in the case file) | `fixes/media-resume/`: kill/resume, media-byte change reruns only affected cases, build change reruns all; live smoke 5 cases | any code change reruns every case on resume (correct, costs time) |
| P5-14, P5-15 | low | PASS, no change | `FINDINGS.md` | none |
| P5-16 | med | FIXED for new runs (relative paths in `invocation.json`, `run.json`, `evaluation.md`; `code/scripts/stage_submission.py` stages and verifies `code.zip`) | `fixes/archive/`: dry run 284 files, 0 secret/path/email/dataset/nested-archive hits; fresh venv from the extracted ZIP passes the suite; scanner 0 false positives on 637 traces | the final run must be evaluated with this code; old runs keep absolute paths (genuine records, not edited) |
| P5-17 | low | PASS | `FINDINGS.md` | none |
| P5-18 | med | PARTLY (inherits the P5-01 fix). No separate legality reference in the Z3 oracle | legality is checked independently by `verify` and by the harness-v2 oracle (`code/evaluation/oracle_v2`, separate code) | Z3 checks optimisation, not legality |
| P5-19 | med | FIXED (first sheet frame = frame displayed at the window start; same frame count) | 494 recorded calls replayed: opening shot covered 248/285 → 285/285 (overview), 197/209 → 209/209 (played window); total shot coverage up | 12 shot/call pairs lost, 49 gained |
| P5-20 | low | OPEN (accepted) | allocation unchanged 10/10 runs | evidence completeness only |
| P5-21 | med | FIXED (DELIVERY_MISMATCH error; sampling inside the union of segment intervals; whole-file fallback marked outside the played window) | 0/341 recorded calls named another ad's delivery; new tests | none known |
| P5-22 | med | PARTLY: a time past the video end is a hard error; out-of-window and other-ad citations are advisories only | a hard version rejected 9 legitimate recorded plans (proposed edits on the whole video, borrowed elements); final version 0 new rejections; only case_268 is a real defect | a wrong-ad citation like case_268 can still go out (advisory) |
| P5-23, P5-24 | low | PASS | `FINDINGS.md` | provider outage rate unknown |

## 3. Integrated measurement (300 dev + 37 samples, 2 repeats, same pattern as p4.1)

`integration/run_integration.sh`, `integration/compare.py` → `integration/metrics.json`.

| Metric | B0 | p4.1 run 1 / 2 | p5.0 run 1 / 2 |
| --- | --- | --- | --- |
| Dev harness-v2 pass / warn / fail | – | 287/13/0 · 286/13/1 | 287/12/1 · 288/12/0 |
| Dev fails | – | case_581 (ORACLE_REGRET) | case_52 (ORACLE_REGRET) |
| Dev allocation equal to B0 | 300 | 300 · 299 | 299 · 300 |
| Dev repeat agreement | 97.5–98.7% | 99.67% | 99.67% |
| Samples equal to worked plans | 35 · 37 | 37 · 36 | 36 · 37 (case_04 is the known flip) |
| Cost per dev case (placeholder prices) | $0.00454 | $0.00361 · $0.00355 | $0.00360 · $0.00349 |
| Calls per dev case | 10.84 | 7.73 · 7.76 | 7.68 · 7.72 |
| Wall p95 dev (s) | 66.7 | 49.1 · 49.9 | 46.6 · 50.5 |
| Warning codes (dev) | – | METRIC_UNVERIFIED 10, CITATION_SUPERSEDED 3, METRIC_SOURCE_DASHBOARD 1 | same codes (CITATION_SUPERSEDED 1–2); FORECAST_STATUS_CONFIRMED 1 in run 1 |
| Tests | – | 769 passed | 812 passed, 13 skipped, 1 xfailed |

## 4. Regression review: case_52 and the independent review

Independent review (Codex, read-only, holdout excluded): `review_p5/REVIEW.md`. It found two freeze blockers.

**case_52 (blocker 1).** The signed clearances `ad-limit_703/704` clear only the top 76% of the storefront image. The bottom 24% shows another store address. In `p5-int-1-d` the agent registered the crop correctly, but judged the uncropped image `non_compliant` and left $150 unallocated. In `p5-int-2-d`, both p4.1 runs and B0 it judged the cleared render and funded $150. `case_457` has the same wording and funded in both p5.0 runs.

| Evidence | Result |
| --- | --- |
| Miss rate (final row leaves more budget than B0) | p4.1 1/600 (case_581), p5.0 1/600 (case_52); p = 1.0 |
| Cause | sampling variance in one judgment; the P5-02 sorting line has no causal role (signed text classified binding in both runs) |
| Render A/B (`render_ab/`): p5.0 control | case_52 2/2, case_595 2/2 correct |
| Render A/B: p5.0 + one "judge the cleared render" line | case_52 3/3, case_595 2/2, 30 compliance dev cases 30/30 equal to B0 |
| Render line on all 300 dev + 37 samples (`p5-render-full-*`) | case_52 funded; 299/300 equal to B0; samples 37/37; **1 fail: case_451 ORACLE_ILLEGAL** (placement misjudged; no render involved; ad_50 funded in 5/5 other runs) |

Decision: the targeted A/B shows no harm, but no gain beyond noise (base rate 1/600). Under the charter this is not an accepted change. It is an owner trade-off (section 6).

**Timestamp bound (blocker 2): FIXED.** `_beyond_video` used only the duration of the ad that receives the edit. A valid `00:14` citation of an 18 s source video failed against a 10.005 s recipient (hard `CITATION_UNKNOWN`, can force a correction loop). Fix: the bound is the longest video among the recipient ad and every ad the recommendation cites (segment, delivery or ad ids in `source_ids`, ad ids named in the text). An unknown duration of a cited ad disables the hard bound. Times past every candidate video still fail. The review also found that `00:61` and `10:01 AM` satisfied the `timestamp_citation` deliverable. The deliverable now needs a parseable timestamp. Tests: `test_timestamp_bound_uses_the_cited_source_video`, `test_timestamp_deliverable_needs_a_parseable_timestamp`. Replay of recorded accepted plans (`fixes/verify-evidence/replay.py`, now with the four p5.0 runs): 1557/1557 accepted before and after, 0 per-plan differences. Live: the full render run used the fixed verifier; traces with a CITATION_UNKNOWN rejection 2 (p5.0: 2 and 6).

## 5. Consistency (evaluator, implementation, dependencies, configuration, output contract)

From `fixes/archive/EXPERIMENTS.md` (audit) and this integration:
- Requirements match imports; `z3-solver` is dev-only. `config.example.toml` matches `config.py` defaults; `configs/muse-ember.toml` matches the README.
- CSV header and JSON shapes match `problem_statement.md` and `dataset/output_json.md` (harness-v2 contract checks pass on all 674 p5.0 rows).
- `PROMPT_VERSION` p5.0 and the build digest are in `run.json`; harness version 2 in `evaluation.md`.
- Fixed: a missing `--config` file now stops the run (before, it silently used the default model).
- Not fixed: README results table shows old B0 numbers; update it from the final run.

## 6. Freeze recommendation

**Recommendation: freeze p5.0 + the blocker-2 fix (`c67b934`), without the render line, after owner approval of the trade-offs below.**

Acceptance criteria (charter) for the freeze candidate:

| Criterion | Status | Evidence |
| --- | --- | --- |
| Corrections reproduce the defect and add regression tests | met | each `fixes/*/EXPERIMENTS.md`; blocker-2 tests fail on `93e7a54`, pass on `c67b934` |
| Full suite | met | 814 passed, 13 skipped, 1 xfailed |
| Dev agreement with B0 not below the noise floor | met | 299 · 300 of 300; repeat agreement 99.67% (B0 97.5–98.7%) |
| Samples | met | 36 · 37 of 37 (case_04 is the known flip) |
| Zero harness-v2 fails | **not met in every repeat** | p5.0 1/600 case-runs (case_52), the same rate as the accepted p4.1 (1/600, case_581) |
| No new warning code | met with one note | FORECAST_STATUS_CONFIRMED 1 (dev run 1) and INTERNAL_LABEL_IN_TEXT 1 (samples run 2) are single occurrences, also absent in the other repeat |
| Cost and p95 within +15% of B0 | met | $0.00360 · $0.00349 vs $0.00454; p95 46.6 · 50.5 s vs 66.7 s |
| Verifier change does not reject recorded legal plans | met | 1557/1557 replay, 0 differences |
| Holdout preserved | met | not run, not read, not used |

Challenges to the proposed corrections (evidence for a simpler fix):
- P5-02: a deterministic CellExclusion guard was rejected; it would block 24/24 correct exclusions. One prompt line fixes the class (5/5, 12/12).
- P5-22: the proposed hard checks on out-of-window and other-ad citations rejected 9 legitimate recorded plans. Only the "past the end of every cited video" check stays hard; the rest are advisories.
- Review blocker 1 (render line): rejected; see section 4.

Owner decisions (trade-offs):
1. **Placement-judgment variance.** case_581, case_52 and case_451 are one failure class: the model misjudges a placement condition in about 1 of 300–600 case-runs (abstention or, once, funding a non-compliant cell). No build tested meets "zero fails" over two repeats. Expected effect on the 200 holdout cases: about 0–1 such fail. A prompt fix for this class shows no gain beyond noise (render line). Accept this residual risk, or extend the timeline for more work on it.
2. **Render line** (`render_ab/`): funds case_52 in 4/4 runs with the line (p5.0 without it: 3/4) but adds no measured gain and its one full run had a fail. Recommendation: leave it out.
3. **ScaleDown advisor** (Phase 4, `analysis/autoresearch/integration/REPORT.md` section 5): no effect above noise; recommendation to disable is still pending. The config still enables it.
4. **harness-v2.1** (Phase 4): the dashboard-export conflict (2 of 500 cases) is still in the frozen harness-v2. Fix and validate separately from agent changes, or keep v2 and accept the known warnings.
5. **Prices**: cost numbers use the placeholder price table; Muse Ember prices are not verified.

Conditions for the final run (G5):
- Start before about 14:25 IST (implementation DAG section 7). Use a fresh run id; the resume identity reruns every case after any code change.
- Evaluate with this code (relative paths, P5-16), then update the README results table from that run.
- Stage `code.zip` with `code/scripts/stage_submission.py` and its checks.
- Final ablations, the protected holdout evaluation and submission verification start only after the owner approves the freeze.
