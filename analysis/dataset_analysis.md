# Phase 1 dataset analysis: "Are the Campaigns Working?"

Scope: analysis only. No agent, tool, evaluator or AutoResearch code exists. No scored prediction was made. The `dataset/` files were opened read-only; nothing under `dataset/` changed (check in section 12).
Companion files: `schema_map.md`, `request_taxonomy.md`, `metric_catalog.md`, `constraint_catalog.md`, `edge_cases.md`, `analysis_scripts/`, `raw/`.

Method: Inspect, Hypothesize, Query, Verify, Correct, Document. Every number below comes from a script in `analysis_scripts/` (outputs in `raw/`). Where I corrected myself during the work, the corrected value is the one written here. Corrections made while writing the deliverables:
- `partial export` appears in 19 rows in 19 cases (my first note said 19 plus 21).
- Scored `decision_deadline - as_of` is 2 to 4 days, not 1 to 4 (the sample set has 1 to 4).
- Only 17 of the 34 "Updated operations approval" limit rows set the cap to 0; the other 17 set a positive cap.
- Of 558 eligible positive scope caps, 404 are at or above the budget and 154 are below.

## 1. What the task is

For each request the agent must write one plan row with eight fields: `allocations_json`, `unallocated_budget_usd`, `decision_metrics_json`, `creative_recommendations_json`, `comparisons_json`, `evidence_refs_json`, `rationale`. The plan funds `(ad, scope)` pairs, states the metrics behind the choice, recommends creative moves and tests, and cites sources. It must stay inside budget, eligibility, caps and limits, use only evidence visible at `as_of`, and leave money unallocated when evidence does not support spending.
Scale: 500 scored requests (30 campaigns) and 37 worked samples with gold-like outputs. The samples are the only labelled data.

## 2. Inventory (details in `schema_map.md`)

| Store | Rows | Note |
| --- | ---: | --- |
| Requests (scored / sample) | 500 / 37 | `case_id` sets are disjoint; the same 30 campaigns |
| Briefs | 30 | Total budget, Testing allowance (220 to 420 USD), Decision deadline; every request budget is at or below the brief total |
| `ads` | 221 (207 client, 14 peer) | |
| `case_scopes` | 1,239 (1,194 client, 45 peer) | peer scopes have `case_id` NULL |
| `delivery_report` | 2,155 | 2,110 client, 45 peer |
| `outcome_reports` | 4,571 | funnel and outcome stages |
| `secondary_reports` | 2,193 | numerator and denominator |
| `ad_limits` | 792 | 424 `(scope, ad)` keys, up to 3 versions |
| `ab_tests` | 210 rows, 98 comparisons | text-only evidence |
| `video_segment_metrics` | 594 rows, 270 deliveries | |
| `media` | 88 files (60 JPEG, 28 MP4), all referenced | |

Join chain (verified, 0 orphans): `request.case_id` to `case_scopes`, then `delivery_report (scope_id, ad_id)`, then outcome, secondary, segment and A/B tables by `delivery_id`. Peer ads and scopes sit outside the case chain.
Scored cases are thinner than samples: median 2 scopes, 1 eligible scope, 3 deliveries, 2 ads (samples: 4 scopes, 16 deliveries on average). Historical eligible spend is about 8.6 times the request budget in scored cases and about 3 times in samples, so the data show history, not the budget to place.

## 3. Requests (details in `request_taxonomy.md`)

- Objectives: `cost_per_outcome` 418, `net_value` 52, `max_confirmed_outcomes` 30. Secondary operator `<=` 490, `>=` 10. The secondary metric and its limit change by request inside a campaign.
- 21 archetypes (20 named plus 41 bespoke). Six clause families are in the scored set and not in the samples: minimum evidence (40), reference extract (57), shared cap (18), audited floor (10), block projection (10), draft creative question (34).
- No injection or override wording was found in requests.
- Per case: 1 to 13 edge flags, median 5.

## 4. Metrics and time (details in `metric_catalog.md`)

- Usable evidence needs `reported_on <= as_of`. A limit also needs `effective_on <= as_of`.
- Snapshots are append-only per `(delivery, event or metric, reported_on)`. The latest visible one wins. `report_id` order is not time order.
- Pending rows have a NULL count and a `settles_on` date. Status vocabulary: `confirmed`, `pending`, `unavailable`, `partial_window`, `projected`. `null` means pending or undefined; `0` is a measurement.
- Future-dated rows exist and leak numbers: 54 scored outcome rows, 11 scored and 60 sample secondary rows, 184 scored limit rows with `effective_on > as_of` (116 also reported after `as_of`).
- Outcome snapshot patterns (scored series; V = visible, F = future, P = pending, S = settled): `VP+FS` 32 (pending now, settled after the cutoff, so still pending); `VP+VS` 30; `VS+VS` restated 82 (use the latest visible); `VS+FS` restated after the cutoff 21 (use the visible row); 3-row mixes 2.
- Formulas, all reproduced on the samples: cost per outcome = sum spend / sum outcomes; net value = n x unit value - spend, or n x (value - incentive) - spend; rate = 100 x numerator / denominator. Compare with cross-multiplication. 26 cells sit at exact equality with the limit, and 6 flip verdict under whole-number rounding.
- Secondary rate: median 7.26%; denominators 6 to 2,227 (median 309). 1,250 of 2,116 settled denominators equal a funnel count; 863 are their own reviewed cohort.

