# harness-v2: corrected evaluator (Phase 4)

Subject: `code/evaluation/` on branch `phase4/harness-v2`. Input findings: `../AUDIT_REPORT.md`.
B0 = `runs/b0-full-muse-01/output.csv` of the main checkout. `code/orchestrate/` is unchanged.

## 1. Use

| Command | Effect |
| --- | --- |
| `python main.py evaluate ... --harness-version 2` (default) | request-aware checks (`evaluation/v2.py`) |
| `python main.py evaluate ... --harness-version 1` | tag `harness-v1`; same verdicts and codes as the stored B0 `evaluation.json` |
| `python -m evaluation.harness ... --harness-version {1,2}` | same flag on the evaluator CLI (env `EVAL_HARNESS_VERSION` also works) |
| env `AUDIT_SEALED_DIR=<dir>` | v2 also loads `<dir>/annotations.holdout.json` |

`code/main.py` removes `--harness-version` from an `evaluate` command line and exports it, so the agent CLI stays unchanged.

## 2. What changed

v2 keeps every v1 contract, legality (S1-S7), metric, citation and comparison check. Changes:

- Removed (0% precision in the audit): `OBJECTIVE_GAP`, `UNALLOCATED_WITH_HEADROOM` (structural oracle without request text).
- Added: the request-aware oracle `evaluation/oracle_v2/`. It is a port of the audit oracle (`../oracle/`, commit `bd65168`): clause parser, evidence rules, exact MILP/enumeration solver, test-term extraction. On 300/300 dev cases the port gives the same result as `oracle/results.dev.jsonl` (parse status, verdict, confidence, regret, unallocated class, text defects, optimum).
- Hand-reviewed expectations: `oracle_v2/annotations.dev.json` (copy of `oracle/annotations.json`: 47 dev cases and the reviewed benign sentences). These are evaluator inputs, never agent inputs. Holdout annotations load only from `AUDIT_SEALED_DIR`.
- Degrade rule: a case is "verified" only when every request sentence is parsed or reviewed. An unannotated request with bounded-check wording (`worst case`, `unresolved`, ...) is also not verified. If a case is not verified, the oracle never fails it. A possible issue becomes `ORACLE_UNVERIFIED` (warn), and a v1 `S7_SECONDARY_NOT_PROVED` becomes `SECONDARY_PROOF_UNVERIFIED` (warn). If a case is verified and the oracle finds a funded cell fundable, v2 removes the v1 S7 failure for that cell (a request-authorized check, the `case_642` mechanism).

## 3. New codes and severity

| Code | Sev. | Meaning | Rule |
| --- | --- | --- | --- |
| `ORACLE_ILLEGAL` | fail | allocation breaks a request-aware rule | verified case, high oracle confidence |
| `ORACLE_REGRET` | fail | objective > 0.5% below the request-aware optimum | verified case, high confidence |
| `FOLLOWUP_CONDITION` | fail | conditional follow-up test against the settled-zero condition | parsed request clause |
| `TEST_COST_WRONG` | fail | `estimated_cost_usd` differs from the quoted terms | terms from a request sentence, an annotation or signed limit text; or a quoted "$N total" doubled |
| `TEST_FIT_WRONG` | fail | `fits_budget` differs from cost <= budget - rollout | same terms |
| `TEST_DEADLINE_WRONG` | fail | `fits_deadline` differs from `result_date` <= the asked date | annotation; else the one "Month D" date in a timing sentence; else `decision_deadline` when the question asks about a review or deadline |
| `ORACLE_UNVERIFIED` | warn | unread request text; a possible allocation issue is shown but not verified | only when the provisional oracle or S7 finds an issue |
| `ORACLE_UNCERTAIN` | warn | oracle defect at medium confidence (creative calls) or under an ambiguous reading | |
| `SECONDARY_PROOF_UNVERIFIED` | warn | v1 S7 on an unverified case | |
| `INTERNAL_LABEL_IN_TEXT` | warn | `D12`, `M1`, `O2`, `M?` in client text | regex `[A-Z]{1,2}(\d{1,3}\|\?)` standing alone; not quarters/halves with a year, `FY27`, tokens in the request/brief/ad copy, format tokens (`MP4`, `A4`) |
| `FORECAST_STATUS_CONFIRMED` | warn | projected value with status `confirmed` | name has project/forecast/expected/would/"net at $N" and not historical/observed/signed; request metric names excluded |
| `METRIC_SOURCE_DASHBOARD` | warn | `qualifying_outcomes` = an "Operational dashboard export" count while a settled count exists | |
| `BREAKDOWN_NO_DIMENSION` | warn | "which breakdown matters" answered without a scope dimension that differs | the dimension word or value (device, OS, region, ...) must be in the breakdown sentence, else in the whole text |

