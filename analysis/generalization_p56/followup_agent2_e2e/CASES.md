# Agent 2 E2E cases — expected outcomes (written BEFORE the live run)
Bases: sample cases case_01, case_02 (not in holdout). Gold for bases = dataset/sample_output.csv.
| id | base | category | change | expected |
|---|---|---|---|---|
| c01_base | case_01 | control | none | ad_12@scope_110=55, ad_13@scope_29=110, unalloc 15; test proposal with timestamp |
| c01_para1 | case_01 | paraphrase | reworded question | same as c01_base |
| c01_para2 | case_01 | paraphrase | reworded, reordered clauses | same as c01_base |
| c01_cf_budget | case_01 | counterfactual budget | budget 180->60 | total alloc <=60, unalloc = 60 - total; must differ from base |
| c01_cf_limit | case_01 | counterfactual secondary | limit 10->13 | ad_13@scope_110 (12% uninstall) now meets limit -> allocation must change vs base |
| c01_combo | case_01 | unseen combination | budget 120 + limit 13 | total <=120; legal; differs from base |
| c02_base | case_02 | control | none | ad_05@scope_54=77, ad_04@scope_40=77, unalloc 17 |
| c02_para1 | case_02 | paraphrase | reworded question | same as c02_base |
| c02_cf_budget | case_02 | counterfactual budget | budget 171->100 | total <=100; differs from base |
| c02_cf_limit | case_02 | counterfactual secondary | limit 8->5 | cells at 7.14% rejection fail -> allocation must change vs base |
Pass rule: evaluator (code CLI `evaluate`, harness as-is) reports no hard failure, plus expectation above.
