# Analysis and research records

**These files are research and evaluation records.** Each record is true for its own build and date. They are not the description of the current build: that is [`code/README.md`](../code/README.md). The files are append-only records: add a new record; do not rewrite an old one.

The folder is in the repository only. It is not in `code.zip`.

## Index

| Path | Phase | Content |
| --- | --- | --- |
| `dataset_analysis.md`, `schema_map.md`, `metric_catalog.md`, `constraint_catalog.md`, `request_taxonomy.md`, `edge_cases.md` | 1 | Dataset study |
| `analysis_scripts/`, `raw/` | 1 | Read-only study scripts ([index](analysis_scripts/README.md)) and their raw outputs |
| `baseline_b0/` | 3 | Reports of the baseline run B0 (moved from `code/evaluation/` in Phase 5.5, content unchanged) |
| `HOLDOUT_EXPOSURE.md` | 5.5 | Each known use of holdout data: access, evaluator validation, agent evaluation, influence on the agent |
| `audit_b0/` | 4 | Independent audit of baseline B0: protocol, mechanical oracle, blind semantic review, ScaleDown ablation, harness-v2 report |
| `audit_b0/split.json`, `audit_b0/SEALED_MANIFEST.json`, `audit_b0/seal.py` | 4 | Development and holdout split (300 / 200) and the hashes of the sealed holdout labels. The labels are outside the repository |
| `autoresearch/CHARTER.md`, `autoresearch/track-a` to `track-d`, `autoresearch/integration/` | 4 | AutoResearch tracks (evidence, output, safety, optimisation) and the integrated build p4.1 |
| `autoresearch/phase45/` | 4.5 | Open-source capability studies: PaddleOCR, Faster Whisper, PySceneDetect, statsmodels (all rejected) and Z3 (test-only) |
| `redteam_p5/` | 5 | Red-team findings, fixes, independent reviews, freeze readiness, freeze-preparation regression |
| `harness_v21/` | 5 | Evaluator version 2.1: experiment record and scripts |

## Latest records

- Results of the current build: `redteam_p5/freeze_prep/EXPERIMENTS.md`.
- Freeze criteria and accepted risks: `redteam_p5/FREEZE_READINESS.md`.
- Evaluator: `audit_b0/harness_v2/REPORT.md`, `harness_v21/EXPERIMENTS.md`.

## Rules for these records

- **Holdout:** since the split (start of Phase 4), no record uses a case-level holdout result to tune the agent or for a stop decision. Two agent changes of Phase 4 answer defect classes that the B0 audit found on holdout cases only (`HOLDOUT_EXPOSURE.md`, section 4). Scripts take the case ids from `audit_b0/split.json`. Three records hold holdout results by design: the B0 audit, the B0 report, and the validation of harness-v2 against the sealed labels (`audit_b0/harness_v2/REPORT.md`, last section), which corrected one evaluator defect (`case_642`). `baseline_b0/evaluation.md` holds the harness-v1 verdicts of B0 for all 500 cases. `HOLDOUT_EXPOSURE.md` lists each known use of holdout data.
- **Raw outputs** (`*.log`, `raw/`, `*.json` results) are kept as the tools wrote them. Some hold absolute paths of the development machine. The helper scripts (`*.sh`, some `*.py`) also hold such paths; change the path variables before you run them on another machine.
- **Run folders:** the records name run ids (for example `b0-full-muse-01`, `p5-int-1-d`). The run folders are under `runs/` on the development machine. They are not in version control.
- **Removed input:** `code/tests/data/b0_v1_subset.json` was removed in Phase 5.5 because it held one holdout row. Its 15 development rows are `code/tests/data/b0_dev_subset.json`. `harness_v21/snapshot_v1_v2.py` now reads the development file. `harness_v21/make_dev_fixture.py` is a one-time record: its input stays in the git history (commit `b72e6d3`) and is not needed again.
