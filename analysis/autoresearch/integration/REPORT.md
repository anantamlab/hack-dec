# Phase 4 integration: tracks A–D combined (build `p4.1`)

Branch `phase4/integration`. Merged: Track C (PR #11), Track D (PR #12), Track B (PR #13), Track A (PR #14), no conflicts; `PROMPT_VERSION` `b0.3` → `p4.1`. Tests: 769 passed, 13 skipped. Evaluator: frozen `harness-v2`. Config: `configs/muse-ember.toml` unchanged (advisor enabled, with Track D's integration). No holdout case was run.

## 1. Kept changes

| Track | Change | Track evidence |
| --- | --- | --- |
| A Evidence | Dossier names the delivery dimensions that differ between scopes; one prompt line | `BREAKDOWN_NO_DIMENSION` 15–17/26 → 0/26 (2 runs) |
| B Output | Ledger-format bug fixed in the prose-number check (calc values now bind); `PROSE_INTERNAL_LABEL` rejection with the value to write; `calc projected=true`; `TestTerms.total_media_usd`; `calc sum` fixed | labels 26–33 → 0; forecast status 7 → 0; quoted total 1/4 → 4/4 on fixtures |
| C Safety | `submit_plan` schema requires `finding` / `decision_rule` keys; prompt lines: tests stay inside clearances, `decision_deadline` as review date; assembler omits unknown `fits_deadline` | key-omission loops 3/33 → 0/205; timing fixtures 1/6 → 6/6; clearance fixtures 5/15 → 0/15 violations |
| D Optimisation | ScaleDown non-blocking (2 s), partial facets kept, weak facets and Toolcall dropped, cache; `REDUNDANT_AD_LIMIT` message; whole-video frames when no segment rows | latency −7.7 s, cost −13%; obligation retry loops 67 → 5 |

Rejected by the tracks (recorded in their `EXPERIMENTS.md`): A-H1 report authority (blocked by an evaluator conflict, section 5), A-H3 12-frame sheets (2/13 compliance abstentions), A-H4 media-only prompt line (no effect), D-H4 context cut (< 1% saving).

## 2. Combined effect, 300 dev cases (harness-v2)

| Metric | B0 | P4.1 run 1 | P4.1 run 2 |
| --- | --- | --- | --- |
| pass / pass_with_warnings / fail | 56 / 244 / 0 | 287 / 13 / 0 | 286 / 13 / 1 |
| `INTERNAL_LABEL_IN_TEXT` | 237 | 0 | 0 |
| `BREAKDOWN_NO_DIMENSION` | 15 | 0 | 0 |
| `FORECAST_STATUS_CONFIRMED` | 10 | 0 | 0 |
| `METRIC_UNVERIFIED` (advisory) | 10 | 10 | 10 |
| `CITATION_SUPERSEDED` | 1 | 3 | 3 |
| `METRIC_SOURCE_DASHBOARD` | 1 | 1 | 1 |
| `ORACLE_REGRET` (fail) | 0 | 0 | 1 (`case_581`) |
| Allocation equal to B0 | – | 300/300 | 299/300 |
| Model + advisor calls per case | 10.84 | 7.73 | 7.76 |
| Input tokens per case (cached) | 92.8k (75.1k) | 70.0k (63.0k) | 72.4k (67.0k) |
| Output tokens per case | 5.22k | 4.61k | 4.75k |
| Cost per case (placeholder prices) | $0.00454 | $0.00361 (−20%) | $0.00355 (−22%) |
| Wall p50 / p95 (s) | 38.6 / 66.7 | 25.5 / 49.1 | 25.5 / 49.9 |

Repeat agreement P4.1 run 1 vs run 2: 99.7% (B0 noise floor 97.5–98.7%). B0 ran at concurrency 12, P4.1 at 10 alongside the sample runs; latency comparisons carry this caveat.

Samples (37): worked-plan agreement P4.1 37/37 and 36/37 (B0 35/37 and 37/37; `case_04` flips in both builds). harness-v2: P4.1 36 / 35 pass; B0 10 / 11 pass (labels).

## 3. Regression found: creative-compliance abstentions

| Set | P4.1 | B0 code |
| --- | --- | --- |
| `case_581` (dev runs + 5 repeats) | 6/7 fund the optimum; 1 leaves $145 unallocated | 5/5 (b0-full + 4 ablation runs) |
| 30 dev creative-compliance cases x 3 repeats (`cmp-*`) | 89/90 equal to B0; `case_456` once leaves $160 unallocated | 90/90 |

Both misses are the same mechanism: a stricter reading of a creative placement requirement after media inspection (the audit judged funding correct in both cases). Neither run used the new whole-video fallback; the cause is not isolated to one track. About 2 abstentions in ~155 P4.1 compliance case-runs vs 0 in ~145 B0 case-runs (Fisher p ≈ 0.5): not significant, but consistent with Track A's H3 observation (2/13 vs 0/25). Expected impact on a 500-case run: about 0.7 cases. Candidate causes to ablate in red teaming: Track C's clearance prompt line; more media calls per case.

Other interactions: none found. `CITATION_SUPERSEDED` rose because the model now cites superseded snapshots and labels them as superseded (`case_554`); `case_323` is the evaluator conflict below.

## 4. Resources

Track runs: A $2.72 (601 case runs), B $1.44 (321), C $1.48 (267), D $2.02 (532); integration $2.6 (674 + 190 case runs). All at the placeholder price table (Muse Ember prices not verified).

## 5. Unresolved risks and owner decisions

1. ScaleDown: two ablations (B0 integration and Track D integration) show no correctness, correction, token or citation effect above noise. Recommendation: disable (`[advisor] enabled = false`). The config still enables it, pending the owner.
2. Evaluator conflict (harness-v2): `METRIC_VALUE` and `CITATION_SUPERSEDED` treat an operational dashboard export as the current count, while `METRIC_SOURCE_DASHBOARD` flags it. A correct answer cannot pass all three (2 of 500 cases). Proposal: `harness-v2.1`, fixed and validated separately from agent changes.
3. Creative-compliance abstention rate (section 3).
4. Holdout (200 cases) not yet evaluated for P4.1; it is reserved for the final evaluation after the architecture freeze.
