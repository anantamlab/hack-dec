# Evaluation report

Mechanical checks are deterministic (independent recomputation from `dataset/`). Semantic results are model-graded and reported separately; `unverified` means not run.

## Run

- dataset: `..\..\..\..\..\.hack-dec\p56_e2e\dataset`
- harness_version: `2.1`
- output_csv: `..\..\..\..\..\.hack-dec\p56_e2e\runs\e2e-c01_cf_limit\output.csv`
- requests: `..\..\..\..\..\.hack-dec\p56_e2e\c01_cf_limit.csv`
- run_dir: `..\..\..\..\..\.hack-dec\p56_e2e\runs\e2e-c01_cf_limit`

## Summary

| Verdict | Cases | Share |
| --- | ---: | ---: |
| pass | 1 | 100.0% |
| pass_with_warnings | 0 | 0.0% |
| fail | 0 | 0.0% |
| missing | 0 | 0.0% |

## Checks

| Code | Kind | Cases | Meaning |
| --- | --- | ---: | --- |
| - | - | 0 | no finding |

## Runtime and reliability

- cases with a checkpoint: 1; status: {'accepted': 1}
- case failure rate: 0.0%
- runtime_s: 30.76
- wall_total_s: 30.50
- wall_mean_s: 30.50
- attempts_mean: 1.00
- tokens: input 42,733, output 5,887; estimated cost $0.0047

## Verdict per case

| case_id | Verdict | Failures | Warnings | Allocation match | Objective gap | Semantic |
| --- | --- | --- | --- | --- | ---: | --- |
| case_01 | pass | - | - | - | - | unverified |
