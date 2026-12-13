# Freeze preparation review

## 1. Evaluator 2.1 (`27bc2a5`) — risk

- Versions 1 and 2 match the `harness-v2` tag on 674 output rows each.
  The comparison includes full evaluation records from both dev runs and both sample runs.
  The CLI defaults to 2.1. It accepts the environment override and gives an explicit flag priority.
  The report records the selected version. Normal v2 and v2.1 evaluations also record it in the case metrics.
  See `code/main.py:15` and `code/evaluation/harness.py:961,1086,1112`.
- The primary count uses the newest visible signed outcome in a mixed group.
  In `case_323`, version 2.1 accepts 13 and fails the count check for 27.
  An older signed citation still gets `CITATION_SUPERSEDED`. A dashboard citation competes only with dashboard rows.
  Secondary limits keep the same inputs. A dashboard-only group keeps its dashboard count in the mechanical checks.
  The oracle returns unavailable for that group, as the experiment record states.
  See `code/evaluation/data.py:249,256,262,321`, `code/evaluation/harness.py:639,817` and `code/evaluation/oracle_v2/evidence.py:54`.
- CLI metadata gap. Run `python main.py evaluate --help` to see that help omits the version flag.
  Run `python -m evaluation.harness` with sample inputs, `--no-oracle` and `--json`.
  The mechanical checks use 2.1, but the JSON case metrics omit the version.
  See `code/orchestrate/cli.py:24` and `code/evaluation/harness.py:938,961`.
- The new parity test is unsafe to run as written under the review split.
  Test import parses the full B0 fixture, which contains a holdout record.
  The test also supplies the full request CSV to `evaluate_rows`. It filters the results after evaluation.
  To reproduce, inspect the fixture case-ID keys against the split. Then trace the loop over `req_ids`.
  See `code/tests/test_eval_v21_dashboard.py:141,208` and `code/evaluation/harness.py:1030`.

## 2. Timestamp attribution (`6408516`) — defect

The repro uses sample `case_01` with a 10.005 s `ad_13` recipient and an 18 s `ad_12` source.
Both durations are known. The recommendation cites the longer video's segment.
The variants use patterns from dev references, including ranges in `case_180` and named timestamps in `case_82`.

- **Wrong hard rejection.** Use `Use the scene from ad_12 after the intro at 00:14! Cut ad_13 first.`
  The verifier binds the timestamp across the sentence break to `ad_13`.
  It emits hard `CITATION_UNKNOWN` and `DELIVERABLE_MISSING`. Replace the exclamation mark with a period and verification passes.
  See `code/orchestrate/verify/__init__.py:50,59,604`.
- **Missed invalid time.** Use `ad_13 at 00:14, then use ad_12 at 00:03`.
  The first time binds to both ads. The longer ad reduces the error to an advisory, and the timestamp deliverable passes.
  See `code/orchestrate/verify/__init__.py:54,482,604`.
- **Missed range endpoint.** Use `ad_13 at 00:08-00:14`.
  The first time prevents the second from binding to `ad_13`. The second uses the 18 s fallback.
  Verification accepts the range and the timestamp deliverable. See `code/orchestrate/verify/__init__.py:59,600,614`.
- **Missed time on a new idea.** Set `ad_variant_id=null` and use `00:14 in ad_13 shows the presenter`.
  With no timestamp obligation, verification accepts it. The recipient check skips an otherwise checkable source timestamp.
  Dev `case_82` uses a null recipient with the same named-source syntax.
  See `code/orchestrate/verify/__init__.py:482,646`.

## 3. Sandbox snapshot roles (`df8fb61`) — risk

- The gateway uses the evaluator's exact dashboard prefix and restricts candidates to rows visible at the cutoff.
  Secondary rows keep their date rule. The verifier index and metric calculation use the new outcome roles.
  The digest comparison changed one of 337 dev and sample sandboxes, `case_323`.
  The signed row `outcome-report_2200` is current, the dashboard row `outcome-report_5211` is superseded, and both consumers return 13.
  See `code/orchestrate/gateway/__init__.py:124,146,323,333`, `code/orchestrate/verify/_index.py:48` and `code/orchestrate/calc/metrics.py:90`.
- **Mixed-stage mismatch.** Create one delivery and event with a signed funnel count of 13 on January 5.
  Add a dashboard outcome count of 27 on January 9. Both rows meet the fixture schema.
  The gateway marks 27 superseded. The verifier finds no current outcome, and the metric code excludes the current funnel row.
  The harness checks against 27 because it filters on outcome stage first. The oracle uses 13 because it drops all dashboard rows.
  This mismatch did not appear in the dev and sample digest comparison.
  See `code/evaluation/fixtures/builder.py:37`, `code/orchestrate/gateway/__init__.py:143,333`,
  `code/orchestrate/calc/metrics.py:99`, `code/evaluation/data.py:259` and `code/evaluation/oracle_v2/evidence.py:54`.

## Verification

- Run `harness_check.py`, `timestamp_repro.py` and `dashboard_repro.py` from `code/` with the review venv Python.
- Pytest passed 14 verifier tests, 10 evaluator tests and 11 gateway tests.
  The evaluator tests used the recorded dev row for `case_323` in place of the B0 fixture.
  The independent parity check replaced the two parity tests. Two gateway tests iterate over all requests and were excluded.
- The initial fixture check parsed the mixed B0 fixture once before verifying its case IDs.
  No holdout output was printed, evaluated or used for findings. The tests used dev, sample or synthetic rows.

## Freeze blockers

- Fix timestamp attribution across sentences and between adjacent references. Check both range endpoints and named sources on new ideas.
- Use a dev-only B0 test fixture. Filter requests before invoking the parity evaluator.

## Non-blocking

- Align stage eligibility across the gateway, evaluator and oracle. Add mixed-stage coverage.
- List the version flag in the CLI help. Record version 2.1 in JSON metrics when oracle checks are off.
