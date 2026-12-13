# Phase 4.5: targeted open-source capability enhancement

Branch `phase45/integration` (from `main` @ `2e8384a`, build p4.1). Five candidates were investigated in parallel, each in its own git worktree with its own virtual environment, by one agent per candidate. Every candidate folder has `REPORT.md` (measured results, decision) and `EXPERIMENTS.md` (dated experiment log).

Rules applied to all five: holdout cases (`analysis/audit_b0/split.json`, 200 cases) not run, not read, not used for tuning; frozen evaluator `harness-v2` unchanged (`code/evaluation/` untouched); dev cases, the 37 samples and independent fixtures only. p4.1 reference runs: `int-p41-{1,2}-{d,s}`, `cmp-p41-1..3`, `int-rep581-1..5` (same config `configs/muse-ember.toml`).

## 1. Decisions

| Candidate | Gap tested | Decision | Main evidence | PR |
| --- | --- | --- | --- | --- |
| PaddleOCR (RapidOCR runtime of the same PP-OCR models) | On-screen text for placement rules (labels, offers, CTAs, scripts) | REJECT | 0 model misreads in 65 on-screen quotes (174 frames from p4.1 traces); 0/70 required texts found by OCR but missed by the model; 0/2 p4.1 abstentions changed (`case_456` label is about 4 px high, unreadable by OCR too; `case_581` is about pack shape). OCR recall 0.71 main text, 0.21 fine print at contact-sheet size; 2.5 s p50 per frame (about 40 s per compliance case, p4.1 median case is 25.5 s); +224 MB (RapidOCR) or +812 MB (PaddleOCR, default CPU path crashes on Windows) | #19 |
| Faster Whisper | Timestamped speech and audio evidence (all 28 videos have audio) | REJECT | One dev rule reads as an audio rule (`case_237`, "silent graphic cut"); p4.1 is correct on it 2/2 from frames. p4.1 is correct on 142/142 and 141/142 video cases (miss: `case_581`, visual rule). Small and turbo models invent speech on the silent ad_23 cut, which contradicts the correct reading; VAD marks music as speech in 19/28 files. 12–169 CPU s per video; weights download on first use | #20 |
| PySceneDetect | Shot coverage of frame sampling | REJECT | Played-window sheets miss 20 of 377 shots, all 67 ms edge slivers. `case_581` and `case_456`: every shot shown in every run, so the abstentions are readings of seen frames, not missed shots. Only 9/184 follow-up `times` requests fall in an unseen shot. Needs OpenCV (+126 MB); no accuracy gain over a numpy frame-difference baseline | #18 |
| Statsmodels | Statistical comparisons, uncertainty, experiment design | REJECT (keep existing code) | 0 requests ask for significance, intervals, power or multiple-comparison correction; p4.1 correct on all 58 dev cases with completed comparisons (both runs). Existing `wilson_interval` equals statsmodels to 3.3e-16 and the Newcombe 1998 table. Added: one library-free regression test with published Wilson values; corrected `DEPENDENCIES.md` (`calc/stats.py` does not use SciPy) | #16 |
| Z3 Solver | Independent constraint verification, contradiction detection | TEST-ONLY (accepted) | Agreement with CP-SAT on feasibility and optimum in 784/784 real solve calls replayed from p4.1 traces. 2000 random/adversarial fixtures found one real CP-SAT bug: in cents mode a fixed-price block got 1/100 of its weight but was still reported optimal. Fixed in `solver._cp_sat` (one line) with a regression test; fixture agreement 1976 → 1992/2000. Unsat cores name the minimal conflict 7/7 on fixtures, but no dev call is infeasible, so no runtime use. `z3-solver` 5.5.0.0 (MIT) is a dev dependency only | #17 |

## 2. What changed in the build

- `code/orchestrate/solver/__init__.py`: block objective weight scaled by the unit (cents fix). No dev or sample result changes: all whole-dollar replays are identical (784/784).
- `code/tests/z3_oracle.py`, `code/tests/test_z3_oracle.py`: independent Z3 oracle and cross-check tests; `code/tests/test_a_solver.py`: cents-block regression test and a strict xfail for the `priority_fill` limitation below.
- `code/tests/test_a_recipes.py`: Wilson published-value test.
- `code/requirements-dev.in/.txt`, `code/DEPENDENCIES.md`: z3-solver dev pin; scipy row corrected.
- Prompt, tool schemas, runtime dependencies and config: unchanged. `PROMPT_VERSION` stays `p4.1`. Primary-LLM autonomy and the deterministic legality boundary are unchanged.

