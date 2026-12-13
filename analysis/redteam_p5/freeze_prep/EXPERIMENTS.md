# Freeze preparation: approved owner decisions (2026-12-13)

Owner decisions: freeze candidate p5.0 + `c67b934`; accept the placement-judgment risk; exclude the render line; ScaleDown off by default (configurable); implement and independently validate harness-v2.1; report costs as estimates; merge PR #22 after final diff verification. Concern: the longest cited video could permit invalid timestamps attributed to shorter assets.

## Changes (branch `phase5/freeze-prep`, integrated head `145831c`)

| Commit | Change | Evidence |
| --- | --- | --- |
| 53c891b (PR #22) | relative-path tests use a temp dir on the repository drive | hosted CI failed 3 tests (repo on D:, temp on C:); green after the fix |
| 6408516, 32573c1 | timestamp bound by attribution: a time bound to named ads (nearest ad id, ≤3 words, same clause, range ends shared, sentence ends `.!?`) uses those ads; unbound times use the longest candidate video; new ideas (no recipient) get the length check | defect shown first (`Extend ad_13 at 00:14` passed); review variants (`review_freeze_prep/`); replay 1889 recorded plans, 0 differences |
| 1c69837 | ScaleDown advisor off by default; `[advisor] enabled = true` turns it on; probe skips it when off | tests; official docs in the repository (problem statement, SUBMISSION, AGENTS) do not require ScaleDown; the live challenge page was not checked |
| 5e6b916 | usage report: costs come from the configured price table, not verified prices | text only |
| 27bc2a5, ecf9619 + parity fix (branch `phase5/harness-v21`) | harness-v2.1: a dashboard export row is not the settled count when a settled row exists; versions "1", "2", "2.1" (default 2.1) | `analysis/harness_v21/EXPERIMENTS.md`; v1/v2 equal to the `harness-v2` tag on 674 rows (independent review) |
| df8fb61 | agent sandbox: the same rule (dashboard rows superseded when a settled row exists) | `../dashboard_rows/EXPERIMENTS.md`: 1 of 337 dev+sample sandboxes changes (case_323); 3/3 live runs pass v2.1, allocation equal to B0 |

The dashboard-row agent change is not in the owner's list. Without it, every run has one deterministic fail under harness-v2.1 (case_323). It is reported for owner review.

## Regression (`run.sh`, build `67a2841` = timestamp rule v1 + ScaleDown off; 300 dev + 37 samples, 2 repeats)

`compare.py 2` → `metrics_v2.json`; `compare.py 2.1` → `metrics_v2.1.json`.

| Metric | B0 | p5.0 run 1 / 2 | freeze-prep run 1 / 2 |
| --- | --- | --- | --- |
| Dev pass / warn / fail (harness v2) | – | 287/12/1 · 288/12/0 | 288/12/0 · 288/12/0 |
| Dev pass / warn / fail (harness v2.1) | – | 287/11/2 · 288/11/1 | 288/11/1 · 288/11/1 (case_323 only; fixed in df8fb61) |
| Dev allocation equal to B0 | 300 | 299 · 300 | 300 · 300 |
| Dev repeat agreement | 97.5–98.7% | 99.67% | 100% |
| Samples equal to worked plans | 35 · 37 | 36 · 37 | 37 · 37 |
| Est. cost per dev case | $0.00454 | $0.00360 · $0.00349 | $0.00349 · $0.00350 |
| Calls per dev case | 10.84 | 7.68 · 7.72 | 4.72 · 4.74 (no ScaleDown calls) |
| Wall p95 dev (s) | 66.7 | 46.6 · 50.5 | 52.6 · 54.3 (limit +15% of B0: 76.7) |
| Warning codes (dev, v2) | – | METRIC_UNVERIFIED, CITATION_SUPERSEDED, METRIC_SOURCE_DASHBOARD, FORECAST_STATUS_CONFIRMED 1 | METRIC_UNVERIFIED, CITATION_SUPERSEDED, METRIC_SOURCE_DASHBOARD (no new code) |

Costs use the placeholder price table (estimates).

## Coverage of the integrated head `145831c` (not re-run in full)

`145831c` differs from the regression build `67a2841` by: the review fixes to the timestamp rule (offline replay 1889 plans, 0 differences), the sandbox dashboard rule (changes only case_323; 3 live runs), and harness-v2.1 (evaluator only). Full suite on `145831c`: 832 passed, 13 skipped, 1 xfailed. A full live run of `145831c` is the final run after the freeze.

## Independent review (`../review_freeze_prep/REVIEW.md`, Codex, read-only)

| Finding | Resolution |
| --- | --- |
| Timestamp: wrong hard rejection across `!`; missed times (tie with a farther ad, second range end, null recipient) | fixed in 32573c1; new test `test_timestamp_attribution_review_variants` |
| v2.1 parity test loaded a fixture with a holdout record and evaluated the full request CSV | dev-only fixture `b0_dev_subset.json`, dev-only request CSV (ecf9619) |
| CLI help omitted the version flag; 2.1 without oracle did not record its version | fixed (ecf9619) |
| Mixed-stage groups (signed funnel + dashboard outcome) can count differently in gateway, harness and oracle | not changed: no dev or sample request has the pattern; limitation |
| v1/v2 parity test depended on checkout line endings | fixed (parity uses a fixed CRLF copy) |
