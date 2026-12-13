# Independent audit of baseline B0 (Phase 4, section 1)

Subject: `runs/b0-full-muse-01/output.csv` (sha256 `e69edcca...660d`, tag `baseline-b0`, model `muse-ember-1.1`, prompt `b0.3`). Evaluator under test: `harness-v1`.
Nothing under `code/`, `dataset/` or `runs/` changed. Protocol: `PROTOCOL.md`. Split: `split.json` (300 dev / 200 holdout, frozen before the audit).

## 1. Method and coverage

| Layer | Cases | Independence | Output |
| --- | ---: | --- | --- |
| Mechanical oracle (exhaustive) | 500 scored + 37 samples | Built from `dataset/` only; no evaluator or agent code read; traces read only after results existed | `oracle/` |
| Blind semantic review (8 reviewers) | 154 = all 62 harness-flagged + 92 clean passes (≥20% per archetype, min 2) | Flagged and clean cases mixed at random; reviewers never saw verdicts; expected decision written before the submitted row | `semantic/` |
| ScaleDown ablation | 37 samples + 42 dev cases, 2 arms x 2 repeats | Config copies differ in one line only | `ablation/` |

Oracle validation: 37/37 sample allocations equal the worked plans (first run 31/37; an oracle bug was found and fixed). Hand checks on 15 hard scored cases (min evidence, shared cap, block, audited floor, net value, reference extract). 135 scored cases needed hand annotation of request sentences or creative compliance (`oracle/annotations.json`).

Holdout per-case labels are sealed outside the repository (`seal.py`, `SEALED_MANIFEST.json`). This report names holdout cases only for the disputed `case_642`.

## 2. Actual decision quality

| Measure | Result | 95% interval |
| --- | --- | --- |
| Allocation equals the independent optimum (oracle, 500 cases) | 500/500, regret 0 in every case | common-mode risk, see section 5 |
| Allocation correct (semantic, 154 cases) | 153/154; 1 ambiguous (creative-compliance reading) | |
| Unallocated money | 500/500 legitimate; 0 missed opportunities; 0 overspent | |
| Temporal leakage (cited row after `as_of`) | 0 | |
| Decision errors (allocation or a mandatory deliverable wrong), flagged stratum | 1/62 | 0.3% to 8.6% |
| Decision errors, clean-pass stratum | 4/92 | 1.7% to 10.7% |
| **Estimated audited decision accuracy (500)** | **96.0%** (about 20 cases with a decision error) | about 90.5% to 98.3% |
| Rows without any defect (estimate) | 65.5% | |

All 5 decision errors are in deliverables, not in money:

| Mechanism | n | Split |
| --- | ---: | --- |
| A quoted test total ("$N total") read as a per-arm price, then doubled; `fits_budget` becomes wrong | 1 (oracle also finds a second case) | holdout |
| Proposed follow-up test violates the binding creative clearance in force | 1 | holdout |
| "Which breakdown matters" not answered with a delivery dimension | 1 | holdout |
| Creative fit opinion overrides the request's outcome definition (wrong claim about which outcomes count) | 1 | dev `case_519` |
| One-sided image check: the approved image shows another city's address; the row tells the client to keep it | 1 | dev `case_595` (allocation ambiguous) |

## 3. Minor defects (no allocation change)

Found in 50 of 154 reviewed cases. Mechanisms, most frequent first:

| Mechanism | Evidence | Prevalence |
| --- | --- | --- |
| Internal value labels (`D12`, `M1`, `O2`, `M?`) in client text instead of numbers. Cause: the submit check `PROSE_NUMBER_UNBOUND` rejects numbers it cannot bind, so the model writes labels | most reviewers | regex hit in 405/500 rows (upper bound; not yet validated) |
| Projected values (net value, projected outcomes) labelled `confirmed`. Cause: `calc` gives a derived value the status of its inputs; submit does not check forecast status | 15+ reviewed cases | 84/500 rows by a rough text scan |
| Metric row uses the newest report even when it is an operational dashboard export; the decision itself uses the signed count | dev `case_323` (+1 holdout) | 2 by oracle |
| Breakdown questions answered with "scope" instead of the dimension (device, OS, city) that reverses the ranking | dev `case_169`, `case_213`, `case_234` | |
| Video claims from an 8-frame contact sheet: late timestamps, wrong opening shot, whole-window claims | dev `case_328`, `case_391` | |
| Proposed test `varied` / `held_fixed` lists do not match the two arms | dev `case_392` | |
| Creative claim without media inspection | dev `case_580` | |
| Text damaged after repeated submit rejections (`8.Phase2%`) | dev `case_268` | |
| A recorded judgment does not reach the output (conflicting creative advice) | dev `case_210` | |

## 4. Evaluator (`harness-v1`) reliability

| Signal | Cases | Audit result | Precision |
| --- | ---: | --- | --- |
| `S7_SECONDARY_NOT_PROVED` (the only fail) | 1 | `case_642` is legal and optimal (section 6) | 0/1: false positive |
| `OBJECTIVE_GAP` | 44 | oracle regret 0 in all 44 | 0%: the structural oracle ignores request clauses |
| `UNALLOCATED_WITH_HEADROOM` | 27 | all unallocated money legitimate | 0% |
| `METRIC_UNVERIFIED` (advisory) | 16 | 13 have a real metric defect (mostly status of projections) | informative but not specific |
| `CITATION_SUPERSEDED` | 2 | both real minor defects | 2/2 |
| `pass` (clean) | 438 | 33.7% have a defect; 4.3% a decision error | false negatives |

Conclusion: the 99.8% pass rate measures mechanical legality, which is in fact about 100%. It does not measure deliverable correctness or text quality. harness-v1 has no check for test-cost arithmetic against the quoted terms, forecast status, internal labels in client text, report authority of metric rows, breakdown answers, or proposed-test compliance. Its only fail and both of its objective warnings are false positives.

## 5. Uncertainty

- Common mode: the oracle and the agent share readings (an empty scope cap = no cap; deliveries of one ad and scope are pooled; a rate equal to the limit passes; fill legal cells cheapest first). Four reviewers noted the alternative "lowest blended cost only" reading for cost-per-outcome splits; the question wording supports the fill reading.
- Severity line: the 5 decision errors sit near the deliverable/minor border; a lenient grader would call 2 of them minor.
- The 92-case clean sample gives wide intervals (section 2).
- Reviewer scratch files collided once in the shared scratchpad (r7 note); reviewers then moved to private folders. No verdict was exposed.

## 6. `case_642` (independent finding)

The request allows a worst-case check of the pending secondary. 98 settled checkouts with 0 misroutes, 2 unresolved, cohort 100. Worst case 2/100 = 2.00%, limit "at or below 2%": passes with zero slack. Funding `ad_191` ($140) is legal and optimal; the strict reading "pending never passes" contradicts the request text. Both the oracle and reviewer r4 reached this before they saw the row. The agent and the verifier are right; `harness-v1` is wrong (it applies request-text obligations only to fixtures).

## 7. Root causes (general mechanisms)

1. Status propagation in `calc` (projections become `confirmed`).
2. Prose-number binding pushes the model to internal labels.
3. Test-terms schema has only a per-arm price field.
4. Evidence tool ranks reports by date, not by authority.
5. Evidence is keyed by scope; no field names the delivery dimension that differs.
6. Coarse fixed-interval video sampling; no check of claims against frames.
7. Proposed tests are not checked against binding creative clearances or against their own arms.
8. `decision_deadline` is not offered as the date for test timing.

## 8. ScaleDown (section 2 of the brief)

See `ablation/REPORT.md`. No effect on correctness, corrections, tokens or citations above the repeat noise. +7.6 s wait per case before the first model call (p < 0.001). 33% of shown facets wrong by heuristic truth; the tool suggestion is never shown to the agent. Recommendation: owner decision (disable, or keep with a non-blocking integration).
