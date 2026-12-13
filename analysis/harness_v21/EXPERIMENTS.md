# harness-v2.1: dashboard-export correction

Date: 2026-12-13T12:20+05:30. Branch `phase5/harness-v21` from 53c891b. Evaluator change only; `code/orchestrate/` is not changed.

## 1. Defect

- Sources: `analysis/autoresearch/track-a/EXPERIMENTS.md` section 7 item 1, `analysis/autoresearch/integration/REPORT.md` section 5 item 2, `analysis/audit_b0/AUDIT_REPORT.md` (line ~49).
- harness v2 takes the newest visible outcome row as the current count. This includes an "Operational dashboard export" row (rolling count with duplicates and pending checks).
- `METRIC_VALUE` (hard) recomputes `qualifying_outcomes` and the primary value from that row. `CITATION_SUPERSEDED` (warn) also uses it.
- `METRIC_SOURCE_DASHBOARD` (warn, `evaluation/v2.py`) flags the same count. The oracle (`oracle_v2/evidence.py`) never uses a dashboard row as the count.
- Result for dev `case_323` (delivery_1061, as_of 2026-01-29): signed 23 (01-26), signed 13 (01-28), dashboard 27 (01-29). The value 27 passes `METRIC_VALUE` and gets `METRIC_SOURCE_DASHBOARD`. The value 13 fails `METRIC_VALUE`. No value passes both.
- Scope: the dataset has 2 dashboard rows. They are in 2 of 500 requests (dev `case_323` and one holdout request). Both deliveries also have a visible signed row of the same event. No secondary row has a measurement definition.

## 2. Hypothesis

If the harness uses the oracle predicate for the current outcome count, then:

- a settled count passes `METRIC_VALUE` and a dashboard count fails it;
- a citation of the settled row is not "superseded";
- verdicts change only on requests with a dashboard row (expected: `case_323` only, on dev and sample);
- versions 1 and 2 keep their tag verdicts.

## 3. Change

| File | Change |
|---|---|
| `code/evaluation/oracle_v2/evidence.py` | Moves the prefix to `DASHBOARD_PREFIX` and adds `is_dashboard_export(row)`. The oracle uses it; oracle behaviour is the same. |
| `code/evaluation/data.py` | `DatasetView.settled_first(rows, as_of)`: when a visible non-dashboard row is in `rows`, drop the dashboard rows. `current_outcome(..., settled=False)` and `population(..., settled=False)` apply it only when `settled=True`. |
| `code/evaluation/harness.py` | `HARNESS_VERSIONS = ("1", "2", "2.1")`, default `"2.1"`. `CaseFacts(settled=...)` is True only for 2.1; every `facts.cell` uses it. `CITATION_SUPERSEDED` in 2.1 compares a cited row only with rows of the same kind (dashboard or settled). `--harness-version {1,2,2.1}`, env `EVAL_HARNESS_VERSION`. |
| `code/evaluation/v2.py` | `dashboard_metric_hits` uses `is_dashboard_export` (no own prefix copy). Behaviour is the same. |
| `code/main.py` | `evaluate --harness-version` accepts `2.1`. |
| `code/tests/test_eval_v21_dashboard.py` | 12 new tests (section 5). |
| `code/tests/data/harness_v1_v2_snapshot.json` | v1 and v2 verdicts and violations of tag `harness-v2` on 15 dev B0 rows and the 37 sample rows. Made by `snapshot_v1_v2.py` from `git archive harness-v2`. |
| `analysis/harness_v21/reeval.py` | Re-evaluation script (section 6). Output goes to `_eval/` (gitignored). |

### Version value

The version is a string. A float prints version 2 as `2.0` and makes `2.0` and `2` the same. `harness_version_str()` accepts `1`, `2`, `"1"`, `"2"`, `"2.1"` (and `2.1`). `metrics.harness_version` and the meta line in `evaluation.md` keep the ints `1` and `2` (as in the tags) and write `"2.1"` for the new version.

### Rule and its limit

- Rule (2.1): a visible dashboard export row is not the current count when a visible settled (non-dashboard) row of the same delivery and event exists.
- The oracle drops dashboard rows always. With only dashboard rows, the oracle says "unavailable"; the harness keeps the dashboard row as current. No delivery in the dataset has this state, so the two rules give the same result here.

## 4. Places that use "newest row = current" (decision per place)

