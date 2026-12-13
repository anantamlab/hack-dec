# Holdout exposure record

Date: 2026-12-13 (Phase 5.5). Scope: the 200 holdout cases of `audit_b0/split.json` (300 development / 200 holdout, stratified by archetype, seed 20261213, frozen in commit `206e61b` on 2026-12-13 00:12 +05:30).

This record lists each known use of holdout data. It has four classes:

- **Access:** a person, an agent or a tracked file read or holds holdout data.
- **Evaluator validation:** an evaluator ran on holdout rows, or holdout data changed the evaluator.
- **Agent evaluation:** the campaign agent ran on holdout cases, or its output on them was scored.
- **Influence on the agent:** a result on holdout cases caused a change of the agent.

The method of this record is in the last section. The record was made without the sealed labels. An independent review checked it against the cited records and added sections 2 (V5, V6), 3 (E2) and 4.

## Summary

| Class | Before the split (to 2026-12-12) | After the split |
| --- | --- | --- |
| Access | All 500 request texts and their data were studied. The agent design uses that study | Blind semantic labels for 69 holdout B0 rows (sealed). Details of 3 holdout cases in one report. One holdout B0 row in a test fixture until Phase 5.5. Aggregates and some ids in reports and in `log.txt` |
| Evaluator validation | harness-v1 scored B0 on all 500 cases | The oracle of harness-v2 was developed on all 500 requests and B0 rows. Two evaluator rules exist for wording that only holdout requests have. harness-v2 ran with the sealed labels before and after one correction |
| Agent evaluation | Baseline B0 ran on all 500 cases (3 sessions) | The B0 output on holdout cases was scored by blind reviewers (69 cases), the audit oracle (200) and harness-v1 / harness-v2 (200). No build after B0 ran on a holdout case |
| Influence on the agent | B0 corrections during the run (general) | Two agent changes come from defect classes that the audit found on holdout cases only |

**Consequence:** the holdout is not unseen input, and it is not fully held out from the design.

- The request texts were known when the agent was designed (Phases 1 to 3).
- After the split, no case-level holdout result was used for tuning or for a stop decision, and no build after B0 ran on a holdout case.
- But the audit of B0 reported defect classes that occur on holdout cases only, and two agent changes and two evaluator rules answer those classes (sections 2 and 4). A holdout result is thus optimistic for those classes.
- A holdout result therefore measures over-fitting to the development cases. It does not measure behaviour on new request families.

## 1. Access

| # | When | What | Record |
| --- | --- | --- | --- |
| A1 | Phases 1 to 3, before the split | The dataset study read the request text and the data of all 500 scored cases. Tracked study outputs name holdout ids: 4 files of `raw/` name all 200 (`archetype_labels.json`, `edge_flags.json`, `request_flags.json`, `scored_requests_readable.txt`), and the catalogs name some. The architecture, the prompt and the tools were designed from this study | `dataset_analysis.md`, `raw/`, `../architecture/` |
| A2 | 2026-12-13, split | The split is stratified on the archetype labels of A1 | `audit_b0/split.json` |
| A3 | Phase 4, audit of B0 | Blind reviewers labelled the B0 output of 69 holdout cases. The labels are sealed outside the repository. The repository holds the ids (batch lists, manifest hashes) and aggregate defect classes. `AUDIT_REPORT.md` names one holdout case, `case_642` | `audit_b0/PROTOCOL.md`, `audit_b0/AUDIT_REPORT.md`, `audit_b0/SEALED_MANIFEST.json` |
| A4 | Phase 4, mechanical oracle | The audit oracle ran on the request and the B0 row of all 500 cases. Its author reviewed request sentences of 135 cases by hand (47 development cases; the holdout annotations are sealed). The sentence parser of `code/evaluation/oracle_v2/` comes from this work, so it holds sentence patterns of holdout requests. One code comment names the holdout request `case_164` (`code/evaluation/oracle_v2/evidence.py:52`) | `audit_b0/oracle/REPORT.md` |
| A5 | Phase 4 | `audit_b0/oracle/REPORT.md` line 39 gives hand-verified allocation details of the holdout cases `case_38`, `case_59` and `case_293`. Its heading says "dev only listed"; that heading is wrong for these 3 ids. The same report gives 3 holdout defects as classes without ids | `audit_b0/oracle/REPORT.md` |
| A6 | Phase 4 to Phase 5.5 | The test fixture `code/tests/data/b0_v1_subset.json` held the B0 output row and the harness-v1 verdict of `case_642`. `test_eval_v2_repro.py` loaded and scored that row. `test_eval_v2_mutations.py` loaded the file and skipped that row. Removed in commit `bd217c8`; the file stays in the git history | `harness_v21/EXPERIMENTS.md` (lines 118 to 132) |
| A7 | Phase 5 | A setup check of the independent review parsed one stored evaluator summary with 500 entries. The 200 holdout entries had the verdict `missing`. The stored development `evaluation.json` files have the same form | `redteam_p5/FINDINGS.md` (line 39), `harness_v21/EXPERIMENTS.md` (line 119) |
| A8 | To Phase 5.5 | The B0 report with one harness-v1 verdict for each of the 500 cases was in `code/evaluation/evaluation.md`. It is now `baseline_b0/evaluation.md` | `baseline_b0/README.md` |
| A9 | All phases | `../log.txt` names 14 holdout ids on 29 lines: `case_642` and `case_643` (Phase 3 and later), `case_59`, and 11 ids in the Phase 4 entries of the reviewers, the oracle and the tracks. This record did not classify the text of those lines | `../log.txt` |
| A10 | All phases | Documents name `case_642` as the known harness-v1 false positive (`code/README.md`, `code/CONTRACTS.md`, `code/evaluation/v2.py`, `code/tests/test_eval_v2_repro.py:7`). `code/CONTRACTS.md` also names `case_643`. The development label file `audit_b0/semantic/r4/case_523.json` names the holdout id `case_332`. `code/tests/test_b_advisor.py:164` uses the string `case_99` as a label for invented text; it reads no case data | The files named |
| A11 | Phase 5.5 | Scans for this record read case ids only. `test_eval_v2_repro.py` reads `dataset/marketing_requests.csv` and keeps the 15 development rows by id. Evaluator tests open the dataset tables, which hold the data of all cases, and query them for the evaluated cases only. The independent reviewer of this record printed line 39 of `audit_b0/oracle/REPORT.md` (see A5) and computed the word overlap of the new test text with holdout request texts (numbers only) | Method section |
| A12 | Phase 5.6 | The offline invariance test of Agent 2 (overfitting) ran the gateway, calc and solver path, with no model, on the request inputs of all 500 cases, holdout included, under row shuffle and id renaming. It compared each variant only with the unchanged run of the same build. It read no labels, no sealed files and no evaluator verdicts. The tracked record names 30 holdout ids with the JSON paths that changed, not values. No change to the agent came from it. The follow-up (Agent 1, ids) used the 300 development cases and the 37 samples only | `generalization_p56/agent2_overfitting/invariance_results.json`, `generalization_p56/followup_agent1_ids/RESULTS.md` |

