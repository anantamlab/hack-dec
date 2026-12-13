# Baseline B0 reports (historical)

Records of the baseline run `b0-full-muse-01` (2026-12-12, prompt `b0.3`, evaluator harness-v1, all 500 scored cases). Do not edit them.

| File | Content |
| --- | --- |
| `evaluation.md` | One harness-v1 verdict for each case: 438 pass, 61 pass with warnings, 1 fail |
| `usage_report.md` | Tokens and estimated cost of the run |
| `contingency_b0.json` | Run sessions, commits, output hash and notes |

- **Origin:** these files were `code/evaluation/evaluation.md`, `code/evaluation/usage_report.md` and `code/evaluation/contingency_b0.json`. Phase 5.5 moved them here without a change of content. The tag `baseline-b0` (commit `3ed4bf6`) has the same bytes at the old paths. Older records name the old paths.
- **Reason:** `python main.py report --run-id ID` writes `code/evaluation/usage_report.md`, and the final reports belong in `code/evaluation/`. A new report cannot replace these records now. The two paths in `code/evaluation/` are empty files again, as in the challenge starter.
- **Holdout:** `evaluation.md` has verdicts for the 200 cases that became holdout cases after this run. See `../HOLDOUT_EXPOSURE.md`.
- **Paths:** the header of `evaluation.md` holds absolute paths of the development machine.
