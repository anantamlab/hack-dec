# Phase 4.5 · Z3 (slug `z3`) · experiment log

Branch `phase45/z3` from main @2e8384a (build p4.1). Own venv `code/.venv` (Python 3.11, `requirements-dev.txt` + `z3-solver`). Offline only: no LLM call, no live run, no holdout case. Evaluator untouched.

## 2026-12-13 07:58 IST · E0 setup

- Hypothesis: none (inventory). Z3 can act as an independent exact-rational oracle for the CP-SAT allocation model.
- Install: `uv pip install -r requirements-dev.txt z3-solver` → z3-solver 5.5.0.0 (licence MIT, from METADATA), ortools 9.15.6755.
- Size: wheel 17.7 MB win_amd64, 40.3 MB manylinux_2_27_x86_64 (PyPI JSON); 22 MB installed (`site-packages/z3`). ortools is 80 MB installed. No model weights, no download or network at run time. `import z3` 0.95 s cold.

## 2026-12-13 08:05 IST · E1 gaps in p4.1 traces (`trace_gaps.py` → `trace_gaps.json`)

- Hypothesis: some dev trace shows an infeasible or contradictory obligation set, an unproved CP-SAT result, or a solver error.
- Command: `python trace_gaps.py C:/.../wt-audit/runs trace_gaps.json` (runs int-p41-{1,2}-d, int-p41-{1,2}-s, cmp-p41-{1,2,3}, int-rep581-{1..5}; holdout filter on; 0 holdout traces found).
- Result: 0 `infeasible` solve results; 0 CP-SAT results without an optimality proof; 0 solver tool errors. Non-binding registrations are grounding rejections reported to the model (int-p41-1-d: 60 rejected, 12 superseded, 6 withdrawn): 44 `REDUNDANT_AD_LIMIT` GroupCaps (rejected only when the cap is >= the in-force limit, which the solver already applies), date / amount not in a span, span source errors. In case_385 (int-p41-2-d) two LinearAllocationConstraints that restate ad limits were rejected; the solver model still has `ad-limit_317` and excludes `ad-limit_315` ($0) cells. Unknown cell refs are rejected at registration (`client_cells_ok`), so no clause is dropped silently.
- Decision: no real infeasibility to explain; go on to the offline cross-check.

## 2026-12-13 08:15 IST · E2 replay + Z3 cross-check of every p4.1 solve call (`replay_traces.py`)

- Hypothesis: CP-SAT / greedy results agree with an independent Z3 encoding (exact rationals) on feasibility, optimum and constraint satisfaction.
- Setup: `code/tests/z3_oracle.py` shares only the per-cell legality filter (`solver.analyse(...).legal`) and the per-cell objective coefficient with the solver. It re-derives budget, scope caps, in-force ad limits, group caps (latest effective version per family), blocks, at-most-k and linear clauses from the sandbox and the binding obligations. Optimising objectives: `z3.Optimize` maximum. Fill objectives: lexicographic maximum in the same order. The replay rebuilds the case state (`build_state`, media off), surfaces the same ids, and calls `register_obligations`, `record_judgments` and `solve_allocation` through `CaseTools` with the traced arguments.
- Command: `code/.venv/Scripts/python.exe replay_traces.py C:/.../wt-audit/runs replay_all.json <12 run ids>`; `summarise_replay.py replay_all.json replay_metrics.json`.
- Result (before the E4 fix, `replay_prefix.json`): replay fidelity 707/707 registrations, 506/506 judgment batches, 784/784 solve results equal to the live trace. 784 solve calls (711 dev on 300 dev cases, 73 on the 37 samples): greedy_exact 713, cp_sat 64, greedy_fill 7. Feasibility agree 784/784, optimum / lexicographic vector agree 784/784, constraint violations 0. Unit = whole dollars in 784/784; the cents model gives the same optimum in 780/780 optimising calls. Z3 time median 0.047 s, max 8.5 s (machine shared with four other agents), total 120 s.
- Decision: on real cases CP-SAT and Z3 agree totally.

## 2026-12-13 08:20 IST · E3 randomised and adversarial fixtures (`fixtures.py`)

