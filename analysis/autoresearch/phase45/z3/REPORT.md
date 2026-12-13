# Phase 4.5 · Z3 as an independent constraint oracle · REPORT

Decision: **TEST-ONLY**. Z3 is a dev dependency and an independent oracle in the tests. CP-SAT stays the authority. No runtime unsat-core flag. One CP-SAT objective bug found by Z3 is fixed (cents units with blocks); it does not change any p4.1 dev or sample result.

Branch `phase45/z3` from main @2e8384a (p4.1). Offline only: no LLM call, no live run, no holdout case (split filter on; 0 holdout traces met). Evaluator files unchanged. Log: `EXPERIMENTS.md`.

## 1. Gaps in p4.1 traces (dev + samples)

Runs: int-p41-{1,2}-d (300 dev cases each), int-p41-{1,2}-s (37 samples), cmp-p41-{1,2,3}, int-rep581-{1..5} (`trace_gaps.py`, `trace_gaps.json`).

| Gap | Count |
| --- | --- |
| `solve_allocation` result `infeasible` | 0 / 784 |
| CP-SAT result without optimality proof (timeout, inexact objective) | 0 / 64 |
| Solver result that violates a registered constraint (Z3 Fraction check) | 0 / 784 |
| Wrong `infeasible` (Z3 sat, solver infeasible) | 0 / 784 |
| Contradictory binding obligation set (Z3 unsat) | 0 / 784 |
| Clause dropped without a message | 0: rejections are reported to the model (int-p41-1-d: 60 rejected, 12 superseded, 6 withdrawn); unknown cells are rejected at registration; `REDUNDANT_AD_LIMIT` rejects a GroupCap only when its cap is >= the in-force limit that the solver applies anyway (44 of 60 rejections) |

`case_581` (the p4.1 `ORACLE_REGRET` fail) replays with full agreement. This agrees with the integration report: an abstention, not a solver fault.

## 2. Z3 cross-check of CP-SAT

`code/tests/z3_oracle.py`: exact rationals; allocations are integer multiples of 1/u dollars. Shared with the solver: the per-cell legality filter and the per-cell objective coefficient. Re-derived independently: budget, scope caps, in-force ad limits, group caps (latest effective version per family), blocks, at-most-k, linear clauses; optimum (`z3.Optimize`) or lexicographic maximum for the fill objectives.

### Real p4.1 calls (offline replay, `replay_traces.py`, `replay_metrics.json`)

The replay rebuilds each case and calls `register_obligations`, `record_judgments` and `solve_allocation` through `CaseTools` with the traced arguments. Fidelity: 707/707 registrations, 506/506 judgment batches and 784/784 solve results equal the live trace.

| Measure | Result |
| --- | --- |
| Solve calls (dev / sample) | 784 (711 on all 300 dev cases / 73 on 37 samples) |
| Method | greedy_exact 713, cp_sat 64, greedy_fill 7 |
| Feasibility agreement | 784 / 784 |
| Optimum (or lexicographic vector) agreement | 784 / 784 |
| Constraint violations in solver vectors | 0 |
| Unit | whole dollars in 784 / 784; the cents model gives the same optimum in 780 / 780 optimising calls |
| After the fix (section 4) | 784 / 784 solve results still equal the live trace; agreement unchanged |
| Z3 time per call | median 0.047 s, max 8.5 s (shared machine), 120 s total |

Dev inputs: 0 of 337 dev + sample budgets, 0 of 792 ad limits and 0 of 646 scope caps carry cents (whole tables). Cents units appear only if an obligation states cents.

### Randomised and adversarial fixtures (`fixtures.py`, `fixtures_metrics.json`)

8 families (mixed, tight budgets, cents, blocks vs caps, at-most-k, `>=`/`=`/negative-coefficient linear, ties, empty feasible set) × 50 cases × 5 objectives = 2000 calls.