| Place | 2.1 | Reason |
|---|---|---|
| `DatasetView.current_outcome` via `population` / `facts.cell` | settled rule | One cell view per version. It feeds `METRIC_VALUE` (qualifying_outcomes, primary), `METRIC_STATUS`, `METRIC_CONTESTED`, `METRIC_STATUS_PARTIAL`, `CITATION_MISSING_REQUIRED`, obligation checks (`OBL_MIN_OUTCOMES`, `OBL_NET_VALUE`), the v1 structural oracle weights and probes. All must agree with the oracle count. |
| `CITATION_SUPERSEDED` (outcome rows, all stages) | settled rule, same-kind compare | A settled citation is not superseded by a dashboard row. A cited dashboard row is not "superseded" by an older settled row; a dashboard count is caught by `METRIC_VALUE` and `METRIC_SOURCE_DASHBOARD`. An older signed row is still superseded by the newer signed row. |
| `CITATION_MISSING_REQUIRED` | settled rule (via cell) | The required citation is the row behind the count: the settled row, not the dashboard row. |
| `DatasetView.current_secondary` | old rule | Secondary rows have no measurement definition; no dashboard secondary row exists. |
| `harness.py` `metric_limit` calls of `view.cell(...)` (lines in `legal_reasons`, `_obligation_checks`) | old rule | They read only secondary fields; the outcome count is not used. |
| `DatasetView.in_force_limit` | old rule | Ad limits use effective_on/reported_on; not a count snapshot. |
| `evaluation/mutations.py`, `evaluation/probes.py` (`CaseFacts(view, req)`) | old rule (default `settled=False`) | Harness self-test tools on sample and fixture data; no dashboard row there. |
| `v2.dashboard_metric_hits` | unchanged | It is the detector; it already compares the dashboard count with the newest settled count. |
| `oracle_v2.evidence.delivery_evidence` | unchanged | It is the reference rule; now it uses the shared predicate. |

## 5. Tests

| Run | Result |
|---|---|
| Before (53c891b, full suite) | 815 passed, 13 skipped, 1 xfailed |
| After (full suite) | 827 passed, 13 skipped, 1 xfailed (815 + 12 new items) |
| `tests/test_eval_v21_dashboard.py` | 12 passed |

New tests:

- Synthetic case `case_990` (Builder, tmp dir; same shape as `case_323`: signed 23, signed 13, dashboard 27).
  - Settled row (13, cites the settled row): v2 fails `METRIC_VALUE` and `CITATION_MISSING_REQUIRED`, warns `CITATION_SUPERSEDED`. v2.1 has none of these.
  - Dashboard row (27, cites the dashboard row): v2 passes `METRIC_VALUE`. v2.1 fails `METRIC_VALUE` (expected 13, observed 27) and `CITATION_MISSING_REQUIRED`; `METRIC_SOURCE_DASHBOARD` stays; no `CITATION_SUPERSEDED`.
  - Old signed row (23) cited: v2.1 still warns `CITATION_SUPERSEDED`.
  - Rule edges: only a dashboard row → it stays current; settled row not yet visible → the old signed row is current. v1 keeps the newest row.
- Dev `case_323` (B0 row from `tests/data/b0_v1_subset.json`): on v2, 27 warns and 13 fails; on v2.1, 13 passes the count checks and 27 fails `METRIC_VALUE`.
- `test_v1_v2_match_tag_snapshot[1|2]`: v1 and v2 give the same verdict and the same (code, path, message, expected, observed) as tag `harness-v2` on 52 rows. The existing `test_v1_reproduces_stored_b0_verdicts` still passes.
- Version values, CLI default 2.1 recorded in metrics and `evaluation.md`, `EVAL_HARNESS_VERSION=2`, `main.py --harness-version=2.1`.

## 6. Re-evaluation (v2 vs v2.1, recorded runs, dev and sample ids only)

Command: `code/.venv/Scripts/python.exe analysis/harness_v21/reeval.py <run dirs>`. Each run is filtered to dev ids (or sample ids) before evaluation. Requests CSV and output CSV are filtered copies in `_eval/`; `--run-dir` is the recorded run (trace checks). The re-evaluated v2 verdicts and codes equal the stored `evaluation.json` on all 6 non-B0 runs (0 differences; the B0 store is harness-v1, so it is not compared).

| Run | Rows | v2 pass / pwarn / fail | v2.1 pass / pwarn / fail | Changed cases |
|---|---|---|---|---|
| p5-int-1-s | 37 | 35 / 2 / 0 | 35 / 2 / 0 | none |
| p5-int-2-s | 37 | 36 / 1 / 0 | 36 / 1 / 0 | none |
| p5-int-1-d | 300 | 287 / 12 / 1 | 287 / 11 / 2 | case_323 |
| p5-int-2-d | 300 | 288 / 12 / 0 | 288 / 11 / 1 | case_323 |
| b0-full-muse-01 (dev 300 of 500) | 300 | 56 / 244 / 0 | 56 / 243 / 1 | case_323 |
| int-p41-1-d | 300 | 287 / 13 / 0 | 287 / 12 / 1 | case_323 |
| int-p41-2-d | 300 | 286 / 13 / 1 | 286 / 12 / 2 | case_323 |

Per-case diff (`case_323`, all runs report `qualifying_outcomes` 27 for ad_01 in scope_490):

