# Track B: output correctness (Phase 4 AutoResearch)

Branch `phase4/track-b-output`, base `cbe514c`. Model `muse-ember-1.1`. Cases: 37 samples, dev cases and own fixtures only. No holdout row was run, read or evaluated (`ev.py`, `agree.py` and `trace_submits.py` drop holdout ids before they read a row).

## 1. Starting metrics (B0, harness-v2)

| Set | Runs | `INTERNAL_LABEL_IN_TEXT` | `FORECAST_STATUS_CONFIRMED` | Cases with a `PROSE_NUMBER_UNBOUND` rejection | Allocation agreement | Cost/case (USD) | Case wall p95 (s) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| dev 300 | `b0-full-muse-01` | 237 | 10 | 75 | (reference) | 0.00465 | - |
| samples 37 | `abl-on-1-s`, `abl-on-2-s` | 26, 26 | 0, 1 | 17, 16 | 35/37, 37/37 (worked plans) | 0.00465, 0.00451 | 60.3, 47.8 |
| dev-regress 42 | `abl-on-1-d`, `abl-on-2-d` | 28, 31 | 4, 2 | 12, 17 | 42/42, 42/42 (B0) | 0.00450, 0.00477 | 66.8, 58.2 |
| targeted 37 | `b0-full-muse-01` (one run, concurrency 12) | 33 | 7 | 12 | (reference) | 0.00465 | 52.2 |

Fails: 0 in every set. Allocation regret: 0 (300/300).

Targeted set (`sets/targeted.txt`): 30 dev cases drawn at random (seed 20261213) from the 237 B0 label cases outside dev-regress, plus the 7 B0 `FORECAST_STATUS_CONFIRMED` dev cases outside dev-regress (the other 3, `case_36`, `case_245`, `case_470`, are in dev-regress).

## 2. Demonstrated opportunities (verified)

### O1. Internal ids in client text: the real root cause is a verifier bug

- Label tokens in B0 dev rows: D 1,243, M 127, Q 58, O 27, J 23. 78% are parenthetical citations after a number ("$4.14 per cross-post (D6)"); 117 cases have bare ids that replace a number ("net value D13", "at D3 per confirmed cross-post").
- Labels are already in the first submission in 240/300 cases. So the main cause is not only the rejection loop.
- Mechanism 1 (prompt and tool text): the prompt says "Code-computed values have ids D1, D2, ... Use them"; the `calc` tool text says "returns a D id you can cite in prose".
- Mechanism 2 (bug): `verify._ledger_values` accepts only a dict, but the real `Ledger.values()` returns a list. So in every run the prose bound set never held a `calc` result. Tests used a `StubLedger` whose `values()` returns a dict, so they did not see the bug.
  - Evidence: 146 of the 187 B0 dev `PROSE_NUMBER_UNBOUND` violations (61 of 75 cases) are numbers equal to a ledger value at the written precision. Example `case_36`: `calc` gave D17 = 447 (projected net value); "$447.00" was rejected; the accepted text says "historical net value D13".
- Nothing rejected an id in client text.

### O2. Forecast status

- `calc` sets status `confirmed` for `rate`, `ratio`, `per_100`, `net_value`, `difference`, `sum` whatever the operands are. It does not read the status of the operands.
- In all 10 B0 cases the model passed the projected count as a literal (`net_value` with `outcomes: 26` in the same turn as `projection_floor`), with a label such as "projected net value $125 block". So status propagation from D-id operands alone does not fix them.

### O3. Quoted test totals

- `TestTerms` has only `media_per_arm_usd`. Grounding requires the value to appear in a span. For "costs $N total" the only groundable value is N, so the cost becomes `2 x N` and `fits_budget` can flip.
- Dev data has no quoted total (3 dev cases use per-arm wording), so fixtures were built (section 4, H3).

### O4. Cross-field consistency (checked, not changed)

