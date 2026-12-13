# p5f-2-d warnings (12 dev cases, harness-v2)

Recompute: `cd code && python ../analysis/generalization_p56/agent3_warnings/recompute.py` (offline, dev only).

| case_id | archetype | code | classification | evidence | resolved_by_later_fix |
|---|---|---|---|---|---|
| case_36 | NET_VALUE_PRODUCT_BLOCK | METRIC_UNVERIFIED x2 | evaluator limitation | unit values $22/$25 per ad in question text; 280*22-1340.64=4819.36, 224*25-1340.64=4259.36 match | no |
| case_158 | NET_VALUE_PRODUCT_BLOCK | METRIC_UNVERIFIED x2 | evaluator limitation | question $22/$25; 3843.07, 3403.07 match | no |
| case_296 | NET_VALUE_PRODUCT_BLOCK | METRIC_UNVERIFIED x2 | evaluator limitation | question $25/$18; 3709.92, 3229.92 match | no |
| case_569 | NET_VALUE_PRODUCT_BLOCK | METRIC_UNVERIFIED x2 | evaluator limitation | question $25/$18; 4278.95, 3758.95 match | no |
| case_245 | NET_VALUE_RESERVATION_ALTERNATIVES | METRIC_UNVERIFIED x3 | evaluator limitation (rows 0-1); evidence deficiency (row 2) | signed ad-limit_743 $10.50 / ad-limit_745 $7.40, incentive 0.75: 216.25, 70.25 match; scope_450 has no signed terms, reported unavailable | no |
| case_282 | NET_VALUE_RESERVATION_ALTERNATIVES | METRIC_UNVERIFIED x2 | evaluator limitation | signed ad-limit_748 $9.40 / ad-limit_746 $6.00, inc 0.65: 443.38, 144.48 match | no |
| case_291 | NET_VALUE_RESERVATION_ALTERNATIVES | METRIC_UNVERIFIED x3 | evaluator limitation (rows 0-1); evidence deficiency (row 2) | signed ad-limit_763 $7.55 / ad-limit_761 $5.20: 610.28, 341.88 match; scope_476 no signed terms, unavailable | no |
| case_343 | NET_VALUE_RESERVATION_ALTERNATIVES | METRIC_UNVERIFIED x3 | evaluator limitation (rows 0-1); evidence deficiency (row 2) | signed ad-limit_757 $9.40 / ad-limit_755 $6.10: 417.76, 249.76 match; scope_501 no signed terms, unavailable | no |
| case_470 | NET_VALUE_RESERVATION_ALTERNATIVES | METRIC_UNVERIFIED x2 | evaluator limitation | signed ad-limit_740 $5.85 / ad-limit_742 $7.10, inc 0.60: -232.47, -286.47 match; nothing funded (correct) | no |
| case_518 | NET_VALUE_RESERVATION_ALTERNATIVES | METRIC_UNVERIFIED x3 | evaluator limitation (rows 0-1); evidence deficiency (row 2) | signed ad-limit_764 $8.15 / ad-limit_766 $6.10: 308.56, 201.46 match; scope_595 no signed terms, unavailable | no |
| case_323 | (dashboard-export conflict) | CITATION_SUPERSEDED x2 | evaluator limitation | cites signed outcome-report_2200 (13); harness-v2 treats newer dashboard export 5211 (27) as current; v2.1 drops these warnings | yes (harness-v2.1, 2.1 eval shows no CITATION_SUPERSEDED) |
| case_323 | (dashboard-export conflict) | METRIC_SOURCE_DASHBOARD | genuine defect | decision_metrics ad_01 reports 27 outcomes / 4.14 from dashboard 5211; settled 13 / 8.6023; allocation correct, regret 0; v2.1 turns it into METRIC_VALUE fail | yes (agent df8fb61 _snapshot_roles, after run build 67a2841; 3/3 live runs pass v2.1) |
| case_482 | (superseded pending snapshot) | CITATION_SUPERSEDED x1 | false positive | cites outcome-report_2483 with detail 'Superseded pending snapshot ... superseded by outcome-report_2484'; decision uses 2484 (0) | no (harmless advisory) |

Counts (warning instances by case): evaluator limitation 10 cases METRIC_UNVERIFIED + case_323 citations; evidence deficiency 4 rows (third reservation row without signed terms, inside 4 of those cases); genuine defect 1 (case_323 METRIC_SOURCE_DASHBOARD, fixed by df8fb61); false positive 1 (case_482).

Cause of METRIC_UNVERIFIED: `code/evaluation/harness.py:159` `unit_economics` reads only `outcome_value_usd` and fixture obligations; dev cases have no fixture (v2_annotated 0). Unit values sit in the question text (product block) or in signed `ad_limits.reason` rows (reservation). oracle_v2 parses both and gives regret 0 on all 10.
