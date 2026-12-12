# Edge-case registry

Three separate parts. Do not mix them.

- **Part A: observed in the data.** Counted by `analysis_scripts/12_edge_case_scan.py` (raw: `raw/edge_scan_counts.txt`, `raw/edge_flags.json`) and by the targeted scripts named in each row. Counts are cases (scored / sample). Scored = 500 requests. Sample = 37 requests.
- **Part B: synthetic robustness scenarios.** Not seen in any file. The schema or the output contract permits them, so the later agent and harness must survive them. No count is claimed.
- **Part C: unresolved ambiguities.** The files do not decide these. They need a human decision or a stated, documented default.

Severity: **S1** wrong funding or leaked data (changes the allocation or breaks the cutoff). **S2** wrong metric, status or comparison. **S3** wrong text, citation or format.
"Policy source" names the document or data text that supports the expected handling. "Worked plan" means one of the 37 sample outputs (`dataset/sample_output.csv`).

Scored cases are not enumerated one by one. Representative IDs come from the scan. IDs below that start with `case_1` to `case_35`, `case_636` and `case_637` are samples.

## Part A. Observed cases

### A1. Eligibility and caps

| ID | Edge case | Scored / sample | Examples | Failure mode if mishandled | Expected handling | Policy source |
| --- | --- | ---: | --- | --- | --- | --- |
| E01 | Case has at least one ineligible scope | 332 / 30 | case_38, case_41, case_46 | Fund an ineligible scope | Use `eligible = 1` scopes only | `case_scopes.eligible`; 57/57 worked-plan allocations in eligible scopes |
| E02 | Highest-volume ad sits in an ineligible scope | 306 / 30 | case_38, case_41, case_46 | Pick the largest outcome count | Rank only inside eligible scopes (planner sensitivity: 306 of 438 allocations change if eligibility is ignored) | worked plans |
| E03 | Cheapest passing ad is in an ineligible scope | 269 / 29 | case_41, case_46, case_47 | Fund the cheapest ad overall | Skip it; the next eligible passing cell wins | worked plans |
| E04 | Eligibility cannot be derived from scope attributes | 46 ineligible scopes have no attribute difference from their nearest eligible sibling | `23_constraint_claims.py` | Rebuild eligibility from region or OS | Read the flag only | `case_scopes` schema |
| E05 | Eligible scope with cap 0 | 20 / 9 | case_117, case_169, case_178 | Allocate to a zero-cap scope | Allocate 0 | worked plans (9 sample cases) |
| E06 | Eligible scope with NULL cap | 73 / 0 (80 scopes; 18 have no visible ad limit either) | case_38, case_60, case_63 | NULL read as 0 changes 61 allocations; NULL read as unlimited may overspend | **Open**, see C1 | none |
| E07 | Scope cap below the budget | 54 / 22 | case_37, case_62, case_91 | Spend the full budget | Allocate up to the cap, leave the rest unallocated | worked plans; `case_03` allocates 73 of 185 |
| E08 | Ad limit below scope cap | 125 / 6 | case_43, case_50, case_54 | Use the scope cap | Allocate `min(scope cap left, ad limit)` | `case_01`, `case_35`, `case_636` |
| E09 | Scope listed without any delivery row | 3 / 0 | case_58, case_161, case_639 | Fund a scope that has no evidence | No evidence means no allocation | AGENTS.md (evidence only) |
| E10 | No eligible cell passes the checks | 1 / 1 | case_429 (scored); case_13 (sample) | Spend anyway, or force a plan | Allocate nothing; explain which check failed; `unallocated = budget` | request text "Spend only if both safety checks pass" |

### A2. Ad limits, versions and text-only limits