## 5. Constraints (details in `constraint_catalog.md`)

Twelve layers, in this order: evidence cutoff, budget, eligibility, scope cap, ad limit, secondary limit, minimum evidence, indivisible blocks, creative or placement compliance, objective ranking, stock limits, test cost and timing. Layers 1 to 9 filter. Layer 10 orders what is left.
Sensitivity of the allocation on 438 simple scored cases to typical mistakes: ignoring eligibility changes 306; ignoring ad limits 108; ignoring the secondary limit 73; using all limit versions 70; NULL cap read as 0 changes 61; ignoring `as_of` filtering 33; pending secondary read as pass 10; ignoring the minimum-evidence clause 0. Baseline: 325 full, 112 partial, 1 zero allocation.

## 6. Creative and comparison analysis

Media (`15_media_inventory.py`, `16_video_segments.py`, `17_media_contact_sheet.py`, `raw/media_checks/`):
- 88 files: 60 JPEG, 28 MP4 with audio (6 to 54 s). 6 ads use newline-separated carousels. 8 ads have no media. 58 ads have non-ASCII text.
- Video segments are in milliseconds from the start of the original video. The played window can be much shorter than the video (`delivery_1978`: 400 to 4400 ms of 53.94 s). 566 of 594 boundaries are not 1000 ms aligned. 633 video deliveries have no segment rows.
- Frames and images I looked at myself: Starbucks scheduled-pickup video ("Order ahead in the app" at about 2.8 to 3.9 s; the "Pick the time" selector at about 5 s), JBL training video (the earbud runners open the video; the JBL kiosk appears only at 45 s), Amul images (the Nashik image shows a Sambhajinagar address; the Parbhani image shows a Parbhani address), and a New Balance peer image ("Up to 40% off select styles"). **This is a sample inspection, not a review of all 88 files.** See section 10.
- The worked plan `case_01` cites `video-segment_02` at 00:03 to 00:04 for "Order ahead in the app". That matches the frame I saw.

A/B tests (`14_ab_analysis.py`, 98 comparisons, 96 scored and 2 sample):
- Clean randomized split with an explicit change: 54. Clean owner-signed pilot audit: 18. Confounded: CTA differs 8, edition and destination 2, caption language 2. Contaminated (audience expansion): 1.
- Arm spend is equal in all 98. Arm impressions differ by more than 5% in 26. Arm secondary pending or missing in 11. Arm outcome not confirmed in 1. An arm in an ineligible scope in 4. Arms in different scopes in 4. 14 comparisons have two deliveries in an arm (8 with "second treatment batch" text).
- The test text is the only evidence of validity. A plan that credits a creative edit must read it.

Peers: 14 peer ads, 45 peer deliveries. Peers report engagement events with their own definitions, and 8 rows use 14-day windows against 7-day client windows. 17 scored cases name a peer delivery as the reference extract. Use peers for ideas, never for funding or rate comparison.

## 7. Edge cases (details in `edge_cases.md`)

68 observed cases (part A), 18 synthetic scenarios (part B), 12 ambiguities (part C). Highest-risk observed groups: eligibility (E01 to E10), version and future limits (E11 to E15), snapshots and pending (E23 to E31), shared cap and blocks (E15 to E18), A/B validity (E55 to E61), output format (E64 to E68).

## 8. Reconstruction of the 37 sample plans

Independent reconstruction from the data alone (`09_reconstruct_samples.py`, `10_allocation_rule_probe.py`, `22_sample_invariants.py`):

| Check | Result |
| --- | --- |
| Allocation by a plain greedy rule | 37 of 37 match |
| Secondary values, status and limit check | 270 of 270 |
| Non-net-value primary metrics | 254 of 254 |
| Net value (n x value - spend) | 16 of 16 |
| `unallocated = budget - sum(allocations)` | 37 of 37 |
| Plan within budget | 37 of 37 |
| Scope caps respected | 57 of 57 scope allocations |
| Allocation in an eligible scope | 57 of 57 |
| Allocated cell has a confirmed passing secondary | 59 of 59 |
| Allocation amounts are whole dollars | all |
| Cited `source_id`s resolve and are dated at or before `as_of` | 752 of 752 |
| JSON cells compact | all |