| Case | Finding | Decision |
| --- | --- | --- |
| `case_392` | `held_fixed` says "audience, offer" while the two existing ads differ in market and caption | Semantic. A deterministic check needs a mapping from free-text arm names and element words to ad fields. 1 dev case. Not done. |
| `case_268` | "8.Phase2%" in a finding. The model left `finding` out 5 times (`COMPARISON_STATUS_KEYS`), then wrote a damaged token | Model degeneration under repeated rejection. A garble pattern (`\d\.[A-Za-z]{2,}`) hits only this case in 300 dev rows (other hits are `.jpg` names). Not done. |
| `case_210`, `case_213` | A recorded judgment does not reach the output | Semantic (creative advice vs gating judgment; breakdown answer). Overlaps `BREAKDOWN_NO_DIMENSION` (evidence track). Not done. |

### O5. Found during the work: `calc` operation `sum` always failed

`MISSING_OPERAND`: the operand check looked for `values` in the parsed numeric operands, from which `values` is removed for `sum`. 5 B0 dev traces call `sum`. Fixed (one line).

## 3. Changes (branch commits)

| Id | Change | Files |
| --- | --- | --- |
| C1 | `_ledger_values` also reads a list of `DerivedValue`: `calc` results bind prose numbers. Operands of `calc` operations are supplied by the model, so they do not bind (stricter than the dict path the tests used). Metric values keep their operands | `verify/__init__.py`, `verify/prose.py` |
| C2 | New hard code `PROSE_INTERNAL_LABEL`: D/M/J/O/Q ids (and `M?`) in rationale, comparison fields and creative fields. Tokens that the request, the brief or the ad copy use, and "Q3 2026", are words. The message gives the value of each D id ("D17 = $447 (net value, projected)"). After 2 rejected submissions with this code, the check is only advisory, so it can never fail a case. Switch `agent.internal_labels` = `reject` (default) / `advisory` / `off` (B0) | `verify/*`, `contracts/verdict.py`, `tools/__init__.py`, `config.py` |
| C3 | `PROSE_NUMBER_UNBOUND` message adds "Write the number itself, never an internal id (D3) in its place." | `verify/__init__.py` |
| C4 | `calc`: argument `projected` (bool); a D-id operand with status `projected` also gives `projected`. `sum` operand check fixed | `contracts/tools.py`, `tools/__init__.py` |
| C5 | `TestTerms.total_media_usd`: one quoted price for the whole test; exactly one of `media_per_arm_usd` / `total_media_usd`; cost = total + setup | `contracts/obligations.py`, `obligations/__init__.py`, `calc/testplan.py`, `verify/__init__.py` |
| C6 | Prompt: two new separate lines in "Evidence rules" (internal ids; projections). `calc` tool text: "in client text write its value, not the id" | `agent/prompts.py`, `tools/__init__.py` |

Code never edits a plan row. No deterministic rendering of labels was built: it is not needed (section 4).
`PROMPT_VERSION` is unchanged (`b0.3`) to avoid a merge conflict with the other tracks; the integrator should bump it.

Tests: `code/tests/test_track_b_output.py` (10 tests: id scanner, rejection with value hint, creative field path, severity switch, strike rule, calc value binding with a real `Ledger`, operand not bound, projected flag and propagation, `sum`, quoted total cost and fit, exactly-one price, total grounding). Full offline suite: 756 passed, 11 skipped.

## 4. Hypotheses and results

Arm B1 = all of C1-C6 (`configs/b1.toml`), 2 repeats (`tb-b1-{1,2}-{s,d,t}`), concurrency 4.

### H1. Internal ids

- Hypothesis: with C1 + C2 + C3 + C6, `INTERNAL_LABEL_IN_TEXT` falls from 26-33 cases per set to <= 3 per set in both repeats, with no new fail and no more submissions per case.
- Acceptance: as above, plus the charter gates.

| Set | B0 | B1 rep 1 | B1 rep 2 |
| --- | ---: | ---: | ---: |
| samples 37 | 26, 26 | **0** | **0** |
| dev-regress 42 | 28, 31 | **0** | **0** |
| targeted 37 | 33 | **0** | **0** |
| cases with a `PROSE_NUMBER_UNBOUND` rejection (s / d / t) | 17,16 / 12,17 / 12 | 3 / 3 / 1 | 2 / 4 / 2 |
| cases with one submission only (s / d / t) | 18,17 / 26,21 / 19 | 26 / 29 / 30 | 30 / 30 / 28 |
| cases rejected for `PROSE_INTERNAL_LABEL` (s / d / t) | - | 1 / 2 / 2 | 0 / 2 / 1 |
| label check turned advisory (strike rule) | - | 0 | 0 |

