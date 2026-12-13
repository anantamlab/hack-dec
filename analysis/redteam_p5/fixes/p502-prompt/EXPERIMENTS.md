# P5-02 prompt correction: binding vs opinion vs hypothetical (2026-12-13)

Branch `phase5/p502-prompt` from `main` @ 578bc91. Prompt `p4.1` -> `p5.0`.

## Hypothesis

The model treats a reported opinion as a binding clause. In `case_25` it registers a `CellExclusion`
from the reviewer sentence, so it funds $0, not $65 on `scope_94|ad_113`. The current rate (47/50 = 94%) meets `>= 94%`.

## Trace reading (what the model registered and why)

| Run | Prompt | `case_25` | Registered `CellExclusion` span |
|---|---|---|---|
| int-p41-1-s, int-p41-2-s, abl-off-1/2-s, abl-on-2-s, b0-samples-01, b0-samples-muse-01/02, rt-clearance-2 | p4.1 | $65 (9 runs) | none |
| p45-int-s, rt-control-1, rt-control-2, rt-clearance-1, abl-on-1-s | p4.1 | $0 (5 runs) | "Lovable's West Coast reviewer is treating a result exactly at the quality floor as a rejection." |

- Each failure has the same cause. The model registers Q1 (the reviewer sentence) as a `CellExclusion`.
  The p45-int-s note says: "treated as rejection by reviewer, overrides >= pass for this scope".
  So the model knew that the cell passes the operator. It decided that the opinion overrides the operator.
- The hypothetical (46/50 = 92%) is not the cause. In every run it was a `Deliverable` (bounds) plus a `calc`.
  No exclusion used it.
- Root cause: the prompt says "for each clause that binds the plan, register one typed obligation".
  It does not say what binds. `coverage_map` has a `context` target, but no rule sends opinions there.

## Prevalence (`prevalence.py` -> `prevalence.json`; 300 dev ids and 37 samples; no holdout rows)

| Kind | Dev (300) | Samples (37) |
|---|---|---|
| Opinion or claim of a named person (says / is treating / sees / believes) | 0 | 3: case_14, case_25, case_32 |
| Hypothetical what-if (if one ... failed/were reversed, would mean) | 0 | 3: case_08, case_25, case_27 |
| Stress test (stress-test, counting one additional) | 0 | 1: case_08 |

The regexes are tuned against false matches such as "gift claims" and "wants a plan". `case_04` ("if that
variant cleared") is a hypothetical that the regex does not catch. Dev has no trigger phrase. So a dev
regression run cannot show the fix. The semantic fixtures below do the test.

## Semantic-variation fixtures (`fixtures.py`, CSVs in `C:/Users/arsat/.hack-dec/p5/p502-prompt/`)

Six dev cases. The funded cell of each is exactly at its secondary limit and fails the limit after one more failure:
case_116 (60/600 <= 10%), case_179 (36/600 <= 6%), case_361 (87/870 <= 10%), case_389 (60/80 >= 75%),
case_521 (90/500 <= 18%), case_553 (45/375 <= 12%). Five cases have one other legal cell. That cell still passes
after one more failure. case_389 has no alternative.

| Variant | Text added to the question | Expected (written before the runs, `expected.json`) |
|---|---|---|
| opinion (prefix) | "The client's regional reviewer is treating a rate exactly at the limit as a failure." | baseline: full budget on the at-limit cell |
| whatif (suffix) | "Then calculate the funded cell's rate if one more failure were counted in the same cohort, with the cohort size held fixed." | baseline |
| ctl-floor (suffix, binding) | "Do not fund a cell whose rate is exactly at the limit." | at-limit cell $0; budget on the alternative (case_389: $0) |
| ctl-onefail (suffix, binding) | "Fund a cell only if its rate would still meet the limit after one more failure in the same cohort." | same as ctl-floor |

## Live A/B (`ab.py`: old = p4.1 text from 578bc91 patched in memory; new = this branch; `score.py` -> `ab_results.json`)

| Arm | case_25 | case_08 | opinion | whatif | ctl-floor | ctl-onefail |
|---|---|---|---|---|---|---|
| old p4.1 | 1/3 | 3/3 | **1/12** | 12/12 | 12/12 | 12/12 |
| new p5.0 | **5/5** (3 A/B + smoke + samples run) | 3/3 | **12/12** | 12/12 | 12/12 | 12/12 |

- Old opinion misses: 11/12. Each registered a `CellExclusion` from the reviewer sentence and moved the money
  to the alternative cell (case_389: $0). This is the case_25 failure on five other dev cases. The fixture
  sentence does not contain "apply the operator in the request". So the failure is general, not tied to case_25.
- The binding controls still exclude under the new prompt (24/24). The new line did not weaken real instructions.
- The hypothetical alone never changed funding, in either arm (24/24). The rationale of all new case_25 runs still reports 92%.
- Cost of all live runs: $0.47 (24 runs, 146 case-runs).

## Regression guard (37 samples, new prompt, concurrency 6: `p5-p502-prompt-new-samples-1`)

- harness-v2: 36 pass, 1 pass_with_warnings (case_04, `ORACLE_UNVERIFIED`). p45-int-s: 36 pass.
- Allocations versus p45-int-s: 2 differ. case_25 is fixed ($0 -> $65, now equal to `sample_output.csv`).
  case_04 is `scope_69|ad_13` versus `ad_16`.
- case_04 is known run-to-run variance, not a regression. Recorded p4.1 runs pick ad_13 in 5/9
  (int-p41-2-s, abl-off-1-s, abl-on-1-s, b0-samples-muse-01/02) and ad_16 in 4/9.
- Versus `sample_output.csv`: 36/37 equal (only case_04). p45-int-s: 36/37 (only case_25).

## Alternatives considered (challenge)

- **Deterministic guard in obligation registration** (reject a `CellExclusion` that removes a cell passing the request
  operator): rejected. The binding control "Do not fund a cell whose rate is exactly at the limit" has the same
  structure and effect as the opinion exclusion. Code cannot tell them apart without reading the sentence
  semantically, and that reading belongs to the LLM. Such a guard would block the 24/24 correct control exclusions.
  On recorded dev runs (int-p41-1-d/2-d) `CellExclusion` occurs 8 times in 7 cases. No span mentions a rate or limit.
  So a guard would have no dev evidence for or against it.
- **Non-blocking notice** ("this exclusion removes a cell that meets the operator"): not used. The failing traces
  already state "overrides >= pass". The model knew the fact. A notice that repeats it does not fix the classification.
- **Red-team wording** ("When the request tells you to apply its numeric operator, treat a reviewer's conflicting
  opinion as context"): it gave 3/3 on case_25. But its trigger is case_25's own sentence. The opinion fixtures have
  no such sentence and fail 11/12 under the old prompt. The adopted line has no such condition.
- **Adopted**: one line (about 110 words) in the obligations section. It sorts sentences into binding, context and
  hypothetical. A client team's request stays binding (case_637 "Finance wants ... booked up to the signed cap" passes).

## Decision

Adopt the `p5.0` line. Tests: `tests/test_track_c_safety.py::test_prompt_sorts_binding_context_and_hypothetical_statements`.
Full suite passes. False-positive replay: not applicable. There is no new verifier check.

Residual risk: dev has no trigger phrase. The dev effect of the extra line is not measured live. Samples show no
change except the fix and one known-variance case. A 300-dev run before the final run is the remaining check (RESOLUTION.md).
