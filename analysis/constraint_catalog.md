# Constraint catalog: legality, precedence and allocation

Evidence: `analysis_scripts/03_case_structure.py`, `10_allocation_rule_probe.py`, `12_edge_case_scan.py`, `13_planner_sensitivity.py`, `22_sample_invariants.py`, plus `dump_compact.py` on `case_43, case_49, case_54, case_62, case_82, case_249, case_429`.
Sources of authority, in order: `problem_statement.md` and `AGENTS.md` (explicit), `output_json.md` and `SUBMISSION.md` (format), the 37 worked plans (conventions), data text (`ad_limits.reason`, request text).

## 1. Constraint layers and their precedence

A plan is legal only if it satisfies every layer. A lower layer never relaxes a higher one.

| # | Layer | Source field | Rule | Authority |
| ---: | --- | --- | --- | --- |
| 1 | Evidence cutoff | `as_of` | Use only rows with `reported_on <= as_of`. For limits also `effective_on <= as_of`. | `AGENTS.md`: "Use `as_of` as the cutoff for historical evidence." |
| 2 | Budget | `budget_usd` | `sum(allocations) <= budget_usd`. `unallocated = budget - sum(allocations)` (rollout only; test cost excluded). Budget 0 means no allocation (`case_34`). | problem statement; 37/37 worked plans reconcile exactly. |
| 3 | Eligibility | `case_scopes.eligible` | Fund only scopes with `eligible = 1`. A client can have several scopes with the same city. | worked plans: 0 allocations in ineligible scopes (57/57). |
| 4 | Scope cap | `case_scopes.max_spend_usd` | Total allocated to a scope is at most its cap. `0` blocks the scope. | worked plans: 57/57 within cap. |
| 5 | Ad-specific limit | `ad_limits` (latest visible version for `(scope, ad)`) | Allocation to that `(scope, ad)` is at most `max_spend_usd`. `0` blocks it. A limit may also be stated in request text (shared caps). | problem statement files table; `case_01`, `case_35`, `case_636`. |
| 6 | Secondary limit | request `secondary_metric / operator / limit` | Fund only cells whose secondary is `confirmed` and passes. Pending or unavailable is not a pass. Equality passes. | problem statement: "a limit on a second metric they want to protect"; `case_01`, `case_04`, `case_19`. |
| 7 | Minimum evidence | request text | "Require at least N confirmed outcomes before funding an unproven option." Cell needs `confirmed count >= N`. | 40 scored requests (`MIN_EVIDENCE_COMMIT_LAST`). |
| 8 | Indivisible blocks | `ad_limits.reason` + request text | Book at most one complete block at its signed amount; no partial blocks; the signed quote supersedes the provisional one. | 10 scored requests (+6 net-value block requests). |
| 9 | Creative / placement compliance | `ad_limits.reason`, video segments, media | A funded ad must satisfy the placement condition that is in force at `as_of` (played window, required element, crop, no other-market artwork). | 30 video-slot cases, 3 render-restriction cases, `case_17`. |
| 10 | Objective ranking | request `objective` | Among legal cells, prefer lower cost per outcome, or higher confirmed outcomes, or higher net value. | problem statement; reproduces 37/37 worked allocations. |
| 11 | Fulfilment / stock limits | `ad_limits.remaining_capacity`, "cannot be transferred" | A zero local capacity cannot move to another scope. | 17 scored cases with `remaining_capacity = 0`. |
| 12 | Test affordability and timing | request + `ad_limits.reason` | Cost and result date of a proposed test are reported on the comparison. They never change `unallocated_budget_usd`. | problem statement: "`unallocated_budget_usd` is calculated from the rollout allocations alone." |

Precedence in conflict: layers 1 to 9 are hard filters; layer 10 only orders what survives. When a lower-numbered layer removes everything, abstain (allocation `[]`, `unallocated = budget`). `case_429` is the observed example: the request's secondary floor (`>= 94`) fails on both eligible ads (93/100 and 92/100), so the whole $140 stays unallocated.