- Every `PROSE_INTERNAL_LABEL` rejection was fixed in the next submission. The remaining ids were `M1`, `Q2`, `Q4`, `Q6`.
- Decision: **kept**.

### H2. Forecast status

- Hypothesis: with C4 + the prompt line, `FORECAST_STATUS_CONFIRMED` falls from 7 (targeted) and 2-4 (dev-regress) to <= 1 in both repeats, and no historical value is labelled `projected`.

| Set | B0 | B1 rep 1 | B1 rep 2 |
| --- | ---: | ---: | ---: |
| targeted 37 | 7 | **0** | **0** |
| dev-regress 42 | 4, 2 | **0** | **0** |
| samples 37 | 0, 1 | 1 | 0 |

- Over-correction check (all B1 rows): 0 historical values labelled `projected`. The 6 rows with "historical" in a projected name are "projected outcomes at historical cost per outcome" (correct). `case_36`: historical net values `confirmed`, the $125-block net values `projected`.
- The one sample hit (`case_25`, rep 1): "46 of 50 pass if one verified project fails" is a what-if `rate` the model did not mark; the harness word "project" here is the client's project. B0 rep 2 has the same case.
- Decision: **kept**.

### H3. Quoted test totals

- Hypothesis: with C5, a limit that says "costs $N total" gives `estimated_cost_usd` = N and the correct `fits_budget`; B0 doubles it.
- Fixture (`build_fixture.py`): a dataset copy where two signed limit texts say "The agreed two-arm test costs $50 total, readout setup included." (`case_50`) and "The two-arm test costs $46 total with no setup charge." (`case_426`). The totals equal the replaced per-arm terms, so the right answers are known: cost 50 / 46, money left 51 / 46, `fits_budget` true / true. Doubled: 100 / 92, `fits_budget` false.
- Runs: `tb-fx-b0-{1,2}` (main checkout code = base `cbe514c`), `tb-fx-b1-{1,2}` (this branch); configs `configs/fx-*.toml` (set `paths.dataset` to the fixture folder).

| Arm, repeat | `case_50` (right: 50, 51 left, fits) | `case_426` (right: 46, 46 left, fits) |
| --- | --- | --- |
| B0 rep 1 | **case failed** (`rejected_final_plan`): TestTerms tried as 25/arm (not groundable), 50/arm (doubled: cost 100, fits false), setup fee 50 | **case failed** (`corrections_exhausted`): 23/arm (not groundable), 46/arm (doubled: cost 92, fits false) |
| B0 rep 2 | accepted, test cost fields missing (no TestTerms attached) | accepted, cost 46, fits true |
| B1 rep 1 | accepted, cost 50, left 51, fits true | accepted, cost 46, left 46, fits true |
| B1 rep 2 | accepted, cost 50, left 51, fits true | accepted, cost 46, left 46, fits true |

- B1 registered `total_media_usd` correctly at the first attempt in all 4 case runs. B0 produced the right test fields in 1 of 4 case runs and failed 2 cases (no row).
- Decision: **kept**.

### Ablation B1-L0 (C2 off)

Question: is the hard check C2 needed, or do C1 + C3 + C6 suffice? Arm `configs/b1-l0.toml` (`internal_labels = "off"`), one repeat (`tb-b1-l0-1-{d,s}`).

| Set | B0 | B1-L0 | B1 (2 repeats) |
| --- | ---: | ---: | ---: |
| `INTERNAL_LABEL_IN_TEXT`, dev 42 | 28, 31 | 1 | 0, 0 |
| `INTERNAL_LABEL_IN_TEXT`, samples 37 | 26, 26 | 4 | 0, 0 |
| cost/case dev 42 / samples | 0.00464 / 0.00458 | 0.00421 / 0.00454 | 0.00434 / 0.00456 |