| Class | Before fix | After fix | Dev occurrence |
| --- | --- | --- | --- |
| Agree (incl. 73 agreed infeasible) | 1976 | 1992 | – |
| CP-SAT block weight wrong in cents units | 4 | 0 | 0 (no cents) |
| Fill rule says `infeasible`, Z3 finds a feasible vector (`>=`/`=` clause checked after the fill) | 8 | 8 | 0 (no `>=`/`=` clause) |
| Fill rule differs from the lexicographic maximum (negative-coefficient clause; a documented convention, not counted as a disagreement after reclassification) | 12 | 20 of 203 non-downward-closed fill calls | 0 (no negative coefficient) |
| Cents optimum above the whole-dollar optimum (fractional clause coefficient) | 15 | 15 | 0 / 780 |

Dev linear clauses: 2 binding in 600 dev runs (case_296, case_36), both `<=` with coefficient 1.

## 3. Contradiction detection

7 contradiction fixtures with a known minimal conflict set (lower bound vs ad limits, vs budget; `=` vs block price; `>=` vs group cap; two lower bounds vs at-most-1; lower bound vs scope cap with irrelevant clauses; lower bound on an excluded cell).

| | Names the conflict set |
| --- | --- |
| Current solver output (`status=infeasible`, `binding`, `excluded`) | 0 / 7 |
| Z3 unsat core (`assert_and_track`, `core.minimize`) | 7 / 7 exact minimal sets, 9–24 ms each |

Z3 cores are more useful, but no real dev call is infeasible (0 / 784). A runtime explanation would add a schema field and code for a path dev never reaches, so it is not added. `z3_oracle.core` stays available for tests.

## 4. Change to the solver (CP-SAT stays the authority)

`code/orchestrate/solver/__init__.py` `_cp_sat`: in cents units (u = 100) the objective counted divisible cells per cent but a block per block in dollars. A block weighed 100 times too little, and CP-SAT could return a suboptimal vector with `proved_optimal=true` (fixture `cents#28`: 3.69 vs 4.03). Fix: the block coefficient is multiplied by `u`. Regression test `tests/test_a_solver.py::test_block_keeps_its_weight_in_cents_units` fails 2/2 without the fix and passes with it. No p4.1 dev or sample call uses cents, so agent-visible behaviour on dev is unchanged (784/784 equal). No live run is needed.

## 5. Tests and dependencies

- `code/tests/z3_oracle.py` (oracle) and `code/tests/test_z3_oracle.py`: 5 tests + 1 strict xfail (fill rule with a `>=` clause; documents the known limitation). `pytest.importorskip("z3")`, so a runtime-only install still runs the rest.
- `code/requirements-dev.in`: `z3-solver>=4.13`; `requirements-dev.txt` adds only `z3-solver==5.5.0.0`. `code/DEPENDENCIES.md` updated. Runtime `requirements.txt` unchanged.
- Licence: z3-solver MIT (package METADATA). No weights, no network at run or test time.
- Size: wheel 17.7 MB (win_amd64), 40.3 MB (manylinux x86_64); 22 MB installed. `import z3` 0.95 s cold. Test-file time 17 s.
- Full suite on this branch (`pytest -q -m "not live"`): 775 passed, 11 skipped, 1 xfailed, 1 failed (`test_all_88_media_files_open`, its 60 s time budget under machine load: 104 s; it passes alone in 8.7 s; no media code changed).

## 6. Limitations and open risks

- The oracle shares the legality filter and the objective coefficients with the solver. A fault there is not found by this check (the brute-force property tests and `verify` cover them separately).
- Fill objectives with `>=`/`=` clauses can report a wrong `infeasible` (8/2000 fixtures, 0 dev). Fix only if a real case needs it: run CP-SAT with a lexicographic objective when a clause is not downward closed.
- The whole-dollar convention can lose value against cents when a clause has a fractional coefficient (15/2000 fixtures, 0 dev). It is the documented convention; not changed.
- Z3 `Optimize` time grows with large integer ranges (cents, many cells); the dev maximum is 6 cells.

Reproduce: `code/.venv/Scripts/python.exe analysis/autoresearch/phase45/z3/replay_traces.py <runs dir> replay_all.json <run ids>` (8–17 min; output 470 KB, not committed), then `summarise_replay.py replay_all.json replay_metrics.json`; `fixtures.py fixtures.json 400` (about 5 min), then `summarise_fixtures.py`.