## 2. Allocation rule reproduced from the worked plans

A single greedy procedure reproduces **37/37** sample allocations exactly (`10_allocation_rule_probe.py`):

1. Keep cells `(scope, ad)` that are in an eligible scope, have a confirmed outcome count `> 0`, and have a confirmed secondary that meets the limit.
2. Rank by the objective (`cost_per_outcome` ascending, `max_confirmed_outcomes` descending). Ranking `net_value` by net value per dollar also reproduced both sample net-value cases.
3. Walk the ranking. Give each cell `min(remaining budget, remaining scope cap, ad-specific limit)`. Reduce the budget and the scope cap by what was given. A scope can fund a second ad after the first reaches its ad limit (`case_26`: "uses the Florida ad cap once, fills the best California slot, then identifies the remaining Florida delivery").
4. Whatever is left is unallocated. A cap that binds leaves money unallocated even when budget remains (`case_03`: 73 of 185 allocated).

This procedure is a hypothesis fitted to 37 plans with simple structure. It is **not** proven for the scored set. The scored set adds shared caps, null caps, blocks, minimum-evidence clauses and restatements (sections 3 and 4).

Sensitivity on the 438 scored cases that use `cost_per_outcome` or `max_confirmed_outcomes` and no block or contribution recipe (`13_planner_sensitivity.py`). Outcome of the baseline: 325 spend the full budget, 112 leave part unallocated, 1 allocates nothing (`case_429`).

| Perturbation (a typical mistake) | Cases whose allocation changes |
| --- | ---: |
| Ignore scope eligibility | 306 |
| Ignore ad-specific limits | 108 |
| Take the latest limit version regardless of `effective_on` | 70 |
| Ignore the secondary limit | 73 |
| Use snapshots after `as_of` | 33 |
| Treat pending secondary as a pass | 10 |
| Treat an eligible scope with NULL cap as 0 | 61 |
| Ignore the minimum-evidence clause | 0 |

The minimum-evidence clause never changes the allocation in this baseline, so in the scored data it acts as a guard. Keep it in the plan logic and in the evaluator; do not count on it for score.

## 3. Cap semantics and ambiguities

### 3.1 Scope cap (`case_scopes.max_spend_usd`)

Scored client scopes (1,066): eligible with a positive cap 558; eligible with cap 0 (20); eligible with NULL cap (80, in 73 cases); ineligible (408, always NULL cap).
Caps are whole dollars. Of the 558 positive caps, 404 are at least the request budget and 154 are below it.
Ineligibility cannot be derived from scope attributes. For 408 ineligible scopes compared with the nearest eligible sibling in the same case: 169 differ in region and OS, 65 in region only, 24 in device and OS, and **46 differ in no recorded attribute**. Read the `eligible` flag; do not infer it.

### 3.2 Eligible scope with NULL cap

80 scopes. 62 of them have a visible `ad_limits` row that acts as the cap. **18 have neither a scope cap nor a visible ad limit.** `Unresolved`: the files do not say whether "no cap recorded" means unlimited up to budget or not bookable. Treating NULL as 0 changes 61 allocations, so the choice matters. See `dataset_analysis.md`, human decision H-1.

### 3.3 Ad-specific limits (`ad_limits`)

- Keyed by `(scope_id, ad_id)`. Versions per key: 1 (230 keys), 2 (20), 3 (174).
- The version in force is the one with the latest `effective_on <= as_of` and `reported_on <= as_of`. `effective_on == reported_on` in 724 rows. In 68 rows `effective_on > reported_on` (announced, not in force). 116 rows are both reported and effective after `as_of`.
- Version families seen in `reason`:

| Family (rows / cases) | Meaning |
| --- | --- |
| `Earlier provisional allocation limit` / `Current signed spend clearance` / `Next allocation window` (102 rows, 68 cases) | Superseded, current, and future cap. The future row is not usable. |
| `Provisional allocation before review of X` / `Updated operations approval ... cannot be transferred` / `Next release for X` (34 cases) | Provisional cap, then an updated approval, then a future release. In 17 of the 34 trios the updated row sets `max_spend_usd=0` and `remaining_capacity=0`; in the other 17 it sets a positive cap (125, 155, 130 and others) and `remaining_capacity` is NULL. Use the updated row if it is effective at `as_of`; the next release is future. Example with a zero cap (`case_62`, as_of 2026-10-07: provisional 125 effective 10-01; current 0 effective 10-06; next release 125 effective 10-11, reported 10-07). |
| `Earlier provisional booking quote` / `Signed indivisible booking ... $N total` (10 cases) | Indivisible block. The signed quote replaces the provisional one (`case_54`: provisional 156, signed 150). |
| `Placement approval for this variant and segment`, `Current approved ceiling for this delivery line`, `Provisional clearance before the placement review` | Ordinary per-ad ceiling (128 + 20 cases). |
| `Approved local backup capacity` | A positive cap on a second ad (`case_62`: ad_136 in scope_675, 62). |
| Test terms: media per arm, setup fee, required recipients, assignable per day, review days, start slot (6 cases) | Used for test cost and date (section 5). |
| Video slot: `Preliminary slot spec superseded ...`, `Signed trafficking handoff ...`, `Next booking proposal ...` (30 cases, 3 rows per ad) | The signed handoff (effective before `as_of`) is in force; the preliminary spec is superseded; the next proposal is future. |
| Finance terms: `Signed account finance terms for this full $N booking. Contribution is $X per qualifying order ...` and `Next-cycle finance revision ... Not approved for the current booking` (10 cases) | Contribution per outcome for net value. The next-cycle value must not be used. |
| `The creative names the other market's parlour.` (cap 0) | Creative compliance block. |

`remaining_capacity` is non-NULL in 18 limit rows: 0 in 17 (all in `Updated operations approval` rows) and 12 in one sample row (`case_01`, `max_spend_usd=55`). Its unit is not documented (see `dataset_analysis.md`, ambiguity A-3).

### 3.4 Limits written only in request text

`SHARED_CAP_ROLLOUT` (18 cases): "The shared cap covers ad_135 and ad_136 together. The shared cap published and effective on 2026-09-29 was $133. The shared cap published and effective on 2026-10-05 is $110." The database has only per-ad limits (`case_82`: 72 and 53, sum 125). The binding total is 110: the version with the latest publication date `<= as_of`. A plan that sums the per-ad limits breaks the shared cap.
Contribution terms ("signed contribution ... effective on 2026-12-15 are $22 ... and $N") also live in text (`case_36`: "$22 per qualifying unit for ad_09 and $25 for ad_11", effective 2026-12-15).

### 3.5 Indivisible blocks

16 requests (10 `INDIVISIBLE_BLOCK_PROJECTION` with `max_confirmed_outcomes`, 6 `NET_VALUE_PRODUCT_BLOCK`) plus 10 `NET_VALUE_RESERVATION_ALTERNATIVES`.
Recipe in the request text, `max_confirmed_outcomes` blocks (`case_54`): "Book at most one complete block at its signed amount. No partial blocks. For each block, divide its quoted budget by the historical spend on that ad and multiply by the qualifying outcomes from that same delivery. Round the projected count down to a whole outcome. Use the settled historical secondary rate to check eligibility."
Recipe for `net_value` reservations: "The reservations are full-budget alternatives. ... Use at most one and leave the budget unallocated if neither offers positive net value."
The block price is the signed `ad_limits` amount, not the scope cap (`case_54`: ad_41 signed 150, ad_42 signed 71, budget 160). The restated (latest visible) outcome count feeds the projection: with the superseded 228 outcomes instead of 108, the ad_41 projection would be 23 instead of 11.

## 4. Other interacting constraints

