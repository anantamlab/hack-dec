# Phase 4.5 — statsmodels: experiment log

Branch `phase45/statsmodels`, base `main @ 2e8384a` (build p4.1). Own venv `code/.venv` (worktree), Python 3.11.
Holdout protection: every script loads `analysis/audit_b0/split.json` and keeps dev cases (and the 37 samples) only.
Comparisons linked to any holdout case are skipped. No holdout trace was read. No live run was made.

## 2026-12-13 08:00 IST — E1: what statistics does the agent use? (traces)

- Hypothesis: the agent uses the statistical calc operations (`wilson_interval`, `bounded_audit`) and needs more (tests, power).
- Setup: `trace_usage.py` reads the p4.1 dev traces `int-p41-1-d`, `int-p41-2-d` (300 dev cases each). It counts tool calls and `calc` operations, and it scans `output.csv` for statistical words.
- Command: `python analysis/autoresearch/phase45/statsmodels/trace_usage.py > trace_usage.json`
- Result (run 1 / run 2): `calc` 347 / 311 calls. `projection_floor` 149 / 136, `difference` 68 / 51, `ratio` 38 / 21, `rate` 24 / 31, `net_value` 30 / 31. `wilson_interval` 0 / 0. `bounded_audit` 0 / 0. `plan_test` 11 / 11. 106 cases have `comparisons_json`; 58 have an analyzed comparison. Statistical words in output rows: 1 ("directional") / 0.
- Finding: `calc/stats.py` does not import SciPy. `wilson_interval` is pure Python. SciPy is a test oracle (`tests/test_a_recipes.py`) and the evaluator MILP only. `code/DEPENDENCIES.md` said otherwise; corrected.
- Decision: the agent reports comparisons as point estimates (counts, cost per outcome, rate vs limit). It never asks for an interval.

## 2026-12-13 08:05 IST — E2: what do the requests ask for? (request text)

- Setup: `request_needs.py` matches keyword groups in the dev request rows (300) and the 37 samples.
- Result (dev / sample): significance or p-value 0 / 0; confidence or uncertainty 0 / 0; power or MDE 0 / 0; multiple comparisons 0 / 0. "Per arm" sizes 8 / 2, and all are dollar amounts given by the request ("at least $24 of media per arm", case_91, case_113, case_153, case_182, case_233, case_374, case_446, case_598; sample case_636). Test prices 11 dev cases. Cost-per-outcome wording 6 dev cases (case_76, case_189, case_389, case_429, case_431, case_470); `calc ratio`/`cell_metrics` already cover it.
- The worked sample `decision_rule` in `dataset/output_json.md` is a point-estimate rule ("lowers cost per fulfilled first order and uninstalls stay at or below 10%").
- Decision: no dev request needs a two-proportion test, Fisher, Newcombe interval, power, sample size from power, or a multiple-comparison correction.

## 2026-12-13 08:10 IST — E3: how much signal do the dev comparisons carry? (dataset, SciPy only)

- Setup: `comparison_power.py`. 98 comparisons; 38 link to a holdout case and are skipped; 58 dev-only. Per arm: sum of latest outcome counts for the case's `success_event`, sum of the latest secondary numerator/denominator.
- Primary (equal spend in all 58): exact conditional binomial on counts. p < 0.05 in 38 / 58. Not significant in 20 (case_126, case_192, case_216, case_241, case_249, case_268, case_376, case_379, case_388, case_391, case_455, case_456, case_536, case_58, case_612, case_639, case_71, case_78, case_86, case_93). Smallest arm totals: 16 vs 27 outcomes.
- Secondary: Fisher p < 0.05 in 0 / 58; pooled z p < 0.05 in 0 / 58; z and Fisher agree in 58 / 58. Expected events < 5 in 3 (two have 0/275 vs 0/220). Denominators 107..1008.
- Impressions differ by > 5 % between arms in 16 / 58.

## 2026-12-13 08:15 IST — E4: does the missing uncertainty cost any verdict? (p4.1 harness-v2)

- Setup: `verdict_by_signal.py` groups the p4.1 harness-v2 verdicts of dev cases by E3 groups.
- Result: run 1: 300 / 300 correct; significant group 38 / 38, not-significant group 20 / 20. Run 2: 299 / 300 correct (1 suboptimal, not in a comparison group); 38 / 38 and 20 / 20.
- Decision: there is no harness-measured error for statistics to fix. The decision rule of the data (oracle) is point estimate against exact limits. A statistical hedge in the agent could only move it away from the oracle.

## 2026-12-13 08:16 IST — E5: install, licence, cost