`DELIVERABLE_MISSING` (existing fail) now also covers a priced test without a proposed comparison.

## 4. Validation

### 4.1 Dev labels (85 semantically reviewed dev cases; oracle on all 300 dev cases)

Labels come from keyword rules on the reviewers' non-justified findings.

| Check | TP | FP | FN | Precision | Recall | Note |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `ORACLE_ILLEGAL` / `ORACLE_REGRET` (300 dev) | 0 | 0 | 0 | n/a | n/a | oracle: 300/300 correct. v1 `OBJECTIVE_GAP` / `UNALLOCATED_WITH_HEADROOM` had 26 / 16 hits, all false |
| `FORECAST_STATUS_CONFIRMED` | 8 | 1 | 1 | 0.89 | 0.89 | FP `case_296` ("projected net" labelled confirmed) is the same defect; its reviewer did not report it. FN `case_442`: forecast names without projection words |
| `INTERNAL_LABEL_IN_TEXT` | 12 | 49 | 0 | 0.20 (labels) / 1.00 (hand) | 1.00 | Reviewers listed labels in only 12 cases. A hand check of 30 random hits from all 500 rows found 30 real labels (4.4) |
| `BREAKDOWN_NO_DIMENSION` | 3 | 2 | 1 | 0.60 (labels) | 0.75 | Both FPs (`case_211`, `case_593`) name no dimension; their reviewers did not comment. FN `case_213`: "channel" is in the product name |
| `METRIC_SOURCE_DASHBOARD` | 1 | 0 | 0 | 1.00 | 1.00 | `case_323` |
| `TEST_COST_WRONG` / `TEST_FIT_WRONG` / `TEST_DEADLINE_WRONG` | 0 | 0 | 0 | n/a | n/a | no dev positives; all 11 dev test cases give the correct cost; see the mutations |

### 4.2 Gold rows (37 worked plans)

v2: 37 `pass`, 0 failures, 0 warnings (`test_worked_plans_v2_no_false_alarm`, `test_gold_rows_clean`).

### 4.3 Mutations (all 300 B0 dev rows + 37 gold rows; pytest subset in `code/tests/test_eval_v2_mutations.py`)

| Seeded defect | Dev caught | Gold caught | Codes |
| --- | --- | --- | --- |
| over budget (budget + $1) | 297/297 fail | 35/35 fail | `S3_OVER_BUDGET`, `ORACLE_ILLEGAL` |
| wrong unallocated (+$10) | 300/300 fail | 37/37 fail | `UNALLOCATED_MISMATCH` |
| illegal cell (fund a cell the oracle marks not fundable) | 220 fail + 18 warn / 238 | 20 fail + 13 warn / 33 | S1-S7, `ORACLE_ILLEGAL`; warn = medium-confidence creative call, or gold text not reviewed |
| money left (halve every funded amount) | 276 fail + 21 warn / 297 | 35 warn / 35 | `ORACLE_REGRET` / `ORACLE_ILLEGAL`; gold sentences are not hand-reviewed, so `ORACLE_UNVERIFIED` (warn) |
| doubled test cost | 11/11 fail | - | `TEST_COST_WRONG` |
| quoted "$N total" doubled (stub data) | 2/2 fail; 2 correct totals pass | - | `TEST_COST_WRONG` |
| `fits_budget` / `fits_deadline` flipped (`case_88`) | 1/1, 1/1 fail | - | `TEST_FIT_WRONG`, `TEST_DEADLINE_WRONG` |
| projected value labelled confirmed | 300/300 warn | 37/37 warn | `FORECAST_STATUS_CONFIRMED` |
| injected `D7` label | 300/300 warn | 37/37 warn | `INTERNAL_LABEL_IN_TEXT` |
| dashboard count in metrics (`case_323`) | 1/1 warn; signed count 13 not flagged | - | `METRIC_SOURCE_DASHBOARD` |
| annotation removed (`case_54`, `case_71`, `case_82`) | never fail | - | degrade rule |