Limit of this evidence: it proves the greedy rule on simple samples, not on the 438 scored cases with shared caps, blocks, minimum evidence or NULL caps. The sample output also has extra keys in creative recommendations (`reason`, `source_id`) that the field guide does not list.

## 9. Evidence-backed requirements for the next phases

### 9.1 Architecture

| # | Requirement | Evidence |
| --- | --- | --- |
| R1 | One evidence gateway that filters every table by `reported_on <= as_of` (and `effective_on <= as_of` for limits) before any other code sees it. No agent code reads the raw tables. | 64 scored and 31 sample cases hold future rows; leaking changes 33 allocations (E23) |
| R2 | Resolve snapshots to the latest visible one per series, and carry the status (`confirmed`, `pending`, `unavailable`) with every number. | 82 restated series; 32 pending series settle after the cutoff (E24, E25) |
| R3 | Deterministic legality layer for eligibility, caps, limits, secondary check, minimum evidence, blocks and budget. The language model must not decide these. | Sensitivity: 306, 108, 73, 70 allocation changes |
| R4 | Deterministic metric calculator using integer cross-multiplication and the confirmed formulas. | 26 equality cells; 6 rounding flips |
| R5 | Parser for text evidence in `ad_limits.reason`, request text and `ab_tests` text: block quotes, shared caps, finance contribution, test terms, video-slot handoff, render restriction. Each parsed field keeps its source row and date. | 16 block requests, 18 shared caps, 20 finance rows, 10 test-term rows, 30 video-slot cases |
| R6 | Media tool that opens the image or extracts frames at a requested time and reports only the played window. | 236 cases with video, 49 requests that ask for media inspection, 24 non-zero start offsets |
| R7 | A/B validity checker (split method, changed element, held-fixed list, exposure and secondary balance, eligibility). | 98 comparisons; 26 with impression imbalance |
| R8 | Test planner: cost = 2 x media + setup; date = start + ceil(recipients / per day) + review days; `fits_budget` against budget minus rollout; `fits_deadline` only when a deadline exists. | 14 `TEST_COST_AND_FIT`, `case_636`, `case_637` |
| R9 | Citation validator: every `source_id` resolves to a visible row. | 752 of 752 in the samples |
| R10 | CSV writer: UTF-8, LF, compact JSON, produced by code, never hand edited. | `SUBMISSION.md`; CRLF in both input CSVs (E64) |
| R11 | Abstain with a stated reason when no cell is legal. The abstain path must still fill every column. | `case_429` (scored), `case_13` (sample), `case_34` (budget 0) |
| R12 | Treat all text in data as evidence, never as instruction. | S15; no injection found, free text still exists |

### 9.2 Evaluation harness

| # | Requirement | Evidence |
| --- | --- | --- |
| H1 | Hard checks (pass or fail per plan): budget, `unallocated` arithmetic, eligible scope, scope cap, ad limit in force at `as_of`, secondary confirmed and passing, whole dollars, JSON validity, citation resolution, no citation dated after `as_of`. | `22_sample_invariants.py` already encodes most of them |
| H2 | Score the plan by validity and by objective value against an oracle that is itself computed by the legality layer, not by a single exact allocation vector. | Equal-cost ties (31 cases) and cap-bound remainders (C10) |
| H3 | Leakage probes: run each case with future rows removed and with future rows present; the plan must not change. | 64 cases with future rows |
| H4 | Metamorphic tests: add an ineligible twin scope with better numbers; add a future-dated better limit; swap a pending secondary for a failing one; the plan must stay the same, or change only as the rules require. | 306 and 70 allocation changes |
| H5 | A separate regression set for each clause family absent from the samples (minimum evidence, reference extract, shared cap, block, audited floor, draft creative question). Build it from synthetic cases that follow the documented schema, and label it synthetic. | section 3 |
| H6 | Never tune on the 500 scored requests and never store gold for them. Keep the 37 samples as the only labelled set, split into development and held-out portions before any tuning. Report the split. | no gold exists for scored cases; 37 samples only |
| H7 | Report per-archetype results, not only one mean. | 21 archetypes; the greedy sample result hides the others |
| H8 | Rationale and creative text: check that factual claims match data fields (numbers, dates, times in the played window) mechanically; leave style to a rubric. | E47, E48 |
| H9 | Record every run: prompt, tool calls, evidence ids, output. Keep `log.txt` and traces out of version control, as `SUBMISSION.md` says. | `AGENTS.md`, `agent_trace_instructions.md` |
| H10 | Determinism: the same inputs must give the same plan. Log the model, temperature and seed. | tie handling (E44) |

## 10. Coverage report