- Command: `uv pip install --python .venv/Scripts/python.exe statsmodels`
- Result: statsmodels 0.15.0, licence BSD-3-Clause (package metadata). Adds statsmodels, patsy 1.0.3, formulaic 1.2.2, narwhals 2.31.0, interface-meta 2.0.1, wrapt 2.5.2 (pandas 3.1.2 is already pinned through ortools). site-packages 397 MB -> 464 MB (+67 MB; statsmodels 42 MB). Cold import of the used submodules 7.4 s on this (busy, OneDrive) disk. Pure Python plus compiled wheels, no network at run time, no weights.

## 2026-12-13 08:20 IST — E6: numerical correctness on independent fixtures

- Setup: `numeric_check.py` (needs statsmodels in the venv). Ground truth: Newcombe 1998a Table I (single proportion), Newcombe 1998b Table II method 10 (difference), Cohen's arcsine power, exact binomial enumeration, Monte Carlo (20 000 draws, seed 7).
- First run did not end in 10 min: `scipy.stats.boschloo_exact` on a 2227 / 2100 table. Restricted Boschloo to n1 + n2 <= 60; rerun 66 s.
- Wilson: existing `wilson_interval` equals the 4 textbook intervals at 4 dp with the default z = 1.96. Existing vs statsmodels `proportion_confint(method="wilson")` for every k <= n <= 400 with the same z: max |diff| 3.3e-16. z = 1.96 vs 1.959964: max shift 9.2e-6. Exact coverage on a 20-point grid (n 10..100, p 0.01..0.5): Wilson min 0.904, mean 0.944; Wald min 0.096, mean 0.744.
- Two-proportion z: SciPy-normal pooled formula vs `proportions_ztest`: max |z diff| 0.0 on 5 fixtures. Exact type-I error at alpha 0.05 (arms 12/14, 20/9, 40/40; p 0.05..0.5): pooled z up to 0.066 (anti-conservative), Fisher up to 0.033 (conservative). Example 5/12 vs 1/14: z p = 0.037, Fisher 0.065, Boschloo 0.045, so the test choice flips "significant" for small counts. SciPy already has `fisher_exact`, `boschloo_exact`, `barnard_exact`.
- Newcombe hybrid score difference interval: 12-line numpy/`wilson_interval` implementation equals both textbook rows (0.0524, 0.3339) and (0.1705, 0.8090) and statsmodels `confint_proportions_2indep(method="newcomb")` (max |diff| 4.4e-16 over 2 170 tables). Exact coverage: Newcombe 0.945..0.991, Wald 0.788..0.946.
- Power: first hand formula missed the factor 2 in the variance of the arcsine difference; it gave 47.9 per arm for 0.65 vs 0.45, statsmodels `NormalIndPower` gave 95.8, and Monte Carlo power at 48 was 0.51. Corrected formula equals statsmodels on 3 fixtures (95.77, 423.73, 3788.3); Monte Carlo power at ceil(n) 0.799, 0.804, 0.800; Cohen's table gives 98 for h = 0.40.
- Holm (numpy) and BH (`scipy.stats.false_discovery_control`) equal `multipletests` holm / fdr_bh on a 5-value fixture.
- Equal-spend count ratio: `scipy.stats.binomtest` equals `test_poisson_2indep(method="exact-cond")` on 3 fixtures.
- Decision: every statsmodels operation that could be relevant has a SciPy or 10-line numpy equivalent that matches to rounding. The single real value of statsmodels was as an oracle that caught a hand-formula error, but no case needs that formula.

## 2026-12-13 08:35 IST — Decision

- REJECT statsmodels as a runtime dependency and as a dev (test-only) dependency. Keep `calc/stats.py`, `calc/testplan.py` and the SciPy test oracle.
- Committed: one library-independent regression test (`test_wilson_default_z_matches_newcombe_1998_table`, 4 published intervals) for the default z path that the `calc` tool uses; the corrected `code/DEPENDENCIES.md` scipy row; these scripts and small JSON results.
- No agent-visible change, so no live run.

## 2026-12-13 08:59 IST — Test suite

- Command: `cd code && .venv/Scripts/python.exe -m pytest -q` (venv also had statsmodels; nothing imports it).
- Result: 770 passed, 13 skipped, 3 failed in 20 min 47 s, with four other agents on the host. The 3 failures are time limits: `test_c_media.py::test_all_88_media_files_open` (104 s against a 60 s limit), a hypothesis deadline in `test_a_solver.py::test_solve_equals_brute_force_random`, and `test_c_runner.py::test_exception_timeout_and_failed_result`. The last two pass when run alone (2 passed, 15 s). None touches `calc/stats.py`. The new Wilson test passes (`tests/test_a_recipes.py`: 17 passed).
