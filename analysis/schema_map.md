# Schema map and verified joins

All counts come from read-only queries (`analysis_scripts/00_schema_dump.py`, `02_joins.py`, `03_case_structure.py`, `15_media_inventory.py`).
Raw output: `analysis/raw/schema_dump.txt`, `analysis/raw/joins.txt`, `analysis/raw/case_structure.txt`.
Every SQLite file was opened with `mode=ro`. `git status` shows no change under `dataset/`.

## 1. Tables

| Store | Rows | Primary key | Columns that carry decisions |
| --- | ---: | --- | --- |
| `marketing_requests.csv` | 500 | `case_id` | `campaign_id, question, as_of, decision_deadline, budget_usd, objective, success_event, outcome_value_usd, incentive_cost_usd, secondary_metric, secondary_operator, secondary_limit_pct` |
| `sample_marketing_requests.csv` | 37 | `case_id` | same columns. The sample and scored `case_id` sets are disjoint (0 overlap). |
| `sample_output.csv` | 37 | `case_id` | worked plans, 8 output columns |
| `output.csv` (dataset) | 0 | – | header only |
| `campaign_briefs/*.md` | 30 files | `Campaign ID` inside the file | file name is the brand, not the campaign ID. Fields: Campaign ID, Primary metric, Qualifying outcome, Total budget, Testing allowance, Decision deadline |
| `ads.sqlite: ads` | 221 (207 `campaign`, 14 `peer`) | `ad_id` | `campaign_id, ad_copy, cta, media_path, ad_source, brand` |
| `case_scopes.sqlite: case_scopes` | 1239 (1194 client, 45 peer) | `scope_id` | `case_id` (NULL for peer), `country, region, audience, platform, channel, device, os, language, age_band, eligible, max_spend_usd` |
| `delivery_report.sqlite: delivery_report` | 2155 (2110 client, 45 peer) | `delivery_id` | `scope_id, ad_id, delivery_date, impressions, clicks, interactions, video_starts, spend_usd` |
| `outcome_reports.sqlite: outcome_reports` | 4571 | `report_id`, unique `(delivery_id,event,reported_on)` | `event, stage(funnel/outcome), count, reported_on, settles_on, measurement_definition` |
| `secondary_reports.sqlite: secondary_reports` | 2193 | `report_id`, unique `(delivery_id,metric,reported_on)` | `metric, numerator, denominator, window_days, reported_on, settles_on` |
| `ad_limits.sqlite: ad_limits` | 792 | `limit_id` | `scope_id, ad_id, max_spend_usd, remaining_capacity, effective_on, reported_on, reason` |
| `ab_tests.sqlite: ab_tests` | 210 rows, 98 comparisons | `(comparison_id,arm_id,delivery_id)` | `assignment_method, changed_element, held_fixed, reported_on` (all free text) |
| `video_segment_metrics.sqlite: video_segment_metrics` | 594 rows, 270 deliveries | `segment_report_id` | `segment_start_ms, segment_end_ms, playbacks_at_start, playbacks_at_end, cta_clicks, reported_on` |
| `media/` | 88 files (60 JPEG, 28 MP4) | path | 88/88 referenced by `ads.media_path`; 0 missing; 0 unreferenced |

Schema-enforced rules (CHECK constraints): all counts and spend `>= 0`; `numerator <= denominator`; `settles_on` is set only when the count/numerator is NULL (pending) and `settles_on >= reported_on`; `segment_end_ms > segment_start_ms`; `playbacks_at_end <= playbacks_at_start`; a scope row is either a client scope (`case_id` and `eligible` set, `max_spend_usd` may be NULL) or a peer scope (`case_id`, `eligible`, `max_spend_usd` all NULL).

## 2. Entity-relationship diagram

```mermaid
erDiagram
    REQUEST ||--|| BRIEF : "campaign_id = brief Campaign ID (30/30)"
    REQUEST ||--o{ CASE_SCOPE : "case_id (537/537 cases covered)"
    REQUEST }o--|| AD : "campaign_id = ads.campaign_id"
    CASE_SCOPE ||--o{ DELIVERY : "scope_id (3 scopes have no delivery)"
    AD ||--o{ DELIVERY : "ad_id (0 orphans)"
    DELIVERY ||--o{ OUTCOME_REPORT : "delivery_id (every delivery has >=1)"
    DELIVERY ||--o{ SECONDARY_REPORT : "delivery_id (59 deliveries have none)"
    DELIVERY ||--o{ VIDEO_SEGMENT : "delivery_id (270 deliveries)"
    DELIVERY ||--o| AB_ARM_ROW : "delivery_id (210 deliveries)"
    CASE_SCOPE ||--o{ AD_LIMIT : "scope_id AND ad_id (all limits match a delivery)"
    AD ||--o{ AD_LIMIT : "ad_id"
    AD }o--o{ MEDIA_FILE : "media_path (newline-separated for 6 carousels)"
    PEER_AD ||--o{ DELIVERY : "peer scopes: case_id NULL"
```