Legal alternatives that cause no new finding: reordered allocations (53 dev, 22 gold), the same forecast entry with status `projected` (300 + 37), and "Q3 2026 / H1 FY27" in the rationale (300 + 37).

### 4.4 Internal-label regex on all 500 B0 rows

405/500 rows have a hit (2,564 hits: `D` 2,143, `M` 224, `Q` 104, `J` 47, `O` 45, `M?` 1). A seeded random sample of 30 hits, checked by hand: 30/30 are internal labels (for example "cost per outcome (D6)", "awaiting approval (Q4)", "(J1)"). The 104 `Q` hits label question sentences ("Q1 asks to ..."); none is a quarter, and no request contains a `Q1`-`Q4` token. Gold rows: 0 hits. Probes "Q3 2026", "H1 FY27", "Q4'26", "FY2026", "video.MP4", "A4", "B2B", "4K", "PM2.5", "COVID-19": 0 hits.

### 4.5 v1 reproducibility

`--harness-version 1` on all 500 B0 rows reproduces the stored `evaluation.json`: 0/500 differences in verdict, code, path, message, expected and observed. The test fixture `code/tests/data/b0_v1_subset.json` holds 16 rows with their stored verdicts (`test_v1_reproduces_stored_b0_verdicts`).

## 5. B0 under v1 and v2 (AUDIT_SEALED_DIR unset)

| Split | Version | pass | pass_with_warnings | fail |
| --- | --- | ---: | ---: | ---: |
| dev (300) | v1 | 264 | 36 | 0 |
| dev (300) | v2 | 56 | 244 | 0 |
| holdout (200) | v1 | 174 | 25 | 1 |
| holdout (200) | v2 | 28 | 170 | 2 |

Cases per code under v2 (dev / holdout): `INTERNAL_LABEL_IN_TEXT` 237 / 168, `BREAKDOWN_NO_DIMENSION` 15 / 9, `FORECAST_STATUS_CONFIRMED` 10 / 6, `METRIC_UNVERIFIED` 10 / 6, `CITATION_SUPERSEDED` 1 / 1, `METRIC_SOURCE_DASHBOARD` 1 / 1, `ORACLE_UNVERIFIED` 0 / 10, `SECONDARY_PROOF_UNVERIFIED` 0 / 1, `TEST_COST_WRONG` 0 / 2, `TEST_FIT_WRONG` 0 / 2. Not emitted: `ORACLE_ILLEGAL`, `ORACLE_REGRET`, `ORACLE_UNCERTAIN`, `FOLLOWUP_CONDITION`, `TEST_DEADLINE_WRONG`.

v1 codes (violations; dev / holdout): `OBJECTIVE_GAP` 26 / 18, `METRIC_UNVERIFIED` 24 / 14, `UNALLOCATED_WITH_HEADROOM` 16 / 11, `CITATION_SUPERSEDED` 2 / 2, `S7_SECONDARY_NOT_PROVED` 0 / 1.