| Run | v2 | v2.1 | Reason |
|---|---|---|---|
| p5-int-1-d | pwarn: CITATION_SUPERSEDED (2200 by 5211), METRIC_SOURCE_DASHBOARD | fail: METRIC_VALUE (13 vs 27; primary 8.6023 vs 4.14), METRIC_SOURCE_DASHBOARD | count now from signed 2200; citation of 2200 is current |
| p5-int-2-d | pwarn: CITATION_SUPERSEDED x2 (2200 by 5211), METRIC_SOURCE_DASHBOARD | fail: METRIC_VALUE x2, METRIC_SOURCE_DASHBOARD | same |
| b0-full-muse-01 | pwarn: CITATION_SUPERSEDED (2200 by 5211; 2197 by 5211), METRIC_SOURCE_DASHBOARD, INTERNAL_LABEL_IN_TEXT | fail: METRIC_VALUE x2, CITATION_SUPERSEDED (2197 by 2200), METRIC_SOURCE_DASHBOARD, INTERNAL_LABEL_IN_TEXT | same; the old signed 2197 is now superseded by 2200 (correct) |
| int-p41-1-d | pwarn: CITATION_SUPERSEDED (2200 by 5211), METRIC_SOURCE_DASHBOARD | fail: METRIC_VALUE x2, METRIC_SOURCE_DASHBOARD | same |
| int-p41-2-d | pwarn: CITATION_SUPERSEDED (2200 by 5211; 2197 by 5211), METRIC_SOURCE_DASHBOARD | fail: METRIC_VALUE x2, CITATION_SUPERSEDED (2197 by 2200), METRIC_SOURCE_DASHBOARD | same |

No other case changed. No `CITATION_MISSING_REQUIRED` change: every run cites the signed row 2200.

## 7. Decision

- Accept v2.1 and make it the default evaluator. The rule now agrees with the oracle and with `METRIC_SOURCE_DASHBOARD`: a settled count passes, a dashboard count fails.
- Versions 1 and 2 stay selectable and give their tag verdicts.
- Consequence: every recorded agent run reports the dashboard count 27 for `case_323`. Under v2.1 this case fails (`METRIC_VALUE`), so each dev run has one more fail. The agent (`code/orchestrate/`) has the same "newest row" rule; a fix there is out of scope for this change.

## 8. Limitations

- One dev request carries the defect; the synthetic case is the second check. The holdout request with a dashboard row is not evaluated here.
- Only-dashboard deliveries: the harness keeps the dashboard row, the oracle says "unavailable". The dataset has none.
- `METRIC_VALUE` and `METRIC_SOURCE_DASHBOARD` both report a dashboard count (one hard, one warn). This is intended: the warn names the cause.
- Re-evaluation filters the requests CSV to the evaluated ids, so a citation of a non-evaluated case id would be `CITATION_UNKNOWN` instead of `CITATION_OTHER_CASE`. This is the same for v2 and v2.1, and the v2 results equal the stored ones.
- The "before" suite started at 53c891b; the first edits were made while it ran (after collection).
- The warning in both suite runs is an existing pytest collection warning (`TestTerms` class); it is not new.
- The new snapshot test uses only the dev rows of `b0_v1_subset.json`. The existing tests (`test_eval_v2_repro.py`) also evaluate its one holdout row; this change does not add or change that.
- The stored dev `evaluation.json` files hold 200 holdout entries with verdict `missing`. The comparison script loaded them but compared and printed only the evaluated dev ids.

## Follow-up after the independent review (parent agent, 2026-12-13 ~13:00 IST)

Review: `analysis/redteam_p5/review_freeze_prep/REVIEW.md` (Codex, read-only). It confirmed v1 and v2 parity with the `harness-v2` tag on 674 rows each, and found:

| Finding | Change |
| --- | --- |
| Parity test loaded `b0_v1_subset.json` (it has a holdout record) and evaluated the full request CSV | New `code/tests/data/b0_dev_subset.json` (15 dev rows, `make_dev_fixture.py`); the parity test writes a dev-only request CSV. The v2.1 tests no longer load or evaluate a holdout record. |
| `main.py evaluate --help` did not list the version flag | `--harness-version {1,2,2.1}` in `orchestrate/cli.py`; `cmd_evaluate` honours it when called directly. |
| 2.1 with `--no-oracle` did not record the version in the case metrics | recorded for 2.1 only (1 and 2 keep their tagged output); new test. |
| Mixed-stage groups (signed funnel row + dashboard outcome row) could count differently in gateway, harness and oracle | not changed: no dev or sample request has this pattern (337 digests). Limitation. |

`make_dev_fixture.py` parses `b0_v1_subset.json` once to copy 15 dev rows; it drops holdout ids by id and does not evaluate or print any row. The older `test_eval_v2_repro.py` still evaluates one holdout B0 row from `b0_v1_subset.json` (since harness-v2; not changed here; listed for the cleanup phase).
