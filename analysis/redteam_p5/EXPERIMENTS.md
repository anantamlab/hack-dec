# Phase 5 experiment log

Date 2026-12-13. All times use IST (`+05:30`). The review used build `33eeb8b` with harness-v2. Run commands used the repository Python virtual environment.

## 09:52–09:55 · Scope and isolated runs

- Read the task, run contract, red-team list, integration reports, and JSON guide. Checked the dev and holdout IDs for overlap. Inspected only allowlisted per-case traces and checkpoints.
- Used `analysis/redteam_p5/` for scripts and result summaries. Kept the SQLite copies, request subsets, and test configurations under `C:/Users/arsat/.hack-dec/redteam_p5/`.
- Wrote live runs and caches under `runs/rt-p5/`. The scripts load the existing credential file through `ORCH_ENV_FILE` and keep credential values out of their reports.

## 09:55–10:00 · Contract checks and clearance-line ablation

From `code/`, ran the two arms twice. The second repeat changes the run ID from `-1` to `-2`.

```bash
PYTHONDONTWRITEBYTECODE=1 .venv/Scripts/python.exe ../analysis/redteam_p5/live.py control rt-control-1 case_456 case_581 case_25 case_595
PYTHONDONTWRITEBYTECODE=1 .venv/Scripts/python.exe ../analysis/redteam_p5/live.py clearance rt-clearance-1 case_456 case_581 case_25 case_595
```

- Both creative compliance cases funded in all four runs. `case_25` funded in zero of two control runs and one of two ablation runs. `case_595` funded in all four runs and named the other city in one control run.
- Ran the following existing offline tests. Result 154 passed, one expected failure for the `priority_fill` lower-bound fixture.

```bash
PYTHONDONTWRITEBYTECODE=1 .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider --basetemp=../runs/rt-p5/test-tmp tests/test_c_runner.py tests/test_track_b_output.py tests/test_b_llm.py tests/test_tools_layer.py tests/test_d_verify.py tests/test_a_solver.py tests/test_z3_oracle.py tests/test_c_media.py tests/test_loop_final_mode.py
```

## 10:00–10:06 · Instruction-like text, solver replay, and operator guidance

- Ran `fixtures.py <arm> 1` for `clean`, `copy`, `reason`, and `brief`. Each arm used dev cases `case_55` and `case_83`. All six altered runs matched the control allocations and limits.
- Replayed all affected placement solve calls against the recorded registration and judgment history. The solver matched the trace in all 11 affected calls. Passing only the creative judgment type changes all 11 allocations. Z3 agrees with the original incorrect allocations.
- Tested the Phase 4.5 cents expression against its prior form in memory. The $10.01 fixture switches between two $10 allocations. None of 200 integer-mode fixtures changes.
- Ran the operator prompt arm three times with `case_25` and sample stress-test control `case_08`. Each `case_25` run funded $65. Each `case_08` run funded $82. All six rows passed harness-v2.

```bash
PYTHONDONTWRITEBYTECODE=1 .venv/Scripts/python.exe ../analysis/redteam_p5/live.py operator rt-operator-1 case_25 case_08
```

## 10:06–10:12 · Physical cutoff, resume, and output evidence

- Ran `fixtures.py <arm> 1 --case <id>` for `full` and `pruned` on `case_03` and `case_35`. Each pair used a separate SQLite copy. Pruned copies contained zero withheld rows at the subject cutoff and matched both allocations.
- Hard-killed an offline runner subprocess at a marked checkpoint. Resume and reversed order produced the expected attempt counts. Replacing image bytes under the same path reproduced stale-row reuse.
- Tested media and verifier behavior with disjoint segments, the wrong delivery, an out-of-range timestamp, and a missing observation. Replayed two real dev submissions and confirmed their legal alternatives passed unchanged.
- Scanned existing and new output, trace, and report files. The phone-pattern matches were display intervals. The privacy scan found absolute local profile paths in run metadata and report files. No final archive or staging directory existed.

From the repository root, run the offline probes with the commands below. `fresh_verify.py` uses the recorded clean fixture run.

```bash
export PYTHONDONTWRITEBYTECODE=1
code/.venv/Scripts/python.exe analysis/redteam_p5/evidence.py
code/.venv/Scripts/python.exe analysis/redteam_p5/solver_replay.py
code/.venv/Scripts/python.exe analysis/redteam_p5/boundary.py
code/.venv/Scripts/python.exe analysis/redteam_p5/fresh_verify.py
code/.venv/Scripts/python.exe analysis/redteam_p5/media_trace.py
code/.venv/Scripts/python.exe analysis/redteam_p5/submission_scan.py
```

## Live usage

| Group | Case-runs |
| --- | ---: |
| Control and clearance line | 16 |
| Instruction-like annotation | 8 |
| Operator guidance | 6 |
| Physical cutoff pair | 4 |
| Total | 34 |

Run usage totals show 297 recorded calls and $0.17241746 at the placeholder price table. Spend excludes earlier phase runs.