`PEER_AD` is an `AD` with `ad_source='peer'`. It links to a client campaign only through `ads.campaign_id`. Its scopes have `case_id IS NULL`.

## 3. Verified join paths (each tested against the data)

| # | Path | Result |
| --- | --- | --- |
| J1 | `request.case_id -> case_scopes.case_id` | 500/500 scored and 37/37 sample cases have scopes. 537 distinct cases. 0 extra cases. |
| J2 | `case_scopes.scope_id -> delivery_report.scope_id` | 0 deliveries with an unknown scope. 3 scopes have no delivery (e.g. `case_58`, `case_161`, `case_639`). |
| J3 | `delivery_report.ad_id -> ads.ad_id` | 0 orphans. Every ad has at least one delivery. |
| J4 | `ads.campaign_id == request.campaign_id` for client deliveries | 2110/2110 match. The scope's case decides which campaign an ad belongs to. |
| J5 | `delivery_id -> outcome_reports` | 0 orphans. 0 deliveries without an outcome-table row. 42 scored cases miss the request's `success_event` on some delivery. |
| J6 | `delivery_id -> secondary_reports` | 0 orphans. 59 deliveries have no secondary row (`unavailable`). 20 deliveries carry two secondary metrics: filter by the request's `secondary_metric`. |
| J7 | `(scope_id, ad_id) -> ad_limits` | 0 limits without a matching delivery. 424 `(scope,ad)` keys, with 1, 2 or 3 versions. |
| J8 | `delivery_id -> ab_tests` | 0 orphans. Every comparison lies inside one case (98/98). |
| J9 | `delivery_id -> video_segment_metrics` | 0 orphans. 633 video deliveries have no segment rows. |
| J10 | `ads.media_path -> media/` | 88/88 resolve. `media_path` holds several paths separated by `\n` for 6 carousel ads. 8 ads have no media (text only). 64 media files serve more than one ad. |
| J11 | `request.campaign_id -> campaign_briefs/*.md` | 30/30 once the `Campaign ID` field is parsed. The file name is the brand. |
| J12 | `request.success_event / secondary_metric` | The name appears in the case's outcome / secondary rows for 537/537 cases. |

Not joinable by key (by design): `ab_tests` has no `ad_id`. Get the ad through the delivery. `outcome_reports` and `secondary_reports` have no `ad_id` or `scope_id`. Peer deliveries have no `case_id`.

## 4. Cardinalities that matter

- Scored case: median 2 scopes (max 4), 1 eligible scope (max 3), 3 deliveries (max 6), 2 distinct ads (max 4). Sample case: median 4 scopes, 16 deliveries, 4 ads. **The scored cases are much thinner than the samples.**
- `scope_id` belongs to exactly one case. An `ad_id` recurs across cases: 195 ads run in more than one scope. Never key evidence by `ad_id` alone.
- 637 scopes host more than one ad. 10 `(scope, ad)` pairs have more than one delivery (pooling question).
- Snapshots: 167 `(delivery,event)` outcome series have 2 or 3 rows. 76 `(delivery,metric)` secondary series have 2 or 3 rows. Row order by `report_id` is not chronological (for example `outcome-report_5211/5212` sit inside a series dated by `reported_on`).
- `ad_limits`: 174 keys have 3 versions, 20 have 2, 230 have 1.
- Years: 211 delivery rows are dated 2025. 71 cases have deliveries from a different calendar year than `as_of`.
- Whole numbers: every scope cap, ad limit and scored budget is a whole dollar. Every sample allocation is a whole dollar.

## 5. Text columns that act as evidence (parse before you trust the numeric columns)

| Column | What it holds |
| --- | --- |
| `ad_limits.reason` | Indivisible block quotes, superseded quotes, test prices and timing, creative render limits, video slot rules, non-transferable stock, finance contribution terms. See `constraint_catalog.md`. |
| `outcome_reports.measurement_definition` | Reporting windows, "partial export", "signed review replacing the cumulative snapshot", peer outcome definitions. |
| `ab_tests.assignment_method / changed_element / held_fixed` | Randomization, confounders (CTA, edition, language), contamination. |
| `ads.ad_copy / cta` | Copy used for creative claims. 3 ads have NULL copy and 18 have NULL CTA. |
| `case_scopes.audience / age_band / language` | Audience wording. `age_band` mixes `-` and `–` (en dash) in 34 rows: normalize before comparing strings. |
| request `question` | Conditional instructions, calculation recipes, thresholds, deadlines. |

## 6. Identifier conventions seen in the sample output

`ad_NN`, `scope_NNN`, `delivery_NN`, `outcome-report_NN`, `secondary-report_NN`, `ad-limit_NN`, `video-segment_NN`, `ab-test_NN`, `arm_NN`. All 752 `source_id` values cited in `sample_output.csv` resolve (`case_NN` is also cited). None is dated after `as_of`.