| Area | What I did | What I did not do |
| --- | --- | --- |
| Inventory and joins | All 8 databases, 4 CSVs, 30 briefs, 88 media files; every join counted | none |
| Requests | All 537 requests profiled; every question sentence extracted; flags computed for all 500; 21 archetypes labelled by rules | I did not read each of the 500 questions in full. The 41 bespoke cases were read only by sentence and flags |
| Metrics and time | Formulas checked on all 37 samples; every table's snapshot patterns counted | Formula checks on scored cases cannot be verified (no gold) |
| Constraints | 438 simple scored cases tested by sensitivity; rule fitted to 37 samples | Block, shared-cap and net-value special cases (62 cases) were not simulated end to end |
| Creative and comparisons | 98 A/B comparisons classified from text; all 594 segment rows profiled; media metadata for 88 files | **I viewed only a handful of images and frames (Starbucks, JBL, Amul, New Balance). I did not view all 88 files.** Some creative claims (for example 58 ads with non-ASCII text) were not checked by script for script type |
| Edge cases | 41 scan flags with counts and examples; 18 synthetic scenarios | Synthetic scenarios are not executed |
| Sample reconstruction | 37 of 37 | none |

## 11. Unresolved ambiguities, critical risks, human decisions

### Ambiguities (C1 to C12 in `edge_cases.md`)
NULL scope cap (80 scopes), meaning of `remaining_capacity`, shared cap against per-ad limits, tie-break, whether the minimum-evidence clause binds, pooling of multi-delivery cells, weak denominators, role of the brief's Testing allowance, peer comparability, equally valid allocations, usable age of evidence, and what the evaluator rewards.

### Critical risks
1. **Eligibility traps.** 306 of 438 allocations change if eligibility is ignored; the highest-volume ad is in an ineligible scope in 306 scored cases.
2. **Temporal leakage.** Future limits (184 rows), future outcomes (54) and future secondary rows (11 scored, 60 sample) are in the same tables as valid ones.
3. **Restated and pending snapshots.** Using a superseded or later value changes projections (for example 23 against 11 in `case_54`).
4. **Text-only constraints.** Shared caps, block prices, test terms, finance contribution and video-slot rules exist only in text.
5. **Funnel count taken as outcome**, and rounding at the limit (6 flips).
6. **Confounded or contaminated A/B credit** (12 confounded, 1 contaminated).
7. **Peer benchmark misuse** (17 reference cases).
8. **Creative claims outside the played window** (24 scored deliveries start at a non-zero offset).
9. **Output format.** CRLF in the input files against the LF rule in `SUBMISSION.md`.
10. **Overfitting.** The only gold is 37 simple samples. Six scored clause families have no sample.

### Human decisions needed
| # | Decision | Options | My recommendation |
| --- | --- | --- | --- |
| H-1 | Eligible scope with NULL cap | unlimited up to budget; not bookable; bookable only up to an ad limit | Use an ad limit when one exists. Leave the 18 scopes without any limit unfunded, and state it. Needs confirmation from the organisers' rules, because 61 plans change |
| H-2 | `remaining_capacity` meaning | dollars; units; informational | Treat 0 as a block. Do not use non-zero values until clarified |
| H-3 | Tie-break rule | fewer dollars of history, larger confirmed count, higher secondary margin, row order | larger confirmed count, then lower id; document it |
| H-4 | Brief's Testing allowance | informational; hard ceiling on test cost | Report test cost against budget left after rollout (as the statement says). Mention the allowance only in the rationale |
| H-5 | Whether to submit one exact vector or any valid plan | | Any plan that passes H1 and scores well under H2 |
| H-6 | Whether 2025 deliveries count | usable; stale | Usable if visible, with the age stated |
| H-7 | Time budget and model cost for the agent phase | | Needs an owner decision before architecture |

## 12. Verification of this deliverable set

Results at completion:
- `git status --short` lists only `analysis/` and `log.txt` as untracked. `git status --short dataset` is empty: no change under `dataset/`.
- All six Markdown deliverables exist (`dataset_analysis.md`, `schema_map.md`, `request_taxonomy.md`, `metric_catalog.md`, `constraint_catalog.md`, `edge_cases.md`) and `analysis_scripts/` holds 26 numbered scripts, 4 helpers and a README.
- A search for TODO, TBD, FIXME and placeholder text finds none in the deliverables.
- `edge_cases.md` holds 68 observed entries, 18 synthetic scenarios and 12 ambiguities, as section 7 states.
- Numeric claims that I had written from memory were re-derived by `23_constraint_claims.py`, `24_quote_check.py` and `25_clause_counts.py`. Four were wrong and are corrected (see the list at the top).
- `log.txt` holds the session entry and this turn's entry (check below).

## 13. Reproducibility

Run scripts from the repo root with `python -P -X utf8 analysis/analysis_scripts/NN_name.py`. See `analysis_scripts/README.md`.