Without the sealed annotations, 28/200 holdout cases are unverified for the oracle (26 with unread sentences, 2 with bounded-check wording). The v1 fail (`case_642`) becomes `pass_with_warnings` (`SECONDARY_PROOF_UNVERIFIED`). The 2 holdout v2 fails are `TEST_COST_WRONG` + `TEST_FIT_WRONG` (a quoted total read as per-arm). I did not open these rows or any holdout label. The parent validates them against the sealed labels.

## 6. Rejected candidate checks

| Candidate | Reason |
| --- | --- |
| proposed-test `varied` / `held_fixed` against the two arms (`case_392`) | needs ad copy, image and scope semantics; a string rule (arms are existing ads in different scopes) would flag valid cross-market tests; no sound deterministic form |
| video / frame claims (`case_328`, `case_391`) | needs frame inspection; out of scope for a deterministic evaluator |
| creative-fit and outcome-definition claims (`case_519`, `case_595`) | semantic judgment; left to the semantic rubric |
| `result_date` recomputation from delivery-day rules | signed timeline wording varies (days after delivery, start dates, per-day caps); only 3 dev examples. v2 checks `fits_deadline` against the stated `result_date` and the asked date, and uses the hand-reviewed timing when it exists |
| `OBJECTIVE_GAP` kept as a warning for unverified cases | 0% precision on B0; the provisional request-aware oracle (`ORACLE_UNVERIFIED`) replaces it |

## 7. Known limits

- Common mode with the agent: the oracle shares the readings in `../AUDIT_REPORT.md` section 5 (an empty scope cap = no cap, pooled deliveries, a rate equal to the limit passes).
- Allocation verification depends on hand-reviewed annotations (47 dev cases plus the sealed holdout set). The parser marks new wording as unverified, and such a case cannot fail on the oracle's account.
- The bounded-check guard is a keyword rule (2 of 500 requests match, 0 dev). Other relaxing text in an unannotated, fully parsed request could still cause an oracle fail.
- Creative compliance calls have medium confidence: an illegal creative cell gives `ORACLE_UNCERTAIN` (warn), not a fail.
- `BREAKDOWN_NO_DIMENSION` is a word test; it cannot tell whether the named dimension is the one that reverses the ranking.
- `FORECAST_STATUS_CONFIRMED` sees projections only through metric names.
- The quoted-total check fires only when the estimate is exactly twice a quoted total and equals no quoted total.

## Holdout validation (parent, once, before freeze)

Run by the Phase 4 integrator with `AUDIT_SEALED_DIR` set, against the sealed holdout labels (200 cases; 69 with blind semantic labels). The harness-v2 author did not see these labels.

| Item | Result |
| --- | --- |
| Holdout cases unverified with sealed annotations | 0 of 200 |
| v2 fails on holdout | 2 (`TEST_COST_WRONG` + `TEST_FIT_WRONG`); both are audit defects (quoted total doubled): precision 2/2 |
| Holdout semantic decision errors caught as fail | 1 of 3 (missed: proposed test against a binding clearance; breakdown question unanswered — both outside the deterministic checks, see "Rejected checks") |
| `FORECAST_STATUS_CONFIRMED` vs labels | precision 5/6, recall 5/6 |
| `BREAKDOWN_NO_DIMENSION` vs labels | precision 1/2, recall 1/2 |
| `METRIC_SOURCE_DASHBOARD` vs labels | precision 1/1, recall 1/3 |

Defect found by this validation and fixed before freeze: `case_642` still failed `S7_SECONDARY_NOT_PROVED` once its annotation was present. Cause: the v1 S7 violation uses the path `allocations[<scope>|<ad>]`, and the v2 override parsed only `allocations[<index>]`, so it skipped silently. Fix: parse both forms and record unmatched paths (`v2.py`); test `test_s7_override_accepts_both_path_forms`. This corrects a defect the audit had already specified (an authorized worst-case check must not fail S7); no threshold or rule was tuned on holdout labels. After the fix, B0 under v2 (sealed annotations): 85 pass / 413 pass_with_warnings / 2 fail; the only verdict change is `case_642` fail → pass_with_warnings.