## 2. Evaluator validation

| # | When | What | Result | Record |
| --- | --- | --- | --- | --- |
| V1 | 2026-12-12, before the split | harness-v1 (tag `harness-v1`, frozen before the first agent run) scored B0 on all 500 cases | 438 pass, 61 warn, 1 fail (`case_642`) | `baseline_b0/evaluation.md` |
| V2 | Phase 4 | The request-aware oracle of harness-v2 was built from the audit oracle of A4, which was developed on all 500 cases. harness-v1 and harness-v2 scored the B0 holdout rows without the sealed annotations. The harness-v2 author did not open these rows or a holdout label | v1: 174 pass, 25 warn, 1 fail. v2: 28 pass, 170 warn, 2 fail | `audit_b0/harness_v2/REPORT.md` section 5 |
| V3 | Phase 4, before the tag `harness-v2` | The Phase 4 integrator ran harness-v2 with the sealed labels (`AUDIT_SEALED_DIR`), at least twice: before and after the correction of V4 | 0 of 200 unverified; 2 fails, both true defects; 1 of 3 semantic decision errors caught. Three warning codes were compared with the labels: `FORECAST_STATUS_CONFIRMED` precision 5/6 and recall 5/6, `BREAKDOWN_NO_DIMENSION` 1/2 and 1/2, `METRIC_SOURCE_DASHBOARD` 1/1 and 1/3 | `audit_b0/harness_v2/REPORT.md`, "Holdout validation" |
| V4 | Same validation | **Holdout data corrected the evaluator code.** With its annotation, `case_642` still failed `S7_SECONDARY_NOT_PROVED`. Cause: the override read one of two path forms. `code/evaluation/v2.py` was corrected before the tag | Regression tests use synthetic data (`test_s7_override_accepts_both_path_forms`) | Same |
| V5 | Phase 4 | **An evaluator rule exists for holdout-only wording.** The bounded-check guard (`BOUNDED_RE` in `code/evaluation/v2.py`) matches 2 of 500 requests, both holdout, and no development request | The warning `SECONDARY_PROOF_UNVERIFIED` fired on 0 development and 1 holdout B0 row | `audit_b0/harness_v2/REPORT.md` lines 100, 104, 120 |
| V6 | Phase 4 | **A second rule answers a holdout-only defect class.** The quoted-total check (`TEST_COST_WRONG`, `TEST_FIT_WRONG`) fired on 0 development and 2 holdout B0 rows. It was built on stub data from the class description of the audit | Mutation tests: 2 of 2 doubled totals fail | `audit_b0/harness_v2/REPORT.md` lines 59, 74, 100, 124 |
| V7 | Phase 5 | harness-v2.1 was developed and checked on development rows, worked examples and synthetic data only. The dataset has 2 dashboard rows: one development request and one holdout request. The holdout request was not evaluated | No holdout use | `harness_v21/EXPERIMENTS.md` |
| V8 | Phase 5.5 | The `SECONDARY_PROOF_UNVERIFIED` test that used the `case_642` row was replaced by a test on invented data | No holdout use | `code/tests/test_eval_v2_secondary_unverified.py` |

