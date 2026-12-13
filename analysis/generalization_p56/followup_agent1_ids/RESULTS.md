# Phase 5.6 follow-up, Agent 1: id and brief-format dependency

Repro (offline, no LLM, about 10 s): `code/.venv/Scripts/python.exe analysis/generalization_p56/followup_agent1_ids/ids_followup.py` -> `results.json`.
Scope: 300 dev case_ids (analysis/audit_b0/split.json) + 37 samples = 337 cases. Holdout rows are removed before any transform.
Record: the earlier agent2_overfitting run used all 500 request inputs, holdout inputs included.

## Primary cause per case (first that applies: brief_parse > metrics > eligibility > wrong_allocation > tie > list_order)
| variant | unchanged | brief_parse | metrics | eligibility | wrong_allocation | tie | list order only | errors |
|---|---|---|---|---|---|---|---|---|
| opaque_all (`ad-Qx123`) | 0 | 337 | 0 | 0 | 0 | 0 | 0 | 0 |
| opaque, `campaign_N` kept | 175 | 0 | 4 | 0 | 0 | 133 | 25 | 0 |
| opaque + test-only brief regex patch | 182 | 0 | 3 | 0 | 0 | 134 | 18 | 0 |
| renumber (`prefix_M`) | 182 | 0 | 3 | 0 | 0 | 134 | 18 | 0 |

- All 337 opaque differences come from the brief loader (gateway/__init__.py:244). With the brief loaded, opaque = renumber.
- Labels `**Total budget**`/`**Testing allowance**` are in 30/30 briefs; `Campaign ID**` in 30/30.
- Metrics diffs (case_107, 412, 457, 565): one cell each, fields delivery_ids/primary/qualifying_outcomes/secondary. A selection inside calc/metrics.py depends on id text order. Root cause not traced (time limit).

## Legality of allocation diffs (tie + eligibility + wrong_allocation, per objective; base-run constraints)
Renumber: 162/162 legal cells only, 162/162 no negative headroom (budget, scope caps, ad limits, groups, at-most-k, linear), 162/162 within budget, 162/162 equal objective_exact and total. Opaque variants: same, 161/161 and 162/162.

## Verdict
| dependency | verdict |
|---|---|
| `campaign_\d+` + `Campaign ID**` (gateway:244) | input contract: problem_statement.md:71 says use `campaign_id` from the fixed dataset; all 30 briefs match. Silent drop is the only weakness. |
| `**Total budget**`/`**Testing allowance**` (gateway:257) | input contract of the fixed briefs (30/30) |
| `ad_\d+` (obligations:44, verify:49), DATASET_ID_RE (verify/_index.py:11) | match the fixed dataset id form; not exercised by this offline test |
| tie-break by id text (solver:347, 538) | harmless: equal objective, legal |

Submission risk on the final dataset: none from ids. The final run uses the provided dataset; ids and brief format are fixed.

## Recommendation
Keep. Optional, low risk: log a warning when a brief file does not match gateway:244. Do not change regexes before the deadline.
