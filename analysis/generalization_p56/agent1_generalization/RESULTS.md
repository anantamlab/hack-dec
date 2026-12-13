# Phase 5.6 Agent 1: generalization probes (offline solver)

Reproduce (from `code/`): `.venv/Scripts/python.exe ../analysis/generalization_p56/agent1_generalization/gen_tests.py`
Output: `results.json` (actual solver output for each case). No model calls. No dataset run. No sealed data.

Expectations are derived by hand from the rules (rate = settled outcomes / spend, secondary limit with `<=`/`>=` inclusive, current snapshot only, in-force limits only, positive net value = n*(value-incentive) - spend > 0).

| Category | Cases | Pass | Fail |
| --- | --- | --- | --- |
| secondary_limit (incl. SECONDARY_PROOF_UNVERIFIED class) | 9 | 9 | 0 |
| conflicting_evidence (superseded, contested, funnel vs settled, pending) | 6 | 6 | 0 |
| counterfactual_budget (budget across cap boundaries, ad limits) | 6 | 6 | 0 |
| net_value (boundary, missing unit value, future clause) | 5 | 5 | 0 |
| invariance (order, renamed ids, irrelevant fields, superseded/announced limits) | 7 | 7 | 0 |
| **Total** | **33** | **33** | **0** |

Metrics:
- Boundary flips (A1/A2, A3, A4/A5, A8, C1-C4, D1/D2, E4): 12/12 correct.
- Invariance under irrelevant change (E1, E2, E3, E5, E6, B1, B2, B3): 8/8 unchanged.

Finding (low): D3. Net value unknown (no request value, no UnitEconomics clause) with `PositiveNetValueRequired` gives exclusion reason `net_value_not_positive:O1`. The correct label is "unknown", not "not positive". The allocation is correct (nothing). Risk: a rationale can say "net value is not positive" when the data cannot show the net value.

Not tested: gateway/LLM extraction of paraphrased requests (needs live model calls; time limit), verify/assemble rendering of dashboard vs settled counts, superseded citations in evidence_refs, end-to-end pipeline.
