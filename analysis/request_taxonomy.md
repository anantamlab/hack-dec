# Request taxonomy

Evidence: `analysis_scripts/01_requests_profile.py`, `04_question_sentences.py`, `05_request_taxonomy.py`, `20_archetypes.py`, `25_clause_counts.py`. Raw: `raw/question_sentences_all.txt`, `raw/archetypes.txt`, `raw/archetype_labels.json`, `raw/request_flags.json`, `raw/sample_requests_readable.txt`, `raw/scored_requests_readable.txt`.

Method and its limit: archetypes come from my reading of the question wording and a rule-based labeller. They are a map for analysis, not a ground truth. The labels are not an input to any evaluator. The 41 bespoke cases need their own reading.

## 1. Structured fields (all requests)

| Field | Scored (500) | Sample (37) |
| --- | --- | --- |
| Campaigns | 30 (17 to 21 requests each) | the same 30 campaigns; disjoint case IDs |
| `objective` | `cost_per_outcome` 418, `net_value` 52, `max_confirmed_outcomes` 30 | `cost_per_outcome` 34, `net_value` 2, `max_confirmed_outcomes` 1 |
| Secondary operator | `<=` 490, `>=` 10 | `<=` 33, `>=` 4 |
| Budget | 120 to 215 USD, all whole dollars | 0 (`case_34`), 40, 50, 70, then 125 to 200 |
| Gap `decision_deadline - as_of` | 2 to 4 days | 1 to 4 days |
| `as_of` | 2026-01-13 to 2026-12-20 | 2026-01-17 to 2026-12-17 |

The secondary metric and its limit vary per request inside one campaign (`campaign_04`: 3 metrics, 4 operator and limit variants). Always read the request row, not the campaign.
Every request budget is at or below the campaign brief total (30 briefs: `Total budget`, `Testing allowance`, `Decision deadline`).

## 2. Archetypes (scored counts)

| Archetype | n | Core ask | Special evidence |
| --- | ---: | --- | --- |
| BREAKDOWN_ELIGIBLE_SPLIT | 44 | Split the budget across eligible markets | ineligible twin scope of an eligible one |
| BESPOKE_LONG_TAIL | 41 | Case-specific questions | 18 have an A/B, 6 have video segments |
| MIN_EVIDENCE_COMMIT_LAST | 40 | Commit the last dollars; "Require at least N confirmed outcomes" | pending outcomes in 20 cases |
| PAST_REPORT_BENCHMARK | 38 | Use a delivery as "reference extract" and a peer as a target | reference extract named in the question |
| CREATIVE_EARNS_NEXT_DOLLARS | 36 | "Which creative earns the next $N" | secondary cap in the question |
| ROOM_ALLOCATION_ACCOUNT_NOTE | 34 | Use "available room in each approved market" | caps and scope limits |
| ADDITIONAL_SPEND_BEFORE_CUTOFF | 34 | Extra spend before the cut-off | future-effective limit in all 34 |
| CREATIVE_CREDIT_CLAIM | 30 | What can the account team claim from a creative edit | A/B present in all 30 |
| GO_LIVE_COMPLETED_AB_PLUS_FOLLOWUP | 30 | Which version to buy, what the finished trial shows, a follow-up test | A/B in 30; video segments in 20 |
| CONDITIONAL_FOLLOWUP_ZERO_COUNT | 20 | Follow-up test only if the settled count is zero | pending outcomes in 10 |
| PLACEMENT_REVIEW_CREATIVE_REQUIREMENT | 20 | Placement review with a creative requirement | provisional clearance row |
| PEER_CREATIVE_IDEA | 19 | Idea from a peer advertiser | peer delivery in 17 |
| SHARED_CAP_ROLLOUT | 18 | A shared cap across ads, dated | limit text and request text disagree on totals |
| REVIEW_AB_REPORT | 18 | Review an A/B report; may the edit go live | A/B in all 18; secondary pending in 9 |
| ROLLOUT_PLUS_COMPARISON_SPEND_EFFECT | 16 | Rollout split, and whether a proposed comparison affects today's spend | a draft creative question |
| TEST_COST_AND_FIT | 14 | Price a test and say whether it fits | test terms in limit text |
| NEXT_DOLLARS_SIMPLE | 12 | Plain "where do the next dollars go" | |
| INDIVISIBLE_BLOCK_PROJECTION | 10 | One whole block, projected outcomes | signed quote supersedes provisional |
| NET_VALUE_RESERVATION_ALTERNATIVES | 10 | Full-budget alternatives; at most one | net value must be positive |
| AUDITED_RATE_FLOOR | 10 | Audited rate must reach a floor | operator `>=` |
| NET_VALUE_PRODUCT_BLOCK | 6 | Which product leads, using signed contribution | finance text |