- Hypothesis: fixtures outside the dev distribution (tight budgets, cents, blocks vs caps, at-most-k, `>=`/`=` and negative-coefficient clauses, ties, empty feasible sets) show disagreements.
- Command: `code/.venv/Scripts/python.exe fixtures.py fixtures_prefix.json 400` (8 families × 50 cases × 5 objectives = 2000 calls, seed 20261213).
- Result (`fixtures_prefix.json`): 1976/2000 agree, 73 agreed infeasible. 24 disagreements in 3 classes:
  1. **CP-SAT bug, 4 calls**: in cents units (u = 100) the CP-SAT objective counts divisible cells per unit (cent) but a block per block in dollars, so a block weighs 100 times too little. Fixture `cents#28` (`max_total_spend`): CP-SAT returns a 3.69 total with `proved_optimal=true`; Z3 finds 4.03 (feasible by the Fraction checker). The unit-test generator gave a larger one: budget 15.54, block 13.20; CP-SAT 7.72, Z3 15.54. Affected: `cents#0`, `#8`, `#38` (`max_projected_outcomes`) and `#28`.
  2. **Fill rule, 8 calls**: `priority_fill` / `min_blended_cost` check `>=` and `=` clauses only after the fill and return `infeasible` although a feasible vector exists (Z3 sat). Smallest case: budget 5, order a0,a1, clause `x_a1 >= 5` → fill gives a0 = 5, status infeasible.
  3. **Fill rule, 12 calls**: with a negative-coefficient `<=` clause the fill rule is not the lexicographic maximum (the docstring calls it a fill rule; it is a convention, not an optimum).
- Cents semantics: when every money input is whole dollars the solver uses whole dollars. With a fractional clause coefficient, cents can reach a higher optimum (15/2000 calls; adversarial `3*x0 - x1 <= 1`: 9/5 at dollars, 21/10 at cents). No dev case has such a clause (E2: 0/780).
- One slow call (14.6 s) in a first try was the cold `ortools` import under machine load; repeat solves of the same model take 0.02 s. Imports are now warmed before timing.
- Decision: fix class 1 (small, required for correctness). Classes 2 and 3 do not occur on dev (0 `>=`/`=` clauses, 0 negative coefficients; 2 binding linear clauses, both `<=` with coefficient 1): record as a known limitation with a strict xfail test.

## 2026-12-13 08:28 IST · E4 fix the CP-SAT block weight in cents units

- Change: `code/orchestrate/solver/__init__.py` `_cp_sat`: the block objective coefficient is multiplied by `u`, so both terms count value per 1/u dollar. Regression test `test_block_keeps_its_weight_in_cents_units` (2 objectives): passes with the fix, fails 2/2 without it (checked by stashing the fix).
- Fixtures again (`fixtures.json`): 1992/2000 agree; the 4 class-1 disagreements are gone; only the 8 class-2 calls remain. Replay again (`replay_all.json`, 1039 s under load): 784/784 solve results still equal the live trace, 784/784 agree with Z3, 0 violations; per-call Z3 optimum and status identical to the pre-fix replay (784/784), because every dev call uses whole dollars.
- Agent-visible behaviour on dev: unchanged (no dev call uses cents units), so no live run.

## 2026-12-13 08:30 IST · E5 contradiction detection (unsat cores)

- Hypothesis: Z3 unsat cores name the conflicting obligations better than the current infeasible path.
- Setup: 7 contradictions with a known minimal conflict set (lower bound over ad limits, over budget, `=` vs block price, `>=` vs group cap, two lower bounds vs at-most-1, lower bound vs scope cap with irrelevant clauses, lower bound on an excluded cell). `z3.Solver` with `assert_and_track` per constraint and `core.minimize`.
- Result: the solver returns `status=infeasible`, no allocation and names 0/7 conflict sets (the `binding` list is computed on the zero vector; `excluded` names only per-cell reasons). Z3 cores equal the expected minimal set 7/7, 9–24 ms each.
- Real need: 0 infeasible solve results in 784 p4.1 calls (E1, E2). A runtime explanation would add schema and code for a path that dev never reaches.
- Decision: no runtime flag. Keep the core function in the test oracle.