| Topic | Verified fact |
| --- | --- |
| Audience / language / device | Scopes carry `audience`, `language`, `device`, `os`, `age_band`. Ineligible siblings differ mostly by region and OS (320 and 264 of 408). Scope languages: `en-US` 824, `en-IN` 115, `en-GB` 102, `en-CA` 16, `mr-IN` 3, `te-IN` 2, `es-US` 2, `en` 2. 58 ads have non-ASCII characters in their text fields (accents and dashes included; script check not done). A language A/B needs both the copy language and the audience locale. |
| Placement compatibility | 236 scored cases have a video ad. 633 video deliveries have no segment metrics. The played window can be shorter than the video (`delivery_1978`: 400 to 4400 ms of a 53.94 s video). |
| Peer ads | 14 peer ads, 45 peer deliveries, no scope eligibility. They are never fundable. Their outcome event is the peer's own definition. |
| Min evidence vs. pending | A pending outcome cannot satisfy a minimum count. |
| Exhausted or unavailable money | Budget 0 occurs once (`case_34`). Zero scope caps occur in 20 scored eligible scopes. |
| Ties | 31 scored cases have two eligible passing cells with equal cost per outcome. Break ties with a documented rule (`case_61`: equal cost, different creative requirement). |

## 5. Test cost, timing and feasibility

Prices and slots sit in `ad_limits.reason` of the signed placement clearance. The request asks for the date question (`case_50`: "decide whether both arms can report by January 31"). Example `case_50`, ad_01, scope_287: "The separate New York test slot is January 28. The agreed media floor is $22 for each arm and the experiment readout setup is $6 once. Each arm must book 15 distinct eligible recipients, with 34 available per arm in total and 18 assigned per arm per day. Allow two days after delivery for fulfillment and eligibility reports. Compute the result date by adding full delivery days and then full review days to the start date. The start date is day zero." Example `case_138` (deadline December 13 in the request): "London talent clearance for the new overlay begins 2026-12-10 ... Media is $23 per arm with no setup charge. The slot takes 19 unique eligible people per arm, with 24 available per arm and room to assign 21 per arm each day. Allow two days after delivery for the claims review." Hand computation: `case_50` gives ceil(15/18) = 1 delivery day + 2 review days, so January 28 + 3 = January 31 (fits the deadline); `case_138` gives ceil(19/21) = 1 + 2, so 2026-12-10 + 3 = 2026-12-13 (fits). Treat these as unscored hand checks.

Computation implied by the text (not yet tested against a gold answer):
- `estimated_cost_usd = 2 x media_per_arm + setup_fee`.
- `available_for_test_usd = budget - sum(rollout allocations)`. `fits_budget = estimated_cost <= available_for_test`.
- Delivery days `= ceil(required recipients per arm / assignable per day)`; also check that the available recipients cover the requirement.
- `result_date = start_date + delivery_days + review_days`. `fits_deadline = result_date <= stated deadline`. Include `fits_deadline` only when the request gives a deadline.
- Worked examples: `case_636` rollout 90, left 60, test 50, fits with 10 to spare; `case_637` rollout 120, left 30, test 50, short by 20 (the plan defers the test).
- Test price terms: 10 limit rows in 6 cases by the strict category count; a looser text match finds 22 rows in 8 scopes. 15 scored requests mention a per-arm, setup or settle-by wording.
- The brief carries a `Testing allowance` (30 briefs, 220 to 420 USD) and a decision deadline "within N days of the reporting cutoff". The statement tells the plan to compare test cost with the budget left after rollout, not with the allowance. How to treat the allowance is an open decision (H-4).

## 6. Conditions for full, partial and no allocation

| Outcome | Observed cause (scored, 438 simple cases) |
| --- | --- |
| Full allocation (325) | Passing cells exist and the caps and limits together cover the budget. |
| Partial allocation (112) | Caps or ad limits below the budget (54 cases with scope caps below budget), only one passing ad, secondary failures, zero-cap versions, pending evidence. |
| No allocation (1) | No eligible cell passes the secondary limit (`case_429`). |
| Block cases | All or nothing: one full signed block or zero. |
| Zero budget | Allocation `[]`, unallocated 0 (`case_34`, creative and test advice only). |

Justified abstention requires a stated reason in the rationale and, where evidence is pending, the `settles_on` date and what would change the plan.
