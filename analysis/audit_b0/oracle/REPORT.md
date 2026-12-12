# Baseline audit B0: independent mechanical oracle

Written by the parent from the oracle subagent's returned report (the subagent could not write `.md` files). Holdout case ids are redacted; the full text is sealed (`../SEALED_MANIFEST.json`).

## 1. Result

| Measure | Value |
| --- | --- |
| Sample allocation agreement | 37 / 37 |
| Scored parse_status full | 500 / 500 (135 only after hand review in `annotations.json`) |
| Verdict correct | 500 (suboptimal 0, illegal 0, partial_parse 0, ambiguous 0) |
| Submitted allocation = oracle optimum | 500 / 500, regret 0 |
| Unallocated class | 500 legitimate |
| Leakage hits | 0 |
| Text-field defects | 4 (dev: `case_323`; holdout: 3) |
| Confidence | 464 high, 36 medium (30 GO_LIVE creative calls, 6 test-term cases) |

Every archetype is 100% correct.

## 2. Method

Command: `M/code/.venv/Scripts/python.exe analysis/audit_b0/oracle/oracle.py [--samples-only|--expect-only|--case case_N]`. Set `AUDIT_SEALED_DIR` to merge the sealed holdout annotations.

1. `data.py`: read-only load.
2. `evidence.py`: visible if `reported_on <= as_of`; latest snapshot per (delivery, event or metric); NULL = pending, no row = unavailable; limit in force = latest `effective_on <= as_of` with `reported_on <= as_of`; deliveries of one (ad, scope) pooled; "Operational dashboard export" rows never count.
3. `clauses.py`: sentences with spans; known clause families; any other sentence is unparsed and makes the case partial.
4. `annotations.json`: 232 reviewed context sentences; 80 cases with creative compliance (own view of frames in the played window, copy, CTA), test terms from limit text, worst-case audit rule, fixed booking options, one-slot rule.
5. Fundable cell: eligible, confirmed outcomes > 0 (>= N when required), confirmed secondary meets the limit (equality passes), cap not 0, creative compliant, not a reference extract.
6. Objective: outcomes per dollar, or net value per dollar for net_value; blocks, reservations and product blocks enumerated (one, whole price); scipy `milp` (HiGHS) on whole dollars plus a greedy cross-check; no ties found.
7. Checks: legality, caps, shared caps, limits, blocks, budget, unallocated arithmetic, regret, unallocated class, cited ids and dates, decision-metric recomputation, comparison ids and arms, test cost and fit, conditional follow-up.
8. Verdict: partial_parse > illegal > suboptimal (regret > 0.5%) > correct; text defects listed separately.

Independence: `expected.jsonl` was complete before any submitted row was read. Not read: `code/evaluation`, `code/orchestrate`, evaluator or usage files, `contingency_b0.json`. Traces read only for the 4 defect cases after results existed. One slip: an early CSV-format check showed the `case_36` row; `case_36` was already derived by hand.

## 3. Validation

Samples 37/37 (first run 31/37 from a limit-key-order bug, fixed). All gold rows pass every check. Samples stay `partial` because their context sentences were not hand-classified, so the sentence parser is not validated on new wording.

Hand-verified scored cases (dev only listed): `case_54` (ad_41 block 150; signed 108 replaces 228), `case_59` (ad_101 135, net 46.65 vs 26), `case_36` (ad_09 125), `case_82` (shared cap 110: ad_135 72 + ad_136 38), `case_76` (ad_23 135; ad_21 83.3% < 88), `case_38` (ad_67 145; 8.0% passes at equality), `case_189` (ad_139 130; ad_140 pending), `case_293` (60+60 = 20 orders at 10%; Seattle 15% > 12%), plus 7 holdout cases (sealed), including `case_642` (ad_191 at worst 2%).

## 4. Text-field defects (allocation correct)

- `case_323`: metrics give ad_01 27 outcomes / cost 4.14; correct 13 / 8.60. The trace marks outcome-report_5211 incompatible; the metric row still uses the latest snapshot.
- Holdout (3, sealed): one more case of the same metric mechanism; two cases where a "$N total" test price was read as per-arm and doubled (one changes the `fits_budget` answer).

## 5. Reading decisions and limits

- NULL eligible scope cap = no cap; the "NULL = 0" alternative is stored for 69 cases as information only.
- Pooling of deliveries per (ad, scope); a pooled cell fails if one delivery fails the secondary alone.
- Common-mode risk: the agent and the oracle share these readings and the creative calls on 50 cases.
- Free text is not graded (rationale, A/B interpretation beyond ids, briefs, peer ideas, test design).
