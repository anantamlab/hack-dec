# Metric catalog

Evidence: `analysis_scripts/09_reconstruct_samples.py` (metrics rebuilt from raw tables and compared with `sample_output.csv`),
`21_funnel_stats.py`, `11_snapshot_patterns.py`, `22_sample_invariants.py`.
Reconstruction result on the 37 worked plans: **270/270 secondary values, limit checks and statuses match; 254/254 non-`net_value` primary values match; 16/16 `net_value` primaries match the formula in section 3.**

## 1. Funnel (from first interaction to qualifying outcome)

| Stage | Source column / event | Notes (measured) |
| --- | --- | --- |
| Impressions | `delivery_report.impressions` | 2,903 to about 497,000 per delivery, median 35,170. Never 0. |
| Clicks | `delivery_report.clicks` | CTR median 2.89%, p10 1.72%, p90 4.81%. `clicks <= impressions` always. |
| Interactions | `delivery_report.interactions` | Superset of clicks: includes reactions. `interactions/clicks` median 1.24 (min 1.03). **Not the same as clicks.** |
| Video starts | `delivery_report.video_starts` | Non-NULL only for video ads (903 rows). NULL for all 1,252 non-video deliveries. Median 22.6% of impressions. |
| Spend | `delivery_report.spend_usd` | 36.00 to 4,187.54. Never 0. CPC median $0.43. |
| Funnel event | `outcome_reports` with `stage='funnel'` (41 event names, e.g. `attributed_new_install`, `featured_units_ordered`, `outbound_click`, `engagement_interaction`) | Intermediate step. Often the denominator of the secondary metric (1,250 of 2,116 settled secondary rows use a funnel count as denominator). |
| Qualifying outcome | `outcome_reports` with `stage='outcome'`, `event == request.success_event` | Median 27.8% of the funnel count (p10 11%, p90 62%). Every request's `success_event` exists in its case. |
| Secondary metric | `secondary_reports.metric == request.secondary_metric` | Count `numerator / denominator`, `window_days`. 863 of 2,116 settled rows use a reviewed cohort that matches no funnel or outcome count. |

The funnel ends at the outcome row. A funnel count such as `starter_project_created` or `outbound_click` is **not** the qualifying outcome and must not be priced as one. Several requests exist to test this ("installs versus first orders", "form submissions versus downloads", "order starts versus delivered orders").

## 2. Formulas, units and optimization direction

| Metric | Formula | Unit / rounding seen in worked plans | Better when |
| --- | --- | --- | --- |
| `cost_per_outcome` | `sum(spend_usd) / sum(outcome count)` over the same deliveries | USD, 2 decimals (`4.77`). Undefined if the count is 0 or pending. | lower |
| `max_confirmed_outcomes` | `sum(outcome count)`. The plan reports `name=max_confirmed_outcomes`, `unit=count` | integer | higher |
| `net_value` | `outcomes x unit_value - spend` (observed). With incentive: `outcomes x (unit_value - incentive) - spend` | USD, whole dollars | higher |
| Secondary rate | `100 x numerator / denominator` | percent, 2 decimals (`3.33`) | direction set by `secondary_operator` |
| Limit check | `rate <= limit` for `<=`, `rate >= limit` for `>=`. **Equality passes both operators.** | `meets_limit` true / false / null | – |
| Claims (or outcomes) per $100 | `100 x outcomes / spend` | 2 decimals (`41.51`, `28.57`) | higher |
| Share reaching a later step | `outcome count / funnel count` (e.g. delivered / order starts) | percent | higher |
| Attendance rate | `100 - no_show_rate` | percent | higher |
| Cushion / gap to limit | `limit - rate` for `<=`, `rate - limit` for `>=` | percentage points | – |
| Stress test of a limit | `(numerator + k) / denominator` with the cohort size held fixed (`k=1` or `2`); the "largest tolerable count" is `floor(limit/100 x denominator)` for `<=` | percent / integer | – |
| CTA clicks per 100 playbacks | `100 x cta_clicks / playbacks_at_start` of the segment | 2 decimals (`5.28`, `0.71`) | higher |
| Segment retention | `playbacks_at_end / playbacks_at_start` | ratio | higher |
| Block projection (request recipe) | `floor(signed_block_price / historical_spend x historical_outcomes)` | whole outcomes | – |
| Net value of a block (request recipe) | `projected x (contribution - incentive) - block_price` | USD | higher |
| Test cost | `2 x media_per_arm + one_time_setup` | USD | – |

Verified on the worked plans: `case_05` claims per $100 (`22/53x100=41.51`, `22/77x100=28.57`); `case_08` second return `2/16=12.50%` against 9%; `case_28` second substitution `2/21=9.52%` against 9%; `case_03` "largest tolerable late orders" `floor(0.06 x 24)=1`; `case_12` and `case_27` net value `19 x 26 - 58 = 436` and `19 x 42 - 71 = 727`.

Unit values for `net_value` requests: `outcome_value_usd` is filled in 36 of 52 net-value requests (26.0 or 42.0). The other 16 state the value only in the question text or in `ad_limits.reason` ("Contribution is $9.20 per qualifying order ... before the per-order incentive"). `incentive_cost_usd` is filled in 10 requests.

## 3. Statuses (output contract) and how the data signals each