Total 500. Objective split inside archetypes: net_value occurs in 11 archetypes (52 requests); max_confirmed_outcomes in 11 archetypes (30 requests, 10 of them in INDIVISIBLE_BLOCK_PROJECTION).

Observation: the samples cover mostly simple structure (4 scopes and 16 deliveries per case on average). They do not contain the min-evidence clause, the "reference extract" clause, the shared cap, the audited floor or the block projection (counts in section 3).

## 3. Clause catalog

Counts are regex matches over the question text, so they are lower bounds or close counts (`25_clause_counts.py`).

| Clause | Scored | Sample | What it requires |
| --- | ---: | ---: | --- |
| "Require at least N confirmed outcomes before funding an unproven option" | 40 | 0 | Minimum confirmed count; pending does not count |
| Names `delivery_NNN` as the reference | 57 | 0 | Use that delivery as evidence or as benchmark |
| Shared cap with dated values | 18 | 0 | Pick the cap in force at `as_of`; combine with per-ad limits |
| "The draft creative question is ..." | 34 | 0 | Recommend a comparison only if it addresses the question |
| Test, A/B, comparison or experiment wording | 181 | 11 | Comparison section needed |
| Date in the text ("report by", "settle by") | 3 (lower bound; deadlines mostly in the `deadline` field) | 0 | `fits_deadline` |
| Split or how-many-dollars wording | 70 | 3 | Allocation split |
| "Which creative, version, ad, product or message" | 85 | 1 | Name the ad |
| "Credit" or "credited" | 159 | 8 | Attribution claim must be checked against A/B evidence |
| Peer, benchmark or reference-extract wording | 57 | 1 | Peer used as context only |
| Conditional spend ("only if", "leave unallocated", "Spend only") | 43 | 1 | Abstention path |
| Block projection recipe | 10 | 0 | `floor(price / spend x outcomes)` |
| Audited rate floor | 10 | 0 | Operator `>=` |
| Media inspection wording (footage, clip, image, artwork, framing) | 49 | 3 | The agent must look at the media |

Other recurring clauses seen in the readable dumps:
- Outcome definitions in the question ("Count one paid and fulfilled ... once"). They match `outcome_reports.measurement_definition` and decide what counts as an outcome. Windows vary by report.
- "The test is awaiting approval": a proposed test, not a completed one.
- "These amounts already reflect returns and offer credits" (`case_36`): do not subtract returns twice.
- "The first-attempt floor and the zero-misroute requirement apply separately" (`case_429`): two independent checks.
- "A corrected retry can count as an eventual qualifying checkout but cannot pass this first-attempt check" (`case_429`): definition limits which numerator applies.

## 4. Instruction types

| Type | Examples | Where |
| --- | --- | --- |
| Explicit | Budget, objective, secondary limit, minimum count, "book at most one block" | request fields and text |
| Implicit | Use `as_of` as cutoff; fund eligible scopes only; whole dollars; do not fund peers | `AGENTS.md`, problem statement, worked plans |
| Conditional | "Recommend a follow-up creative test for ad_X only if the current cohort has a settled count of zero"; "Spend only if both safety checks pass"; "if neither offers positive net value" | request text |
| Conflicting or competing | Shared cap (110) against per-ad limits (72 + 53 = 125); provisional against signed quote; secondary rate pass against pending evidence; cheapest ad against ineligible scope | request text against data |
| Evidence-gated | A/B credit claim needs a clean split; video claim needs the played window | tables and media |

## 5. Reasoning steps by request type

| Step | Required by |
| --- | --- |
| Filter to the visible time slice | all 500 |
| Select the latest visible snapshot per series | 136 multi-snapshot outcome cases, 15 multi-snapshot secondary |
| Resolve the limit version in force | 152 multi-version limit cases |
| Apply eligibility, caps, secondary limit | 438 simple cases |
| Rank by the objective, break ties | all |
| Handle all-or-nothing blocks | 16 block requests |
| Evaluate an A/B for validity | 96 requests with an A/B |
| Price a test and compute a date | 14 `TEST_COST_AND_FIT` plus every request that proposes a test |
| Inspect media | 49 requests wording; 236 cases contain a video |
| Cite sources | all |

Complexity distribution: edge flags per case have min 1, median 5 and max 13 (distribution in `raw/archetypes.txt`). Sentences per question: 2 to 14, median 4. Chars per question: median 325.

## 6. What the sample set does not teach

The 37 samples are disjoint from the scored cases. They reproduce with one greedy rule, but they lack six scored clause families (min evidence, reference extract, shared cap, block projection, audited floor, peer idea). A planner tuned only on the samples will pass them and still be untested on those families. The later harness needs its own checks for them (see `dataset_analysis.md`, section 9).
