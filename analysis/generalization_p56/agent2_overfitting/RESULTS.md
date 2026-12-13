# Phase 5.6 Agent 2: overfitting analysis

Repro (offline, no LLM, about 2 min): `python analysis/generalization_p56/agent2_overfitting/invariance.py`
-> `invariance_results.json`. Tie check: `python analysis/generalization_p56/agent2_overfitting/debug_one.py`.
Pipeline under test: gateway `Dataset.sandbox` -> `calc.metrics.cell_metrics` -> `solver.solve(obligations=[])`
for objectives min_blended_cost, max_projected_outcomes, max_total_spend, all 500 dev requests.

## Invariance (500 cases)
| variant | exact same | same, list order ignored | differs | errors |
|---|---|---|---|---|
| row-order shuffle (all sqlite tables + CSV) | 500 | 500 | 0 | 0 |
| id renumber (prefix_N kept, N permuted) | 260 | 286 | 214 | 0 |
| renumber + shuffle | 282 | 315 | 185 | 0 |
| opaque ids (`ad-Qx123`) | 0 | 0 | 500 | 0 |

- Renumber: metrics are invariant. All allocation diffs are equal-objective ties (204 max_total_spend,
  23 min_blended_cost, 23 max_projected_outcomes; objective value and total unchanged in every case).
  Ties break by lexicographic scope_id/ad_id (solver/__init__.py:347, 538). Oracle grades by regret, so no score effect.
- Opaque ids: `brief_budget` becomes None in 500/500 (0 of 30 briefs load). Cause: gateway/__init__.py:244.

## Suspects
| file:line | what | verdict |
|---|---|---|
| gateway/__init__.py:244 | brief needs `**Campaign ID**` + `campaign_\d+`; else brief dropped silently | overfit (format); silent |
| gateway/__init__.py:257-260 | `**Total budget**`/`**Testing allowance**` markdown labels | overfit to brief template |
| obligations/__init__.py:44, verify/__init__.py:49 | `ad_\d+` id grammar for span/timestamp binding | overfit (id format) |
| verify/_index.py:11 | DATASET_ID_RE closed list of prefixes `_\d+` | overfit (id format), degrades to "unknown id" |
| solver/__init__.py:347,538 | id-lexicographic tie-break | legitimate (deterministic), not stated in problem |
| gateway/__init__.py:131 | snapshot roles by reported_on, never by report_id | legitimate |
| v2.py:49 BOUNDED_RE, v2.py:181 DIM_WORDS | English keyword lists for evaluator | unclear: phrasing-dependent evaluator |
| oracle_v2/evidence.py:27, v2.py:170 | latest row tie-break by report_id string | evaluator ordering assumption; 0 same-date conflicts in dev data (latent) |
No hardcoded case ids, amounts or dates in production logic (hits are comments/docstrings only).