## 3. Agent evaluation

| # | When | What | Record |
| --- | --- | --- | --- |
| E1 | 2026-12-12 22:47 to 23:31 +05:30, before the split | Baseline B0 (`b0-full-muse-01`, prompt `b0.3`, model `muse-ember-1.1`) ran on all 500 cases in 3 sessions: 500 cases at commit `24d013d` (481 accepted), 19 failed cases again at `9ca339c` after a provider-option correction (17 accepted), and 2 cases again at `1fdfd66` after a bounded-audit correction. The 21 cases of the second and third sessions can include cases that are now holdout cases. Both corrections were general, and they were made before the split | `baseline_b0/contingency_b0.json` |
| E2 | Phase 4, after the split | The B0 output on holdout cases was scored three times: by blind semantic reviewers (69 holdout cases; the audit gives one accuracy estimate for all 500 cases, 96.0%), by the audit oracle (200 holdout cases), and by harness-v1 and harness-v2 (V2, V3). These are evaluations of the baseline agent, not of a later build | `audit_b0/AUDIT_REPORT.md`, `audit_b0/oracle/REPORT.md`, `audit_b0/harness_v2/REPORT.md` |
| E3 | After the split | No agent build after B0 ran on a holdout case | Method section, scan 1 |
| E4 | Not done | The protected holdout evaluation of the final build | Needs the owner's authorization |

## 4. Influence on the agent after the split

The tracks did not read holdout rows or labels. They read the defect classes of `audit_b0/AUDIT_REPORT.md`, and three of those classes are marked "holdout" (lines 35 to 37).

| # | Change of the agent | Holdout evidence | Development evidence | Record |
| --- | --- | --- | --- | --- |
| I1 | `TestTerms.total_media_usd`: a quoted "$N total" for a test is not doubled (Track B, commit `f28a3c1`) | The audit class "quoted test total read as a per-arm price" occurs on holdout cases only | No development request quotes a total; the change was exercised on fixtures only | `autoresearch/track-b/EXPERIMENTS.md` lines 37, 166 |
| I2 | Prompt line: a proposed test stays inside the clearances in force (Track C, commit `f6c02f5`; `code/orchestrate/agent/prompts.py:34`) | The audit found one holdout decision error of this class | 0 violations in the 18 development cases that were checked | `autoresearch/track-c/EXPERIMENTS.md` lines 118 to 121, 154, 202 |
| I3 | No change found | The third holdout-only class ("which breakdown matters" not answered with a delivery dimension) has an evaluator warning (`BREAKDOWN_NO_DIMENSION`) that also fires on development rows | 15 development rows | `audit_b0/harness_v2/REPORT.md` line 100 |

Track A removed one change (H1) and noted that its effect is limited to one development case and one holdout case "per the audit" (`autoresearch/track-a/EXPERIMENTS.md` line 35). That note is an access to an aggregate, not a change.

## What stays protected

- The sealed labels and annotations at `~/.hack-dec/sealed/audit_b0_holdout` (hashes in `audit_b0/SEALED_MANIFEST.json`). Phase 5.5 did not read that folder.
- Holdout output of all builds after B0: none exists.
- `code/tests/conftest.py` removes `AUDIT_SEALED_DIR` for the test session, so a test cannot load the sealed annotations.

## Method and limits of this record

- Source: the tracked records named above, two scans that read case ids only (2026-12-13), and an independent review of the first draft.
- Scan 1: case ids of each output CSV and each trace file name in `runs/` of the 13 git worktrees on the development machine. One run has holdout ids: `b0-full-muse-01` (200 of 500).
- Scan 2: tracked files outside `dataset/` that name a holdout id: 47 files. The classes are in section 1.
- Limit: 10 clean worktrees were removed earlier in Phase 5.5, before scan 1. The records of those tracks state that they used development cases and worked examples only.
- Limit: the scans cannot show what a person or an agent read without a record. Rows A1 and A4 are stated from the records of those phases.
- Limit: section 4 lists the changes whose records cite holdout evidence. A change whose record does not cite it cannot be found this way.
- Limit: the session transcripts of all phases are in `../log.txt`. This record does not replace them.