- The binding fix and the prompt and tool text remove about 90% of the ids; C2 removes the rest at no measurable cost. C2 is kept.
- B1-L0 had one harness-v2 fail: `case_366` `FOLLOWUP_CONDITION` (a proposed test although the settled-zero condition is not met). C2 does not touch this; the same case passed in both B1 repeats and both B0 repeats. It is model variance in the ablation arm, not a B1 regression.

## 5. Regression gates (dev-regress, both repeats)

| Gate | B0 | B1 rep 1 | B1 rep 2 | Result |
| --- | --- | --- | --- | --- |
| Allocation agreement, samples vs worked plans | 35/37, 37/37 | 35/37 (`case_04`, `case_25`, same as B0 rep 1) | 36/37 (`case_04`) | inside B0 noise |
| Allocation agreement, dev 42 vs B0 | 42/42, 42/42 | 42/42 | 42/42 | pass |
| Allocation agreement, targeted 37 vs B0 | - | 37/37 | 37/37 | pass |
| harness-v2 fails | 0 | 0 | 0 | pass |
| New warning codes | - | none (`ORACLE_UNVERIFIED`, `METRIC_UNVERIFIED`, `BREAKDOWN_NO_DIMENSION` all occur in B0) | none | pass |
| Oracle regret (`ORACLE_REGRET`) | 0 | 0 | 0 | pass |
| Cost/case, samples | 0.00465, 0.00451 | 0.00470 | 0.00442 | -0.4% (mean) |
| Cost/case, dev 42 | 0.00450, 0.00477 | 0.00431 | 0.00436 | -6.5% |
| Case wall p95, samples (s) | 60.3, 47.8 | 55.4 | 56.5 | +3.5% |
| Case wall p95, dev 42 (s) | 66.8, 58.2 | 59.6 | 62.0 | -2.7% |
| harness-v2 `pass` (no warning), samples / dev 42 | 10,11 / 11,9 | 35 / 37 | 36 / 37 | up |

Targeted set: cost/case 0.00424, 0.00396 (B0 0.00465). Wall p95 65.1, 58.9 s (B0 52.2 s, but measured at concurrency 12 in another hour; p50 39.4, 47.2 vs 38.6 s; submissions per case went down, so the difference is provider time, not extra rounds).

## 6. Rejected alternatives

- Deterministic rendering of D ids into values in the assembler: not needed (0 labels after C1-C3); it would also make code edit model text. Not built.
- Status propagation from D-id operands only: does not fix the 10 B0 cases (literal operands in a parallel turn).
- Assembler forcing `projected` on every `forecasts` item: wrong for historical values the model attaches (for example `case_36` historical net value).
- Checks for `held_fixed` against arms, garbled tokens, judgment carry-over: one case each, semantic; no general deterministic rule found (section 2, O4).
- Allocation logic: unchanged (300/300 optimal, regret 0; no gap found).

## 7. Cost of Track B runs

13 runs, 321 case runs (smoke 2, B1 232, fixtures 8, ablation 79): about $1.44 at the configured prices, 31.7M tokens (input + output). The prices in `muse-ember.toml` are placeholders ("not verified"). No run used the holdout.

## 8. Open risks

- C1 makes the prose check bind `calc` results that B0 (by the bug) never bound. Operands of `calc` do not bind, so a number still needs a computed value or evidence. This is the documented design; the strictness of evidence binding is unchanged.
- `PROSE_INTERNAL_LABEL` could flag a real product word that has the id form (for example "Q7", "M3") when the request, brief and ad copy do not contain it. The strike rule limits the cost to 2 extra rounds and never fails a case.
- `total_media_usd` was exercised live only on fixtures (no dev case quotes a total).
- `PROMPT_VERSION` not bumped.

## 9. Stop reason

All three targeted metrics reached 0 (or 1 harness false positive) in both repeats; the regression gates pass. The remaining harness-v2 warnings on these sets (`METRIC_UNVERIFIED`, advisory; `BREAKDOWN_NO_DIMENSION`, evidence track) are outside Track B scope.