## 2a. Integrated regression (frozen harness-v2, independent fixtures)

- Tests: 780 passed, 13 skipped, 1 xfailed (the recorded `priority_fill` limitation); includes the Z3 oracle and the 2000-fixture cross-check.
- Live runs: `integration/run_regression.sh` (one repeat, same config and concurrency as p4.1), compared by `integration/compare.py` → `integration/metrics.json`. No holdout case.

| Set | Build | harness-v2 | Allocation equal to p4.1 runs | Unallocated (abstention) | Cost / case | Calls / case | Wall p50 / p95 (s) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 30 compliance dev cases | p4.1 (`cmp-p41-1..3`) | 30 / 28+2w / 30 pass | – | `case_456` once | $0.0053–0.0058 | 8.7–9.7 | 58–61 / 91–103 |
| 30 compliance dev cases | P4.5 (`p45-int-cmp`) | 30 pass | 30 / 29 / 30 | none | $0.0057 | 9.07 | 40.6 / 57.4 |
| 37 samples | p4.1 (`int-p41-{1,2}-s`) | 36+1w / 35+2w | – | – | $0.0043 / $0.0037 | 7.9 | 28–30 / 50–52 |
| 37 samples | P4.5 (`p45-int-s`) | 36 pass + 1 pass_with_warnings | 36 / 35 | `case_25` (new) | $0.0043 | 8.03 | 25.4 / 44.3 |

Differences: `case_04` is the known sample flip (p4.1 runs disagree with each other on it). `case_25` (P4.5 run) funds nothing ($171 unallocated) where p4.1 (2/2) and the reference fund `ad_113` / `scope_94` with $65; harness-v2 marks it `pass_with_warnings` (`ORACLE_UNVERIFIED`). Cause: model variance, not the solver fix. The solve used `greedy_exact` (the fix touches only `_cp_sat`); the model ran a "one verified project fails" stress test (46/50 = 92% < 94%) and excluded the only cell. This is the same over-strict-reading pattern as `case_456` / `case_581`, now on a secondary-limit judgment. Wall times are lower than p4.1 because p4.1 ran these sets beside other runs; do not read them as a speed gain.

Verdict: integration verified; no regression attributable to Phase 4.5 changes.

## 3. Rejected alternatives (summary)

- Runtime OCR field on `inspect_media`: no measured error to fix; adds wrong text on stylised fonts ("Affogato" → "yoflie") and about 40 s per compliance case.
- Transcript field on `inspect_media`: no audio-dependent dev decision; hallucinated speech on silent cuts would add false evidence.
- Shot-aware sampling and a `shots` list: no decision or call-count gain; new OpenCV dependency.
- statsmodels at runtime or as a test oracle: no case needs the operations; existing code is exact.
- Z3 at runtime (unsat-core explanations): no real infeasible call in 784.

## 4. Remaining limitations and red-team inputs

1. `case_456` / `case_581` creative-compliance abstentions (p4.1 regression) are reasoning issues on frames the model did see; no tool candidate addresses them. Ablate Track C's clearance prompt line in red teaming.
1a. `case_25` (sample): a self-imposed stress test on the secondary limit led to a full abstention in 1 of 3 runs (section 2a).
2. `case_595`: an approved image's footer shows a different city address than the request wording; p4.1 never mentions it (it still funds the oracle ad 5/5). Evidence gap, not a tool gap.
3. Whole-video overviews omit the opening shot in 36/222 calls. A holdout rule about an opening shot could be affected; a cheap option (always include the window's first frame) is not measured.
4. `priority_fill` can report infeasible with a `>=` or `=` clause (8/2000 fixtures, 0 in dev); recorded as a strict xfail.
5. Whole-dollar rounding can lose value against cents with fractional coefficients (15/2000 fixtures, 0 in dev); documented rule, unchanged.
6. Statistical needs were found by keyword search; a holdout request that asks for an interval or power has checked formulas ready (statsmodels as test reference only).
7. Timings were measured on a machine shared by five agents; CPU-time ratios are reliable, absolute wall times are not.

## 5. Resources

Candidate investigations: no live LLM runs (all five decisions came from p4.1 traces, offline replays and fixtures); agent wall time 71–99 min each, in parallel. Integrated regression: 67 case runs, about $0.33 at the placeholder price table.

Process note: T3 `delegate_task` worktree provisioning failed in this project layout (it symlinks the plain folders beside the repository, and Windows denied the symlinks), so the five agents used Claude Code worktrees under `.claude/worktrees/` (excluded locally from git).
