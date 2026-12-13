# Oracle validation on the 37 sample cases

Command: `M/code/.venv/Scripts/python.exe analysis/audit_b0/oracle/oracle.py --samples-only` (also run as the first stage of the full run).

The oracle builds each sample expectation from the request row, the sqlite rows and `as_of` only, then compares it with the worked row in `M/dataset/sample_output.csv`. The gold row is also passed through the same mechanical checks that the oracle applies to the submission (legality, budget and unallocated arithmetic, source-id visibility, decision-metric recomputation, comparison ids, test-cost arithmetic).

## Result

- Allocation agreement: **37 / 37** (exact match of every ad, scope and dollar amount).
- Gold rows with a legality violation: 0.
- Gold rows with a source-id or visibility hit: 0.
- Gold rows with a decision-metric mismatch against the oracle recomputation: 0.
- Gold rows with a comparison or test-arithmetic issue: 0.
- Gold rows with a test-cost check: 0.
- Sample expectations with parse_status partial: 37. Reason: the reviewed-sentence map (`annotations.json` `_benign_sentences`) was built only from the 500 scored requests, and the 37 sample requests use different wording (125 distinct unparsed context sentences, for example "Explain separately what blocks the Northeast and West Coast."). I did not hand-classify them. The allocation agreement above is computed from the oracle optimum regardless of the parse status, so it validates the evidence, fundability and solver layers; it does not validate the sentence parser on new wording.

## Disagreements investigated

- First run: 31 / 37. Cause: an oracle bug. The limit index is keyed (scope_id, ad_id) but the lookup used (ad_id, scope_id), so no limit was ever in force. After the fix: 37 / 37. No disagreement remains.
- No gold row fails a mechanical check, so the checks do not raise false alarms on the worked answers.

## Per case

| case | oracle allocation | gold allocation | oracle unallocated | gold unallocated | agree |
|---|---|---|---|---|---|
| case_01 | ad_12/scope_110 55 + ad_13/scope_29 110 | ad_12/scope_110 55 + ad_13/scope_29 110 | 15.0 | 15 | yes |
| case_02 | ad_04/scope_40 77 + ad_05/scope_54 77 | ad_04/scope_40 77 + ad_05/scope_54 77 | 17.0 | 17 | yes |
| case_03 | ad_06/scope_76 73 | ad_06/scope_76 73 | 112.0 | 112 | yes |
| case_04 | ad_16/scope_69 81 | ad_16/scope_69 81 | 84.0 | 84 | yes |
| case_05 | ad_21/scope_117 87 + ad_23/scope_88 74 | ad_21/scope_117 87 + ad_23/scope_88 74 | 21.0 | 21 | yes |
| case_06 | ad_27/scope_02 74 + ad_27/scope_104 86 | ad_27/scope_02 74 + ad_27/scope_104 86 | 0.0 | 0 | yes |
| case_07 | ad_28/scope_48 78 + ad_31/scope_92 65 | ad_28/scope_48 78 + ad_31/scope_92 65 | 57.0 | 57 | yes |
| case_08 | ad_36/scope_119 82 | ad_36/scope_119 82 | 49.0 | 49 | yes |
| case_09 | ad_38/scope_118 98 + ad_40/scope_90 66 | ad_38/scope_118 98 + ad_40/scope_90 66 | 36.0 | 36 | yes |
| case_10 | ad_41/scope_36 74 + ad_41/scope_42 103 | ad_41/scope_36 74 + ad_41/scope_42 103 | 0.0 | 0 | yes |
| case_11 | ad_47/scope_17 78 + ad_48/scope_96 66 | ad_47/scope_17 78 + ad_48/scope_96 66 | 56.0 | 56 | yes |
| case_12 | ad_53/scope_101 75 + ad_53/scope_46 50 | ad_53/scope_101 75 + ad_53/scope_46 50 | 0.0 | 0 | yes |
| case_13 | none | none | 200.0 | 200 | yes |
| case_14 | ad_59/scope_57 69 + ad_60/scope_14 88 | ad_59/scope_57 69 + ad_60/scope_14 88 | 3.0 | 3 | yes |
| case_15 | ad_63/scope_99 70 | ad_63/scope_99 70 | 101.0 | 101 | yes |
| case_16 | ad_69/scope_93 30 + ad_70/scope_121 89 + ad_70/scope_93 45 | ad_69/scope_93 30 + ad_70/scope_121 89 + ad_70/scope_93 45 | 36.0 | 36 | yes |
| case_17 | ad_71/scope_63 59 + ad_73/scope_114 69 | ad_71/scope_63 59 + ad_73/scope_114 69 | 0.0 | 0 | yes |
| case_18 | ad_75/scope_122 68 + ad_76/scope_12 78 | ad_75/scope_122 68 + ad_76/scope_12 78 | 54.0 | 54 | yes |
| case_19 | ad_82/scope_74 81 | ad_82/scope_74 81 | 101.0 | 101 | yes |
| case_20 | ad_87/scope_09 74 + ad_87/scope_34 94 | ad_87/scope_09 74 + ad_87/scope_34 94 | 23.0 | 23 | yes |
| case_21 | ad_92/scope_68 99 + ad_94/scope_08 55 | ad_92/scope_68 99 + ad_94/scope_08 55 | 0.0 | 0 | yes |
| case_22 | ad_100/scope_109 78 + ad_99/scope_23 78 | ad_100/scope_109 78 + ad_99/scope_23 78 | 44.0 | 44 | yes |
| case_23 | ad_103/scope_59 77 | ad_103/scope_59 77 | 60.0 | 60 | yes |
| case_24 | ad_107/scope_38 84 + ad_108/scope_66 93 | ad_107/scope_38 84 + ad_108/scope_66 93 | 0.0 | 0 | yes |
| case_25 | ad_113/scope_94 65 | ad_113/scope_94 65 | 106.0 | 106 | yes |
| case_26 | ad_117/scope_70 50 + ad_120/scope_113 87 + ad_120/scope_70 25 | ad_117/scope_70 50 + ad_120/scope_113 87 + ad_120/scope_70 25 | 0.0 | 0 | yes |
| case_27 | ad_123/scope_07 86 + ad_124/scope_26 84 | ad_123/scope_07 86 + ad_124/scope_26 84 | 27.0 | 27 | yes |
| case_28 | ad_127/scope_81 76 + ad_128/scope_22 78 | ad_127/scope_81 76 + ad_128/scope_22 78 | 23.0 | 23 | yes |
| case_29 | ad_132/scope_55 96 | ad_132/scope_55 96 | 49.0 | 49 | yes |
| case_30 | ad_135/scope_71 71 + ad_137/scope_27 81 | ad_135/scope_71 71 + ad_137/scope_27 81 | 36.0 | 36 | yes |
| case_31 | ad_139/scope_61 72 + ad_139/scope_82 79 | ad_139/scope_61 72 + ad_139/scope_82 79 | 0.0 | 0 | yes |
| case_32 | ad_102/scope_123 40 | ad_102/scope_123 40 | 0.0 | 0 | yes |
| case_33 | ad_85/scope_124 50 | ad_85/scope_124 50 | 0.0 | 0 | yes |
| case_34 | none | none | 0.0 | 0 | yes |
| case_35 | ad_76/scope_126 50 | ad_76/scope_126 50 | 20.0 | 20 | yes |
| case_636 | ad_139/scope_327 90 | ad_139/scope_327 90 | 60.0 | 60 | yes |
| case_637 | ad_139/scope_328 120 | ad_139/scope_328 120 | 30.0 | 30 | yes |
