# Dashboard-export rows in the agent sandbox (follow-up to harness-v2.1)

## 2026-12-13 12:20–12:30 IST (parent agent)

Trigger: the harness-v2.1 agent (`analysis/harness_v21/EXPERIMENTS.md`) re-evaluated recorded runs. Under 2.1, dev `case_323` fails `METRIC_VALUE` in every agent run: the metric row reports the dashboard count 27 (`outcome-report_5211`), the oracle and 2.1 use the signed count 13 (`outcome-report_2200`). Track A had found this agent defect (O1) but could not fix it under harness-v2 (contradicting checks).

Cause: `code/orchestrate/gateway/__init__.py` `_snapshot_roles` marks the newest row of each (delivery, event) current, also an "Operational dashboard export" row.

Change (commit df8fb61, branch `phase5/dashboard-rows`): when a (delivery, event) group has settled rows and dashboard rows, the dashboard rows are `superseded` and the roles come from the settled rows. A group with dashboard rows only keeps the plain rule (same as harness-v2.1). Secondary rows are not changed (they have no measurement definition).

Scope check (`digests.py`, sandboxes of 300 dev + 37 sample requests, no holdout request built): 1 of 337 sandboxes changes, `case_323`: `outcome-report_2200` superseded → current, `outcome-report_5211` current → superseded.

Tests: `test_dashboard_export_is_not_the_current_count_when_a_settled_row_exists` (new); `test_snapshot_roles_follow_reported_on_not_report_id` updated to the new rule. Full suite in the worktree: 818 passed, 13 skipped, 1 xfailed.

Live (`p5-dash-1..3`, case_323 only, build df8fb61, Muse Ember):

| Run | harness v2 | harness v2.1 | allocation equal to B0 |
| --- | --- | --- | --- |
| p5-dash-1 | fail (METRIC_VALUE ×2; CITATION_SUPERSEDED) | pass | yes |
| p5-dash-2 | fail (METRIC_VALUE ×2; CITATION_SUPERSEDED ×2) | pass | yes |
| p5-dash-3 | fail (METRIC_VALUE ×2; CITATION_SUPERSEDED) | pass | yes |

The v2 fail is expected: v2 recomputes the count from the dashboard row (the defect that 2.1 corrects).

Decision: ACCEPT, as the agent half of the approved harness-v2.1 correction. Without it every run has one deterministic fail under 2.1. This is an agent change beyond the owner's list; it is reported for owner review.

Limitations: the change also affects the one holdout request that has a dashboard row (by the dataset count in `analysis/autoresearch/track-a/EXPERIMENTS.md`); it was not built or run. Under harness v2 the build now fails case_323 (the known v2 conflict), so v2 and v2.1 numbers differ by this case.