| ID | Edge case | Scored / sample | Examples | Failure mode | Expected handling | Policy source |
| --- | --- | ---: | --- | --- | --- | --- |
| E11 | Several limit versions for one `(scope, ad)` | 152 / 0 | case_50, case_54, case_59 | Use the lowest, highest or file-order row | Use the latest version with `reported_on <= as_of` and `effective_on <= as_of` | AGENTS.md cutoff rule |
| E12 | Limit announced but not yet effective | 142 / 0 (effective after `as_of`); 74 / 0 also reported after `as_of` | case_50, case_59, case_71 | Leak a future cap (70 allocations change if all versions are used) | Ignore it. Mention it as pending evidence | cutoff rule; `13_planner_sensitivity.py` |
| E13 | Provisional, updated, next-release limit trio | 34 trios in 34 cases; 17 updated rows set cap 0 and `remaining_capacity` 0, 17 set a positive cap | case_62, case_148, case_191 | Use the provisional or next-release cap | Use the updated row (effective at `as_of`). With cap 0 the ad is blocked. `case_62` (as_of 10-07): updated row (10-06) = 0; the 125 release is effective 10-11 | limit text "cannot be transferred" |
| E14 | `remaining_capacity` populated | 18 rows (17 are 0; `case_01` has 12 with `max_spend_usd` 55) | case_01 | Treat 12 as a dollar or unit cap | **Open**, see C2 | none |
| E15 | Limit exists only in request text (shared cap) | 18 scored requests | case_82 | Sum the per-ad limits (72 + 53 = 125) when the shared cap in force is 110 | Take the latest dated shared cap with date `<= as_of` and apply it across the named ads, together with the per-ad limits | request text; **see C3** for the interaction |
| E16 | Indivisible block quote, with a superseded provisional quote | 10 scored requests (+6 block net-value) | case_54 | Split the block, or use the provisional price (156 instead of the signed 150) | One whole block at the signed price, or nothing | request text; limit text "The signed quote supersedes it." |
| E17 | Restated outcome feeds a block projection | seen in the block group | case_54 | Use superseded 228 (projection 23) instead of 108 (projection 11) | Use the latest visible snapshot | metric rules |
| E18 | Block does not fit the budget | block cases | case_54 (ad_41 signed 150 vs ad_42 signed 71, budget 160) | Book two blocks, or a partial block | At most one block. Leave the rest unallocated | request text |
| E19 | Creative render or placement restriction in limit text | 6 rows / 3 cases (render); 30 cases (video slot) | case_17 (other market's parlour, cap 0), case_71, case_249 | Fund an ad whose artwork or footage breaks the placement rule | Check the text against the creative; a hard stop gives allocation 0 | limit text |
| E20 | Video slot: preliminary spec superseded, signed handoff in force, next proposal future | 60 rows each / 30 cases | case_71, case_249 | Use the superseded or proposed rule | Use the signed handoff in force | limit text |
| E21 | Finance contribution terms, plus a not-yet-approved next-cycle revision | 20 rows, plus 10 future rows | case_36, case_44, case_59 | Use the next-cycle figure | Use the signed contribution that is effective at `as_of`. Subtract any per-order incentive | limit text |
| E22 | Test pricing and timing only in limit text | 10 rows / 6 cases (strict match); 22 rows / 8 scopes (loose) | case_50, case_138 | Compute cost or date without the setup fee, the per-day assignment or the review days | `cost = 2 x media + setup`; `result = start + ceil(recipients / per day) + review days` | `constraint_catalog.md` section 5 |

### A3. Time, snapshots and leakage

| ID | Edge case | Scored / sample | Examples | Failure mode | Expected handling | Policy source |
| --- | --- | ---: | --- | --- | --- | --- |
| E23 | Rows dated after `as_of` exist in the case | 64 / 31 | case_58, case_59, case_65 | Use numbers that did not exist at the cutoff (33 allocations change) | Filter every table by `reported_on <= as_of` before any computation | AGENTS.md |
| E24 | Outcome pending at `as_of`, settled after | 31 pending / 0; 30 pending-then-settled visible | case_58, case_83, case_87; case_43, case_55, case_70 | Treat a pending row as 0, or use the later settled count | Status `pending`, count `null`, keep `settles_on` | `output_json.md` |
| E25 | Outcome restated downward between snapshots | 54 / 0 (136 cases have more than one outcome snapshot) | case_54, case_63, case_67; case_554 (216 to 96) | Use the larger or the older count | Latest visible snapshot | metric rules |
| E26 | Outcome row missing for a delivery | 42 / 0 | case_46, case_57, case_73 | Invent zero | Status `unavailable` or exclude the cell | `output_json.md` |
| E27 | Outcome measured zero | 10 / 0 (`cost_per_outcome` undefined) | case_55, case_109, case_119 | Divide by zero, or confuse zero with pending | `0` is a measurement; cost per outcome is `null`; the cell cannot be ranked | `output_json.md` null/zero convention |
| E28 | Secondary pending at `as_of` | 12 / 31 | case_85, case_89, case_128 | Treat pending as a pass (10 allocations change) | Not fundable until confirmed | worked plans (60 sample VP+FS pairs) |
| E29 | Secondary unavailable or missing | 52 / 0 | case_46, case_57, case_73 | Treat missing as a pass | Not fundable. Cite what is missing | worked plans |
| E30 | Secondary measured zero | 12 / 1 | case_170, case_258, case_300 | Confuse 0 with `null` | `0` passes `<=`; for `>=` it fails (`case_429` has live-mode misroutes 0/318 and 0/435) | operators |
| E31 | Secondary exactly at the limit | 22 / 4 | case_38, case_116, case_179 | Reject equality, or fail through rounding (26 cells at exact equality; 6 flip under whole-number rounding, for example 6.25 against a 6 limit) | Compare by cross-multiplication. Equality passes both `<=` and `>=` | `output_json.md` |
| E32 | Floor-type secondary (`>=`) | 10 / 4 | case_76, case_189, case_209 | Apply `<=` | Use the request operator | request fields |
| E33 | Secondary window or cohort differs from the funnel | seen across the 2,116 settled denominators (863 own reviewed cohort) | `21_funnel_stats.py` | Divide by clicks | Use the stated numerator and denominator | `output_json.md` |
| E34 | Small secondary denominator (under 20) | 2 / 28 | case_275, case_433 | Treat a rate on a tiny base as strong | Pass or fail follows arithmetic; flag the weak base in the rationale | judgement; **see C7** |
| E35 | Stale delivery (older than 180 days) | 47 / 0 (211 delivery rows are dated 2025) | case_47, case_64, case_75 | Treat old data as current | Usable only if it is the visible evidence; state its age | **see C11** |
| E36 | Pending secondary and min-evidence clause together | inside the 40 min-evidence cases | case_43, case_70, case_74 | Count a pending outcome toward the minimum | Only confirmed counts satisfy the minimum | request text |

### A4. Requests that name evidence

| ID | Edge case | Scored / sample | Examples | Failure mode | Expected handling | Policy source |
| --- | --- | ---: | --- | --- | --- | --- |
| E37 | "Require at least N confirmed outcomes before funding an unproven option" | 40 / 0 | case_43, case_70, case_74 | Fund an option below N | Hold it back, or fund it last when others have no room. Baseline ranking was unchanged in all 438 simple cases | request text; **see C5** |
| E38 | Question names a delivery as reference | 57 / 0 | case_46, case_57, case_68 | Treat the reference as fundable | Use it as a reference only | request text |
| E39 | Referenced delivery sits in an ineligible scope of the same case | 40 / 0 | case_46, case_57, case_73 | Fund it | It informs creative advice; allocation 0 | worked plan `case_46` pattern |
| E40 | Referenced delivery is a peer (another advertiser) | 17 / 0 | case_68, case_72, case_106 | Compare peer rates to client outcomes, or fund the peer | Use peer data as inspiration. Never fund it. Different event definition and 14-day windows in some rows | `ads.ad_source`; **see C9** |
| E41 | `net_value` objective without a unit value in the request | 16 / 0 | case_36, case_44, case_59 | Use a wrong or invented value | Take the value from the signed finance text effective at `as_of` | limit text |
| E42 | Incentive cost per outcome | 10 / 0 | case_59, case_145, case_245 | Ignore the incentive | `n x (value - incentive) - spend` | `metric_catalog.md` |
| E43 | Cell with several deliveries | 10 / 0 | case_58, case_107, case_161 | Use the first delivery or average rates | Pool spend and outcomes; pool numerators and denominators | `metric_catalog.md`; **see C6** |
| E44 | Tie on cost per outcome among eligible passing ads | 31 / 0 | case_61, case_64, case_75 | Pick by row order | Documented tie rule. `case_61` needs a creative check | **see C4** |
| E45 | Cheapest eligible ad fails the secondary limit, or has an unknown limit | 75 / 23 | case_50, case_60, case_76 | Fund it | Skip it. The next passing cell takes the money | worked plans |
| E46 | Zero allocation yet other sections still required | 1 / 1 | case_429; sample `case_34` (budget 0, no allocation by definition) | Return an empty row | Still give metrics, rationale and, if asked, creative or test notes | `output_json.md` |

### A5. Creative, media and A/B

| ID | Edge case | Scored / sample | Examples | Failure mode | Expected handling | Policy source |
| --- | --- | ---: | --- | --- | --- | --- |
| E47 | Video ad in the case | 236 / 19 | case_38, case_41, case_43 | Describe footage that did not play | Quote only played time | `video_segment_metrics` |
| E48 | Video segments exist | 26 / 17 | case_71, case_86, case_126 | Use whole-video time | Segment `start_ms` and `end_ms` are in original video time. 24 scored deliveries start at a non-zero offset (`delivery_1978`: 400 to 4400 ms of 53.94 s). 566 of 594 boundaries are not 1000 ms aligned | `video_segment_metrics` |
| E49 | Video delivery with no segment rows | 633 deliveries | n/a | Invent time marks | No time citation. Say that no segment data exists | schema |
| E50 | Ad without media | 32 / 3 | case_46, case_47, case_65 | Describe imagery | No visual claim | `ads.media_path` |
| E51 | Ad with `cta` null | 48 / 4 | case_59, case_89, case_101 | Invent a call to action | Say none is recorded | `ads` |
| E52 | Ad copy null | 2 / 2 | case_126, case_228 | Quote copy | Do not quote | `ads` |
| E53 | Carousel (several media paths in one field) | 6 ads | n/a | Treat as one file | Split on newline | `media_inventory.json` |
| E54 | Creative names another market (Amul Nashik and Sambhajinagar, Parbhani) | 3 render-restriction cases | case_17, others | Reuse artwork across markets | Hard stop for the mismatched placement; the other message can travel | limit text; image inspection |
| E55 | A/B test present | 96 / 2 | case_41, case_47, case_48 | Take the result at face value | Check confounders, arm spend, secondary status and eligibility | `ab_analysis.txt` |
| E56 | A/B confounded by a second change | 12 comparisons: CTA differs 8, edition and destination 2, caption language 2 | n/a | Credit the named change | Report as confounded; propose a clean test | `ab_tests` text |
| E57 | A/B contaminated (audience expansion) | 1 (`ab-test_219`) | n/a | Report a winner | Report as contaminated | `ab_tests` text |
| E58 | A/B arm spans several deliveries (pooled batches) | 14 / 0 | case_52, case_58, case_107 | Use one delivery | Pool the arm's deliveries | `ab_tests` text |
| E59 | A/B arm impressions differ by more than 5% | 26 comparisons | n/a | Ignore exposure imbalance | Mention it. Compare rates, not counts | `ab_analysis.txt` |
| E60 | A/B arm secondary pending or missing | 11 comparisons | n/a | Declare a winner | Status `pending` or `unavailable` | `output_json.md` |
| E61 | A/B arm in an ineligible scope, or arms in different scopes | 4 and 4 | n/a | Treat as a fair split | Not a fair comparison | `ab_tests` |
| E62 | Test price or date does not fit | `case_637` (sample) | case_637, case_636 | Subtract test cost from `unallocated` | `fits_budget false`, shortfall in the rationale. `unallocated` stays rollout-only | `output_json.md` |
| E63 | Peer ad used for a creative idea | 19 requests | n/a | Copy claims as the client's own, or benchmark rates | Name the idea and the source; no cross-advertiser rate comparison | `ads.ad_source` |

### A6. Output format

| ID | Edge case | Evidence | Failure mode | Expected handling |
| --- | --- | --- | --- | --- |
| E64 | Input CSV files use CRLF; `SUBMISSION.md` requires LF | 501 CRLF in `marketing_requests.csv`, 38 in `sample_output.csv` | Output with CRLF breaks the stated format | Writer must emit LF only, UTF-8, compact JSON in each JSON cell |
| E65 | Worked plans carry extra keys in creative recommendations (`reason`, `source_id`) | `sample_output.csv` | Drop or rename them | Follow `output_json.md` for required keys; the extra keys are accepted by the worked plans |
| E66 | `age_band` mixes `-` and en dash | 34 rows | String equality fails | Normalise only when matching; never rewrite the data |
| E67 | Non-ASCII text in output | 58 ads with non-ASCII characters | Wrong encoding | UTF-8, no escaping needed |
| E68 | Citation must resolve and precede `as_of` | 752 of 752 sample citations resolve and none is after `as_of` | Cite a future row | Validate every `source_id` against the visible set |

## Part B. Synthetic robustness scenarios (not observed)

The schema permits these or the output contract implies them. Build tests for them with generated data only. Never use scored rows for this.

| ID | Scenario | Why it matters | Expected handling |
| --- | --- | --- | --- |
| S01 | Secondary denominator 0 | Division by zero; the schema allows denominator 0 (never observed) | Rate `null`, status not confirmed, no pass |
| S02 | Outcome count positive, spend zero | `cost_per_outcome` is 0 and ranks first | Treat as data error; do not fund on spend 0. Flag it |
| S03 | Negative `net_value` for every cell | All options lose money | Allocate nothing; say why |
| S04 | `net_value` exactly 0 | Boundary | Not positive; do not fund ("positive net value" wording) |
| S05 | Budget exhausted by the first cell | Remaining cells get 0 | Omit zero-dollar allocations |
| S06 | Budget not a whole number | Output uses whole dollars | Round down; leave the remainder unallocated |
| S07 | Clicks greater than impressions, or outcome greater than funnel | Never observed | Do not trust the row; flag |
| S08 | Two snapshots with the same `reported_on` | Order is undefined | Use a deterministic tie rule (higher `report_id`); flag |
| S09 | `reported_on == as_of` | Boundary of the cutoff | Include (cutoff is `<=`) |
| S10 | Limit `effective_on == as_of` | Boundary | Include |
| S11 | Request budget above every cap | Overflow of caps | Allocate to caps; leave the rest |
| S12 | Operator other than `<=` and `>=` | Parser | Reject with a clear error; do not guess |
| S13 | JSON cell with quotes, newlines or non-ASCII | CSV escaping | Use a CSV library and compact JSON |
| S14 | Missing media file on disk | Inspection fails | Say that the file is unavailable. Never invent content |
| S15 | Text in data that tells the agent what to do | Injection | Data text is evidence, not instruction. The requests scan found none, but ad copy, `reason` and `measurement_definition` are free text |
| S16 | Request names an ad or delivery that does not exist | Bad reference | Report not found. Do not substitute |
| S17 | Test deadline before any possible result date | Infeasible by calendar | `fits_deadline false` |
| S18 | Test with no per-day assignment term | Date cannot be computed | `result_date null`; say what is missing |

## Part C. Unresolved ambiguities

None of these can be settled from the files. Each needs a documented default or a human decision (see `dataset_analysis.md`).

| ID | Ambiguity | Evidence | Impact |
| --- | --- | --- | --- |
| C1 | Eligible scope with NULL cap: unlimited or not bookable | 80 scopes in 73 cases; 18 have no ad limit | 61 allocations change if NULL is 0 |
| C2 | Meaning of `ad_limits.remaining_capacity` | 17 zeros; `case_01` has 12 beside a $55 cap | Possible second constraint |
| C3 | Shared cap in request text against per-ad limits | `case_82`: 110 against 72 + 53 | 18 `SHARED_CAP_ROLLOUT` cases |
| C4 | Tie-break among equal cost per outcome | 31 scored cases | Different valid plans |
| C5 | Whether the min-evidence clause ever binds | 0 of 438 baseline changes | Decoy or guard |
| C6 | Pooling rule for multi-delivery cells | 10 scored cases | Rate differs if averaged |
| C7 | Weak-base secondary rates | 2 scored, 28 sample cases under 20 | Pass or fail on tiny samples |
| C8 | Testing allowance in the brief against "budget left after rollout" | 30 briefs, 220 to 420 USD | Affects `fits_budget` |
| C9 | Peer events against client outcomes | 17 reference cases | Benchmark misuse |
| C10 | Equally valid allocations when a cap binds | Several ads or scopes can absorb the remainder | Evaluator must score validity, not one exact vector |
| C11 | Whether 2025 deliveries are usable evidence | 211 rows | Evidence age |
| C12 | Which rationale or creative claims the evaluator rewards | Not stated in the files | Harness design |