| Status | Data signal at `as_of` (verified) |
| --- | --- |
| `confirmed` | Latest visible snapshot (`reported_on <= as_of`) has a non-NULL `count` / `numerator`. |
| `pending` | Latest visible snapshot has NULL `count` / `numerator` and a `settles_on` date. 31 scored cases have a pending outcome; 12 scored and 31 sample cases have a pending secondary. `settles_on > as_of` for 32 outcome rows and 12 (scored) + 65 (sample) secondary rows. |
| `unavailable` | No visible row for that event/metric (42 scored cases miss the outcome row on a delivery; 52 scored cases miss a secondary row), or the denominator is 0 (never observed in the data, allowed by the schema). |
| `partial_window` | Not signalled by `window_days`: `window_days` is constant inside every (case, metric) group (0 mixed groups). The signal is text: funnel definitions "Engaged sessions. The final day is a partial export." (19 rows, 19 cases) and "Session denominator for this dashboard. The final day is incomplete." (19 rows, 19 cases). Client reporting windows are 7 days (99 rows); peer windows are 7 days (9 rows) or 14 days (8 rows). |
| `projected` | Value that comes from a forecast, for example the block projection recipe or a "what if one more failure" rate. |

Contract for nulls (from `README.md` and `output_json.md`): use `null` for a pending or undefined value, `0` for a measured zero. Measured zero outcomes exist (40 rows with `count=0`, 10 scored cases where a visible confirmed count is 0). Measured zero numerators exist (95 rows). Pending counts are NULL (62 outcome rows, 77 secondary rows).

## 4. Snapshots, supersession and temporal rules

Rows are append-only snapshots keyed by `(delivery, event|metric, reported_on)`. Verified patterns (scored cases):

| Pattern (V = visible, F = future; P = pending, S = settled) | Series | Correct reading at `as_of` |
| --- | ---: | --- |
| `VS` single settled row | 3,093 | use it |
| `VP + VS` pending then settled by cutoff | 30 | use the settled row |
| `VP + FS` pending now, settled after cutoff | 32 | **pending**. The later number is leakage. |
| `VS + VS` restated lower (e.g. 216 then 96) | 82 | use the **latest visible** row. Do not take the max or the sum. Definitions read "Signed review replacing the cumulative snapshot" (44 rows in 44 cases). |
| `VS + FS` restated after cutoff | 21 | use the earlier visible row |
| 3-row mixes | 2 | latest visible by `reported_on`, not by `report_id` |

Secondary snapshots follow the same shapes (sample: 60 `VP+FS` pairs; scored: 9 `VP+FS`, 4 restatements, 1 `VS+VP+FS`).

Rules that follow from the data and the problem statement:
1. A fact is usable only if `reported_on <= as_of`. For `ad_limits` it must also have `effective_on <= as_of` (68 scored limit rows have `effective_on > as_of` while `reported_on <= as_of`: announced, not yet in force).
2. The latest visible snapshot wins. Order by `reported_on`; break ties by the larger `report_id` only as a last resort, and document the tie. `report_id` order is not chronological.
3. Report pending as `null` with status `pending`, never as 0.
4. `delivery_date` is always `<= as_of`. Deliveries older than 180 days exist in 47 scored cases (dated 2025): they are historical evidence, not "current" evidence.
5. A peer delivery's reporting window may differ from the client's (14 days against 7). See the peer benchmark entries in `edge_cases.md`.

## 5. Aggregation and pooling

| Case | Rule supported by the data |
| --- | --- |
| Same ad, same scope, several deliveries (10 `(scope,ad)` pairs) | Pool by summing spend and counts. Allowed only if the deliveries share event, definition, window and have settled rows. Sum numerators and denominators; never average the rates. |
| Same ad across several scopes | Report per scope. Pool only when the request asks for one figure across markets (e.g. "one cost-per-download figure for the ad you would renew across the US and Canada"), and then pool the approved scopes only. |
| A/B arm made of 2 deliveries (14 scored comparisons; 8 of them carry the "second treatment batch" roster text, e.g. `ab-test_412`) | Pool the arm: sum spend and outcomes. The audit text says assignment rosters are disjoint and spend per arm is equal. |
| City or region name as the grouping key | Wrong. Same city appears as an eligible mobile scope and as an ineligible desktop/web scope (`case_49`: Parbhani mobile vs desktop). Group by `scope_id`. |
| Mean of per-delivery rates | Wrong when denominators differ (secondary denominators range 6 to 2,227, median 309). |
| Eligible and ineligible scopes together | Wrong. 306 of 438 simple scored cases change their answer if eligibility is ignored. |

Unequal sample sizes: 26 of 96 scored comparisons have arm impressions that differ by more than 5% (spend is equal in all). Small reviewed cohorts exist (denominator below 20 in 2 scored and 28 sample cases). One extra failure moves such a rate by 5 points or more.

## 6. Rounding and equality

- Values in the worked plans are rounded to 2 decimals. Decide pass or fail on the exact fraction (integer cross-multiplication: `100 x numerator` against `limit x denominator`), not on the rounded value.
- Exact equality with the limit occurs in 26 cases (22 scored, 4 sample); it passes for both `<=` and `>=`.
- Rounding to a whole number flips the verdict in 6 cells, e.g. `6.25%` against a `6%` limit rounds to 6 and would wrongly pass.
