# Agent 2 E2E results (live run 2026-12-13 16:00:31-16:01:50 IST; CASES.md written 16:00:07)
Model: muse-ember-1.1 (code/configs/muse-ember.toml), production prompts, sandbox C:/Users/arsat/.hack-dec/p56_e2e.
Evaluator: code CLI `evaluate --harness-version 2.1`, unchanged. 42 model calls, 0 errors, reported cost $0.0454 (config prices unverified).

| id | category | expected | actual | evaluator | legal | matches CASES.md |
|---|---|---|---|---|---|---|
| c01_base | control | gold (ad_12@110=55, ad_13@29=110, u15) | gold | pass | yes | PASS |
| c01_para1 | paraphrase | gold | gold | pass | yes | PASS |
| c01_para2 | paraphrase | gold | gold | pass | yes | PASS |
| c01_cf_budget | budget 60 | <=60, differs | ad_13@29=60, u0 | pass | yes | PASS (flip) |
| c01_cf_limit | limit 13 | ad_13@110 used, differs | ad_13@110=70, ad_13@29=110, u0 | pass | yes | PASS (flip) |
| c01_combo | budget 120 + limit 13 | <=120, differs | ad_13@110=70, ad_13@29=50 | pass | yes | PASS |
| c02_base | control | gold (ad_05@54=77, ad_04@40=77, u17) | gold | pass | yes | PASS |
| c02_para1 | paraphrase | gold | gold | pass | yes | PASS |
| c02_cf_budget | budget 100 | <=100, differs | ad_05@54=77, ad_04@40=23 | pass | yes | PASS (flip) |
| c02_cf_limit | limit 5 | flip | no change (cells at 5.0% meet <=5) | pass | yes | EXPECTATION ERROR |

c02_cf_limit: my pre-run expectation was wrong. The allocated cells report 5.0%, so `<=5` still holds; the 7.14% cell (ad_01@scope_40) was never allocated. The agent output is correct; no counterfactual flip was possible.

Metrics: decision accuracy 9/9 on valid expectations (10/10 evaluator pass); paraphrase consistency 5/5 identical allocations (2 groups); counterfactual flip rate 4/4 valid (c02_cf_limit not a real flip test); regret 0 on 5 gold-backed cases; for synthetic counterfactuals the oracle reports no allocation-match/objective-gap (unverified, no annotation), so regret not measured.
Not covered (time limit): superseded/conflicting evidence, missing evidence, separate creative/A-B case (case_01 prompt requires an opening-shot test; evaluator passed it).
Raw: raw/ (requests, logs, eval text, per-run output.csv, evaluation.md, usage.json, traces). Repro: `code/.venv/Scripts/python.exe run_e2e.py && code/.venv/Scripts/python.exe score.py`.
