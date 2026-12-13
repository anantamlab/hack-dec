# Phase 4.5 — statsmodels vs existing statistics: REPORT

**Decision: REJECT** (not runtime, not test-only). Keep the existing `calc/stats.py` (pure Python), `calc/testplan.py` and the SciPy test oracle.
No agent-visible change; no live run. Evidence: dev cases (300), 37 samples and independent fixtures only. Holdout not used.

## 1. Use and need (p4.1 dev traces, request text)

| Measure | Run 1 | Run 2 |
| --- | --- | --- |
| `calc` calls | 347 | 311 |
| `wilson_interval` / `bounded_audit` calls | 0 / 0 | 0 / 0 |
| `plan_test` calls | 11 | 11 |
| Cases with an analyzed comparison | 58 | 58 |
| Output rows with statistical wording | 1 ("directional") | 0 |

| Operation | Dev requests that ask for it (of 300) | In code? |
| --- | --- | --- |
| Two-proportion z / Fisher exact | 0 | not needed; SciPy has `fisher_exact`, `boschloo_exact` |
| Newcombe difference interval | 0 | no; 12 lines on `wilson_interval` if ever needed |
| Power / MDE | 0 | no |
| Sample size per arm | 8 (all give dollars per arm, e.g. case_91 "$24 of media per arm") | `plan_test` arithmetic is sufficient |
| Multiple-comparison correction | 0 | no |
| Cost per outcome (ratio) | 6 explicit (case_76, case_189, case_389, case_429, case_431, case_470) | yes: `calc ratio`, `cell_metrics` |

## 2. Would statistics change a verdict? (58 dev-only comparisons; 38 holdout-linked skipped)

| Measure | Value |
| --- | --- |
| Primary arm difference significant (exact conditional binomial, equal spend) | 38 / 58 |
| Primary not significant | 20 / 58 (e.g. case_126, case_249, case_536) |
| Secondary difference significant (Fisher; pooled z) | 0 / 58; 0 / 58 |
| p4.1 harness-v2 correct, significant group | 38 / 38 (run 1), 38 / 38 (run 2) |
| p4.1 harness-v2 correct, not-significant group | 20 / 20 (run 1), 20 / 20 (run 2) |

The data's decision rule is point estimate against exact limits. p4.1 is already correct on every comparison case. A significance hedge can only move the agent away from the oracle.

## 3. Numerical correctness (independent fixtures, `numeric_check.json`)

| Check | Result |
| --- | --- |
| Existing `wilson_interval` (default z=1.96) vs Newcombe 1998 Table I (4 rows) | equal at 4 dp |
| Existing vs statsmodels `proportion_confint(wilson)`, all k <= n <= 400 | max diff 3.3e-16 |
| Exact coverage, Wilson vs Wald (20-point grid) | min 0.904 vs 0.096; mean 0.944 vs 0.744 |
| Pooled z (SciPy normal) vs `proportions_ztest` | max z diff 0.0 |
| Exact type-I error at 0.05, small unequal arms | pooled z up to 0.066; Fisher up to 0.033 |
| Small-count disagreement, 5/12 vs 1/14 | z p 0.037, Boschloo 0.045, Fisher 0.065 |
| Newcombe (numpy) vs textbook and `confint_proportions_2indep(newcomb)` | equal; max diff 4.4e-16 |
| Power per arm, corrected formula vs `NormalIndPower` | equal (95.77, 423.73, 3788.3); MC power 0.80 |
| Holm / BH (numpy, SciPy) vs `multipletests` | equal |
| Equal-spend count test `binomtest` vs `test_poisson_2indep(exact-cond)` | equal |

Assumption notes: zero cells (0/20, 0/275 vs 0/220) are handled by Wilson and Fisher; the pooled z-test is anti-conservative below about 15 per arm; 16 of 58 comparisons have impressions that differ by more than 5 % (spend is equal, so per-spend count tests stay valid).

## 4. Cost

| Item | Value |
| --- | --- |
| Pin tested | statsmodels 0.15.0 (+ patsy 1.0.3, formulaic 1.2.2, narwhals 2.31.0, interface-meta 2.0.1, wrapt 2.5.2) |
| Licence | BSD-3-Clause |
| Install size | +67 MB site-packages (statsmodels 42 MB); pandas already present via ortools |
| Cold import of the used submodules | 7.4 s (busy OneDrive disk) |
| Network / weights | none |

## 5. Committed

- `code/tests/test_a_recipes.py::test_wilson_default_z_matches_newcombe_1998_table`: 4 published intervals, no library oracle; covers the default z path the `calc` tool uses.
- `code/DEPENDENCIES.md`: the scipy row said `calc/stats.py` uses SciPy. It does not; SciPy serves the evaluator MILP and the test oracle.
- Scripts and JSON in this folder. statsmodels is not in any requirements file.

## 6. Limitations and open risks

- Keyword scans of request text can miss paraphrases; 0 hits across the statistical keyword groups in 337 requests.
- The holdout may contain a request for an interval or a power estimate. The dev split is stratified by archetype, so this is unlikely. If such a case appears, add the Newcombe or power formula (verified here) behind the `calc` tool, not statsmodels.
- The power fixture shows that hand formulas can be wrong by a factor of 2. If a power or MDE operation is ever added, use statsmodels as a test-only oracle at that time.
