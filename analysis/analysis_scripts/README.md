# analysis_scripts

Read-only analysis of the dataset. No script writes under `dataset/`. Every SQLite file opens with `mode=ro`.

Run from the repository root:

    python -P -X utf8 analysis/analysis_scripts/NN_name.py

Set `PYTHONIOENCODING=utf-8` on Windows to avoid cp1252 print errors. Do not use `python -I`: it hides the user site, so PIL is not found.

The `.txt` files in `analysis/raw/` are the redirected standard output of the scripts. `20_archetypes.py` also writes `archetype_labels.json`; the dev/holdout split and the evaluator report read it. These scripts are Phase 1 records (index of all records: [`../README.md`](../README.md)).

| Script | Purpose | Raw output (`analysis/raw/`) |
| --- | --- | --- |
| `common.py`, `evidence.py` | shared loaders; `case_cells` builds visible (scope, ad) cells | – |
| `00_schema_dump.py` | tables, columns, constraints, row counts | `schema_dump.txt` |
| `01_requests_profile.py` | request fields and distributions | `requests_profile.txt` |
| `02_joins.py`, `03_case_structure.py` | join checks and per-case structure | `joins.txt`, `case_structure.txt` |
| `04_question_sentences.py`, `05_request_taxonomy.py` | question sentences and clause flags | `question_sentences_all.txt`, `request_flags.json` |
| `06_temporal.py`, `07_snapshots_metrics.py`, `11_snapshot_patterns.py` | time visibility and snapshot patterns | `temporal.txt`, `snapshots_metrics.txt` |
| `08_sample_outputs_digest.py`, `09_reconstruct_samples.py`, `10_allocation_rule_probe.py`, `22_sample_invariants.py` | rebuild the 37 sample plans | `sample_outputs_digest.txt` |
| `12_edge_case_scan.py`, `13_planner_sensitivity.py` | edge flags and sensitivity | `edge_scan_counts.txt`, `edge_flags.json`, `planner_sensitivity.*` |
| `14_ab_analysis.py` | A/B classification | `ab_analysis.*` |
| `15_media_inventory.py`, `16_video_segments.py`, `17_media_contact_sheet.py` | media and video segments | `media_inventory.json`, `video_segments.txt`, `media_checks/` |
| `18_briefs.py`, `19_sample_citations_and_misc.py`, `20_archetypes.py`, `21_funnel_stats.py` | briefs, citations, archetypes, funnel stats | `archetypes.txt`, `funnel_stats.txt` |
| `23_constraint_claims.py`, `24_quote_check.py`, `25_clause_counts.py` | re-verify numbers and quotes used in the documents | (stdout) |
| `dump_case.py`, `dump_compact.py` | print one case (`dump_compact.py [-q] case_id...`) | (stdout) |
