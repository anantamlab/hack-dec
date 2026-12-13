# Architecture records (historical design proposals)

**These files are the design records of Phase 2 (2026-12-12). They are not the description of the current build.** The current solution documentation is [`code/README.md`](../code/README.md) and [`code/CONTRACTS.md`](../code/CONTRACTS.md). The official challenge documentation is [`README.md`](../README.md), [`problem_statement.md`](../problem_statement.md), [`AGENTS.md`](../AGENTS.md) and [`SUBMISSION.md`](../SUBMISSION.md).

The files are kept unchanged as records. Do not update them to follow the code.

## Files

| File | Content | Status |
| --- | --- | --- |
| [`candidate_architectures.md`](candidate_architectures.md) | Candidate designs, comparison, selection | Historical |
| [`review_packet.md`](review_packet.md), [`review_packet_v2.md`](review_packet_v2.md) | Packets given to the independent reviewers (v1, v2) | Historical; superseded by v3.1 |
| [`independent_review.md`](independent_review.md), [`independent_review_astra_raw.md`](independent_review_astra_raw.md), [`independent_review_astra63_raw.md`](independent_review_astra63_raw.md) | Independent reviews; the `_raw` files are the reviewers' output | Historical; verbatim |
| [`review_resolution.md`](review_resolution.md), [`owner_feedback_resolution.md`](owner_feedback_resolution.md) | Resolution of the reviews and of the owner feedback | Historical |
| [`final_architecture.md`](final_architecture.md) | Architecture v3.1, the design that Phase 3 started from | Superseded where it differs from `code/README.md` |
| [`implementation_dag.md`](implementation_dag.md) | Phase 3 plan and the hour-based execution plan (section 7) | Historical plan |
| [`decision_log.md`](decision_log.md) | Phase 2 decisions | Historical |
| [`tooling_report.md`](tooling_report.md) | Phase 2 library selection | Superseded by `code/DEPENDENCIES.md` |
| `investigation/` | Scripts and outputs that reproduce the evidence of the reviews | CI runs `inv_09` and `inv_10` (`.github/workflows/architecture.yml`) |

## Main differences between the Phase 2 design and the current build

| Phase 2 design (v3.1) | Current build | Record |
| --- | --- | --- |
| No model named (the Phase 3 contract then chose `subq-savant-1.4`) | Measured runs use `muse-ember-1.1`; `subq-savant-1.4` returned HTTP 429 | `code/CONTRACTS.md` section 1, `code/configs/muse-ember.toml` |
| ScaleDown advisor in the pipeline (hints only) | Off by default; no measured effect | `analysis/audit_b0/ablation/REPORT.md`, `analysis/autoresearch/track-d/EXPERIMENTS.md` |
| Claim records (K) | Not built; citations are checked by id, visibility, surfacing and required ids | `code/CONTRACTS.md` section 6 |
| Blind omission audit | Off | `code/CONTRACTS.md` section 6 |
| Tool set with `get_cell_evidence`, `reconcile_obligations` and others | 8 tools; the dossier holds the complete visible evidence of a case | `code/README.md`, section Tools; `code/CONTRACTS.md` section 6 |
| Phase 2 library selection (`tooling_report.md`) with `openai`, `anthropic`, `tenacity`, `rapidocr`, `rapidfuzz`, `pydantic-settings` | These were removed in Phase 3; never imported | `code/DEPENDENCIES.md` |
| One evaluator | Evaluator versions 1, 2 and 2.1 (default) | `code/README.md`, section Evaluation |
| CP-SAT model for `solve_allocation` | Greedy fill, exact greedy, or CP-SAT for coupled cells | `code/README.md`, section Solver |

This table lists the main points only. For every other point the code and `code/README.md` apply.

## Notes on the records

- The reviewer records (`independent_review*.md`) hold absolute local links of the machine where the review ran. These links do not open in another checkout. The targets are the files of the same name in this folder, `../problem_statement.md`, `../SUBMISSION.md` and `../dataset/`. The text is kept verbatim.
