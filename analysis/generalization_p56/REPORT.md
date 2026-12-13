# Phase 5.6: generalization and overfitting

Build under test: `phase55/cleanup` HEAD `2afff4a` (includes `df8fb61`). No file in `code/` changed. No evaluator version was added. The sealed holdout labels were not read.

## Records

| Folder | Content | Model calls |
| --- | --- | ---: |
| `agent1_generalization/` | 33 synthetic solver cases, expected results written from the problem rules | 0 |
| `agent2_overfitting/` | Invariance of gateway, calc and solver under row shuffle and id changes (all 500 request inputs, see `HOLDOUT_EXPOSURE.md` A12) | 0 |
| `agent3_warnings/` | Hand recomputation of the 12 warning cases of `p5f-2-d` | 0 |
| `followup_agent1_ids/` | Cause of each difference under opaque and renumbered ids (300 dev + 37 samples) | 0 |
| `followup_agent2_e2e/` | 10 synthetic cases through the full LLM pipeline, `muse-ember` production config | 42 |

## 1. Deterministic generalization

| Test | Result |
| --- | --- |
| Synthetic solver cases | 33/33 pass; 12/12 boundary flips correct; 8/8 invariance cases unchanged |
| Row shuffle (all tables) | 500/500 identical |
| Renumbered ids (`prefix_M`), 337 dev+sample cases | 182 identical, 134 tie, 18 list order, 3 metric change; 162/162 changed allocations are legal with equal objective and total |
| Opaque ids, brief regex kept | 337/337 change: 0 of 30 briefs load (`code/orchestrate/gateway/__init__.py:244`) |
| Opaque ids, brief regex patched in the test only | Same result as renumbered ids |

## 2. End-to-end generalization (live)

| Metric | Result |
| --- | --- |
| Cases | 10 (bases `case_01`, `case_02` samples) |
| Evaluator (harness 2.1, unchanged) | 10/10 pass, 0 hard failures |
| Decision correct vs pre-registered expectation | 9/9 valid expectations; 1 expectation was wrong (c02_cf_limit: allocated cells are at 5.0%, so `<=5` holds) |
| Paraphrase consistency | 5/5 runs equal their base allocation |
| Counterfactual flips | 4/4 correct |
| Regret | 0 on the 5 cases with a gold answer; not measured on changed cases |

Not covered live: superseded snapshot, dashboard vs settled count, missing evidence, a separate creative-placement case. The offline tests cover these classes in the solver only.

## 3. Warning reconciliation (`runs/p5f-2-d`, 300 dev cases)

| Harness | Cases with warnings | Warning occurrences | By code (cases / occurrences) |
| --- | ---: | ---: | --- |
| 2 | 12 (pass_with_warnings) | 28 | METRIC_UNVERIFIED 10/24, CITATION_SUPERSEDED 2/3, METRIC_SOURCE_DASHBOARD 1/1 |
| 2.1 | 12 (11 pass_with_warnings + `case_323` fail) | 26 | METRIC_UNVERIFIED 10/24, CITATION_SUPERSEDED 1/1, METRIC_SOURCE_DASHBOARD 1/1 |

Classes (12 cases): 10 evaluator limitation (4 of them also have one row with no signed contribution, which the agent correctly reports as unavailable), 1 genuine defect (`case_323`, fixed by `df8fb61` after the run), 1 false positive (`case_482`). Per owner instruction, no evaluator version is added for the benign warnings.

## 4. Findings

| # | Severity | Finding | Impact on this submission |
| --- | --- | --- | --- |
| F1 | Low | Brief loader needs `**Campaign ID**` + `campaign_\d+` and exact budget labels; a non-matching brief is skipped with no warning | None: `problem_statement.md:71` and all 30 briefs fix this format. Input contract, not overfitting |
| F2 | Low | `ad_\d+` / `DATASET_ID_RE` id patterns in obligations and verify | None for the dataset; not run by the invariance test |
| F3 | None | Ties break by id text order | Legal, equal objective; evaluator scores by regret |
| F4 | None (closed) | 4 dev cases (`case_107`, `412`, `457`, `565`) showed a metric change under renumbered ids. Trace (`f4_trace/`): each cell pools 2 deliveries; reversing their order changes only the order of `delivery_ids` and `source_ids` lists. All values (exact counts, rates, operands) are equal. The follow-up classifier compared raw JSON, so it counted list order as a metric change | None. No wrong evidence can be selected. No code change |
| F5 | Low | Reason code `net_value_not_positive` when net value is unknown (synthetic case D3) | Decision correct; rationale wording only |
| F6 | Low–medium, fixed | `case_323` dashboard count shown instead of settled count | Fixed by `df8fb61`; no full dev run on HEAD confirms it yet |

## 5. Decisions (owner approval, Phase 5.6 final)

- F1, F2, F3: accepted as the input contract. No change.
- F4: traced and closed as a test artifact. No change.
- F5: deferred.
- F6: `df8fb61` kept.
- No change to the architecture, prompts or frozen evaluators.

## 6. Limits of the live generalization tests

- 10 cases, 2 base requests (`case_01`, `case_02`), 1 model config (`muse-ember`), 1 run per case. The results do not give a rate with statistical confidence.
- Paraphrase consistency covers 2 groups only (5 runs).
- Regret is measured only on the 5 cases with a gold answer.
- Not covered live: superseded snapshots, dashboard vs settled counts, missing evidence, a separate creative-placement or A/B case. These classes have offline solver tests only (`agent1_generalization/`).
- The gateway and LLM path on request wording from outside the dataset is tested only by these 5 paraphrase runs.
- One expectation in `CASES.md` (`c02_cf_limit`) was wrong; the record keeps it as written.

## 7. Freeze readiness

No blocking defect. The remaining condition is that the final scored run on HEAD confirms the `case_323` fix (F6).
