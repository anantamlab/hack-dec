# Ledgered Autonomous Planner

For each marketing request, a primary LLM agent investigates the case through 8 typed tools and submits a plan. Deterministic code checks the plan and writes the row only when the plan is legal. Code never changes a plan and never writes a row the model did not submit.

**Status (2026-12-13, Phase 5.5):** this document describes the integrated build on `main` after pull request 23, with the Phase 5.5 cleanup of pull request 24: prompt version `p5.0`, evaluator default `harness-v2.1`. The architecture is not yet frozen. The final scored run and the protected holdout evaluation of this build are not done.

## Documentation map

| Kind | Files | Rule |
| --- | --- | --- |
| Official challenge documentation | `../README.md`, `../problem_statement.md`, `../AGENTS.md`, `../SUBMISSION.md`, `../agent_trace_instructions.md`, `../dataset/` | Written by the organisers. Not changed. They win when they disagree with a solution document. |
| Current solution documentation | this file, `CONTRACTS.md`, `DEPENDENCIES.md`, `config.example.toml`, `configs/*.toml` | Describes the code as it is. |
| Historical design proposals | `../architecture/` (index: `../architecture/README.md`) | Phase 2 design records. Superseded where they differ from this file. |
| Research and evaluation records | `../analysis/` (index: `../analysis/README.md`) | Experiment records, raw tool outputs, audits. Each record is true for its own build and date. |
| Development transcript | `../log.txt` | Append-only. |

`../architecture/`, `../analysis/` and `../log.txt` are in the repository only. They are not in `code.zip`.

## Setup

Python 3.11 and [uv](https://docs.astral.sh/uv/) (pip also works).

```bash
cd code
uv venv .venv --python 3.11
uv pip install -r requirements.txt --python .venv          # add requirements-dev.txt for the tests
```

Then activate the environment (`.venv\Scripts\activate` on Windows, `source .venv/bin/activate` on Linux and macOS), or call its Python directly. All paths in the config are relative to the repository root, so the commands are the same on every platform.

Give the API keys as environment variables, or in a KEY=VALUE file outside the repository named by `ORCH_ENV_FILE`. A value in the real environment wins over the file.

```text
MUSE_API_KEY=...          # primary model of the measured runs (configs/muse-ember.toml)
SUBQ_API_KEY=...          # default config, configs/subq-latest.toml, and `evaluate --semantic`
TOKENROUTER_API_KEY=...   # only for configs/deepseek-flash.toml
SCALEDOWN_API_KEY=...     # only when the ScaleDown advisor is turned on (off by default)
```

## Reproduce `output.csv`

From `code/`:

```bash
python main.py --config configs/muse-ember.toml run --requests ../dataset/marketing_requests.csv --run-id repro --output ../output.csv
```

- The command writes `../output.csv` only when every case is accepted. The rows keep the request order.
- Checkpoints, traces and usage go to `../runs/repro/`.
- The models are sampled, so a rerun can give a different legal plan (see [Nondeterminism](#nondeterminism)).

### Commands

| Command | What it does |
| --- | --- |
| `python main.py [--config F] run [--requests F] [--cases a,b] [--run-id ID] [--output F] [--concurrency N] [--partial]` | Runs the agent. `--partial` also writes `output.partial.csv` (debug only). `python main.py` without a subcommand and without `--config` also means `run`. |
| `python main.py resume --run-id ID` | Continues a run. See [Recovery](#recovery). |
| `python main.py evaluate --run-id ID [--requests F] [--harness-version {1,2,2.1}] [--semantic]` | Runs the independent evaluator on a run. Writes `evaluation.md`, `evaluation.json` and `usage_report.md` in `../runs/ID/`. Exit code 1 when a case fails or is missing. |
| `python main.py evaluate --output-csv F --requests F [--report F]` | Evaluates a CSV without a run directory. The default report path is `evaluation.md` in `code/`. |
| `python main.py report --run-id ID` | Writes the usage report of a run to `evaluation/usage_report.md`. The tracked file is an empty placeholder; the B0 report is in `../analysis/baseline_b0/`. |
| `python main.py inspect-case case_01 --requests ../dataset/sample_marketing_requests.csv` | Prints the dossier that the agent sees. |
| `python main.py probe` | Live capability test of the configured model. It tests ScaleDown only when the advisor is on. |
| `pytest -q -m "not live"` | Offline tests (no network, no keys). |
| `python scripts/stage_submission.py --run-id ID` | Stages `../submission-stage/`, builds `../code.zip` and verifies it. |
| `python scripts/redact_transcript.py --out ../transcript-stage ../log.txt [PATH ...]` | Writes redacted copies of transcripts for the submission. The originals stay unchanged. |

`run` exit codes: 0 complete, 2 CSV contract problem, 3 at least one case not accepted. When the requests file name starts with `sample_`, `evaluate` also compares the allocations with `sample_output.csv`.

### Build and check `code.zip`

After `python main.py evaluate --run-id <id>` on the final run, run `python scripts/stage_submission.py --run-id <id>` from `code/`.

- The archive root is the content of `code/`. Extract it into a `code/` folder beside the kickoff `dataset/` folder; the commands above then work unchanged.
- The run adds `evaluation/evaluation.md`, `evaluation/usage_report.md`, the scored traces (`evaluation/traces/`) and the run manifests (`evaluation/run/`).
- The script leaves out virtual environments, caches, `runs/`, the dataset, local `config.toml`, `.env` files and archives.
- It then reads the ZIP and checks: required files, no nested archive, no dataset copy, no configured key value (from `ORCH_ENV_FILE`), no key, token, private-key or email pattern, no absolute local path or user name, one verdict per scored case, the usage report request count, and this README's setup and reproduce command.
- On a violation it prints `file:line: rule` only and exits 1. `--verify ../code.zip` checks an existing archive.
- Run manifests and reports record paths relative to the repository or the working folder, so they do not contain the local profile path.

The tracked `evaluation/evaluation.md` and `evaluation/usage_report.md` are empty placeholders, as in the challenge starter. The stage script replaces them with the reports of the final run. The reports of the baseline run B0 (2026-12-12) are in `../analysis/baseline_b0/`, so a new report cannot replace them.

For the transcript archive, `python scripts/redact_transcript.py --out ../transcript-stage ../log.txt <trace folder>` writes copies with a label at each redaction: `[REDACTED:secret]`, `[REDACTED:credential]`, `[REDACTED:email]`, `[REDACTED:user]`. It prints counts only, scans the copies again, and does not change `log.txt` or a trace. Build `chat_transcript.zip` from the copies, and record the counts in `log.txt`.

## Architecture

### Data flow of one case

1. **Gateway** (`orchestrate/gateway/`). Builds the case sandbox: only the rows visible at `as_of`.
2. **Dossier** (`orchestrate/agent/dossier.py`). Gives the agent the complete visible evidence: request sentences Q1..Qn, brief, scopes, cells with their rows, limits, comparisons, creatives and peers. Code computes the metrics of each cell with exact fractions. Each value gets a ledger id (D1, D2, ...).
3. **Agent loop** (`orchestrate/agent/loop.py`). The primary LLM calls the 8 tools and submits a plan.
4. **Verifier** (`orchestrate/verify/`). A legal plan is accepted unchanged. An illegal plan goes back to the model with the exact violations.
5. **Assembler** (`orchestrate/assemble/`). Builds the 8 CSV columns from the accepted plan. All numbers come from code-computed values. The verifier checks the row again. Output is UTF-8 with LF line endings and compact JSON.
6. **Runner** (`orchestrate/runner/`). Writes one checkpoint file per case. `output.csv` is written only when every case is accepted.

### Responsibilities

| Primary LLM | Deterministic code |
| --- | --- |
| Reads the request and registers its clauses as typed obligations | Grounds each obligation span in the request text; sets its status |
| Records judgments (for example creative compliance) with evidence ids | Checks that each evidence id exists and was shown to the model |
| Chooses the funded cells and amounts, the reported cells, the comparisons used, the creative recommendations, the citations and the rationale | Visibility at `as_of`, snapshot roles, limit classes, all metric values, legality, `unallocated_budget_usd`, test cost fields, bounded-audit results, the CSV text, acceptance |

### Tools

Every tool result is `{"ok": true, ...}` or `{"ok": false, "error": {code, message}}`. Schemas: `orchestrate/contracts/tools.py`.

| Tool | Main input | Returns |
| --- | --- | --- |
| `get_evidence` | `view` (11 views: cell, deliveries, outcomes, secondaries, limits, comparison, segments, creative, peers, scopes, brief), ids, `include_superseded`, `page` | rows (60 per page), computed values, diagnostics |
| `inspect_media` | `ad_id`, `mode`, `delivery_id`, `times_ms`, `crop_box`, `question` | an observation id (M), frame times, the played window; the images arrive in the next message |
| `calc` | `operation` (12 operations), cells, deliveries, operands | exact values with D ids |
| `register_obligations` | `add`, `withdraw` | per obligation: O id, type, status, reason |
| `record_judgments` | kind, subject, verdict, `evidence_refs`, note | per judgment: J id, or a rejection with its reason |
| `solve_allocation` | `objective` (5 objectives), candidate cells, budget | allocations, total, objective value, `proved_optimal`, binding constraints, headroom, excluded cells |
| `plan_test` | `test_terms_id`, `rollout_total_usd` | cost, money available, `fits_budget`, result date, `fits_deadline` |
| `submit_plan` | the plan, `dry_run` | status, violations, notices, advisories, test feasibility |

### Evidence gateway

- **Visibility:** a delivery is visible when `delivery_date <= as_of`. Outcome, secondary, comparison, segment and limit rows are visible when `reported_on <= as_of`.
- **Snapshot roles:** per delivery and event (or metric), the row of the latest date is `current` and earlier rows are `superseded`. Different values on the latest date are `contested`.
- **Dashboard rows:** a row whose measurement definition starts with "Operational dashboard export" is `superseded` when the same delivery and event also has a settled row.
- **Limits:** per scope and ad, each limit is `in_force` (latest `effective_on <= as_of`), `superseded`, or `announced_not_effective`.
- **Peers:** peer ads stay apart from the client's own ads. They are evidence, never fundable cells.
- Superseded rows are hidden unless the model asks for them. Every id that a tool returns is recorded in the ledger as surfaced.

### Multimodal inspection

- Image: one JPEG, long edge 1024 px, optional crop.
- Video overview or played window: 8 sampled frames in one contact sheet, each labelled with its displayed time. The first frame is the frame displayed at the window start.
- Video at given times: at most 6 frames, each with its exact displayed interval.
- The played window is the union of the segment rows of the delivery. Without segment rows the tool gives a whole-video overview and says so.
- Limit: 24 images per case (`[agent] max_images_per_case`). A contact sheet counts as 1. Traces hold no image bytes.

### Solver

- `solve_allocation` is advisory. The verifier does not compare the plan with the solver result, with two exceptions: the `RolloutTarget` total and the headroom advisory.
- Method: a greedy fill for the fill objectives, an exact greedy for uncoupled linear objectives, and CP-SAT when blocks, group caps, at-most-k or linear clauses couple the cells.
- Unit: whole dollars, or cents when a money input has cents. Results are scored again with exact fractions.
- CP-SAT uses 1 worker, a fixed seed and a 30 s limit. A timed-out solve returns a feasible result with `proved_optimal = false`.
- The result is optimal only when `proved_optimal = true` (exact greedy, or CP-SAT status `OPTIMAL`). The greedy fill for `priority_fill` and `min_blended_cost` has no optimality proof. The system prompt calls the solver result "the legal optimum"; that wording is kept unchanged at the freeze. Read it together with `proved_optimal`.

### Deterministic validation

- **Legality S1–S7:** ids, eligibility, budget, scope caps, in-force limits, zero capacity, and proof of the secondary limit.
- **Obligations:** 13 types (for example `RolloutTarget`, `BoundedAudit`, `PlacementRequirement`, `TestTerms`). Code grounds each verbatim span in the request text. Only a grounded, binding obligation constrains the plan.
- **Judgments:** 7 kinds. A `creative_compliance` judgment needs at least one evidence id. A funded cell under a placement requirement needs a latest `compliant` judgment; for an ad with media, the judgment must cite a media observation of that ad or of the same file.
- **Citations:** visible at `as_of`, surfaced to the model, and complete for each funded cell.
- **Prose:** every number in the text must be bound to a computed value. Internal ids (for example D12, M1, O2, Q3) must not appear in client text; this is a hard error for the first 2 rejected submissions, then an advisory (`[agent] internal_labels`).
- **Timestamps:** a time bound to a named ad is checked against that ad's video; an unbound time is checked against the longest candidate video. A time past the end is a hard error. A time outside the played window, or a citation of another ad's segments, is an advisory.
- **Coverage:** every request sentence, every comparison in the inventory (used or excluded with a reason), every reported cell, and the output contract.

### Correction loop

- A case has at most 14 model turns (`[agent] max_turns`). The last 3 turns (`1 + max_correction_rounds`) offer only `submit_plan`. The same final mode starts at 80% of the token or cost cap.
- A rejected submission returns the exact violations as the tool result. The model corrects the plan and submits again.
- When the turns end without an accepted plan, one recovery conversation of 4 turns gets the last draft and its violations. There is no recovery after a provider error, a refusal or an exhausted budget.
- A case that is still not accepted is a failed case. No row is written for it.

### How comparison results are used

- **Completed comparisons (A/B tests):** the dossier lists every completed comparison visible at the cutoff, with its arms, assignment, changed element and held-fixed text. Code computes the pooled metrics of each arm. The model reports a comparison as `analyzed` only with its recorded ids. It credits a single element only when the test isolates it. Every comparison needs a disposition.
- **Proposed tests:** a proposed test carries a decision rule. When the request gives test prices, the model registers `TestTerms`. Code then adds the cost, the money left after the rollout, and whether the test fits the budget and the deadline. A test never changes the unallocated budget.

## Configuration

Layers, later wins: `config.example.toml` (the defaults), then an optional local `config.toml`, then `--config <file>` (or the file named by `ORCH_CONFIG` when `--config` is absent). An unknown key or a missing `--config` file stops the run.

| Section | Keys (default) |
| --- | --- |
| `[paths]` | `dataset`, `runs`, `output` (relative to the repository root) |
| `[primary]` | `base_url`, `api_key_env`, `model` (`subq-savant-1.4`), `reasoning_effort` (`medium`), `max_output_tokens` (16000), `timeout_s` (180), three prices per 1M tokens |
| `[advisor]` | `enabled` (`false`), `deadline_s` (2.0), `toolcall` (`false`), `cache` (`true`), `timeout_s`, `price_input_per_m` |
| `[agent]` | `max_turns` (14), `max_correction_rounds` (2), `case_timeout_s` (1200), `case_token_cap` (600000), `case_cost_cap_usd` (0.50), `max_images_per_case` (24), `internal_labels` (`reject`), `max_label_rejections` (2) |
| `[run]` | `concurrency` (8) |

- **Model:** all measured runs use `configs/muse-ember.toml` (`muse-ember-1.1`). The default primary, `subq-savant-1.4`, returned HTTP 429 for every request in the run window. `configs/subq-latest.toml` and `configs/deepseek-flash.toml` are alternatives that were not used for a measured run. The code is the same for every OpenAI-compatible provider.
- **ScaleDown:** the advisor is off by default. Two ablations (B0 and Phase 4 Track D) showed no effect above noise. `[advisor] enabled = true` turns it on; then the first model call waits at most `deadline_s` for the advisory facets, and the advisor fails open.
- **Prices:** cost figures use the price table of the config. `configs/muse-ember.toml` sets no prices, so the default table applies. These prices are not verified. All costs are estimates.
- **Evaluator:** `--harness-version` or `EVAL_HARNESS_VERSION` selects the version. `AUDIT_SEALED_DIR` names the folder of the sealed holdout annotations.
- **Accepted but not read:** `[policy] null_scope_cap`, `[policy] allocation_unit_usd` and `[run] seed` are accepted and are part of the config identity, but no code reads them. The optional model response cache has no config key and stays off.

## Dependencies

`DEPENDENCIES.md` lists each package, its role and its license. The runtime set is pinned in `requirements.txt`; the test set is pinned in `requirements-dev.txt`. `z3-solver` is test-only: `tests/z3_oracle.py` is an independent exact model of the allocation constraints that cross-checks the solver. The run path does not import it. PaddleOCR, Faster Whisper, PySceneDetect and statsmodels were measured and rejected (`../analysis/autoresearch/phase45/`).

## Evaluation

`evaluation/` is independent. It reads the dataset with plain `sqlite3` and does not import the agent's gateway, calculator, solver or verifier.

| Version | Content | Record |
| --- | --- | --- |
| 1 | CSV contract, allocation legality, metric values, citations, comparison ids, test cost fields, and a structural oracle (`OBJECTIVE_GAP`, `UNALLOCATED_WITH_HEADROOM`) | tag `harness-v1`, frozen before the first agent run |
| 2 | The version 1 checks without the two structural oracle codes, plus a request-aware oracle (`evaluation/oracle_v2/`) and test-term checks | tag `harness-v2`; `../analysis/audit_b0/harness_v2/REPORT.md` |
| 2.1 (default) | Version 2, but a dashboard export row is not the settled count when a settled row exists | tag `harness-v2.1`; `../analysis/harness_v21/EXPERIMENTS.md` |

- **Methodology:** the 500 scored requests are split into 300 development cases and 200 holdout cases (`../analysis/audit_b0/split.json`, frozen 2026-12-13 at the start of Phase 4). Since the split, agent tuning and stop decisions use only the development cases and the 37 worked examples, with one exception: two agent changes of Phase 4 answer defect classes that the B0 audit found on holdout cases only (quoted test totals, test clearances). The holdout annotations are sealed outside the repository.
- **Holdout history:** the baseline B0 ran on all 500 cases before the split, and harness-v1 evaluated all of them. In Phase 4 the B0 holdout rows were evaluated with harness-v1 and harness-v2, and the sealed labels were used once to validate harness-v2. That validation found one evaluator defect (`case_642`), which was corrected before the harness-v2 tag (`../analysis/audit_b0/harness_v2/REPORT.md`). No agent build after B0 was run or evaluated on the holdout. The holdout request texts were known when the agent was designed (Phases 1 to 3), and two evaluator rules exist for wording that only holdout requests have. A holdout result thus measures over-fitting to the development cases, not behaviour on new request families. The full record, by access, evaluator validation, agent evaluation and influence on the agent, is `../analysis/HOLDOUT_EXPOSURE.md`.
- **Oracle:** the request-aware oracle uses hand-reviewed annotations of the development cases (`evaluation/oracle_v2/annotations.dev.json`). A request that the oracle cannot read completely gives the warning `ORACLE_UNVERIFIED`, never a fail.
- **Semantic evaluation:** optional (`--semantic`), model-graded, separate from the mechanical verdict. It always uses `subq-savant-1.4`.
- **Regression:** with the worked examples, the evaluator reports the allocation match with `sample_output.csv`.
- Versions 1 and 2 stay available so that the earlier results can be reproduced.

### Supplementary verification (Phase 5.7)

`evaluation/supplementary.py` is a separate layer. It does not change the harness verdict. It reads the dataset with its own `sqlite3` loader and imports nothing from the harness or the agent. For each case it gives claims with the status `verified`, `incorrect` or `unverified`, a case-specific reason, and the trace steps (line number and tool of `traces/<case>.jsonl`) that retrieved the evidence.

```bash
python -m evaluation.supplementary --requests ../dataset/marketing_requests.csv --output-csv ../output.csv \
    --run-dir ../runs/<id> --append-report evaluation/evaluation.md --json supplementary.json
```

| Checked (can be `incorrect`) | Rule |
| --- | --- |
| Trace | The trace file exists and has retrieval steps. Each cited record id was returned by a retrieval step (case packet or a tool result other than `submit_plan`). |
| Decision metrics | `spend_usd`, `qualifying_outcomes` and the secondary `numerator`/`denominator` are reachable from the visible delivery, outcome and secondary rows of the cell (one snapshot per delivery, each delivery may be left out). `cost_per_outcome`, the secondary rate and `meets_limit` agree with these values (tolerance 0.011 for display rounding). |
| Analyzed comparisons | Arm deliveries equal the recorded arm rows. Arm spend, outcomes and secondary counts are recomputed from them. For `cost_per_outcome`, the arm that the reported values favour is the arm that the records favour. |
| Forecasts (`projected`) | A count above the count reachable at the largest request amount and the historical rate is `incorrect`; an exact match is `verified`. |
| Proposed tests | If the question names a test and a per-arm price is in the question or a visible limit row, a proposed comparison exists. `fits_deadline` needs `result_date` and `delivery_days`. `result_date` is a calendar date on or after `as_of + delivery_days`. |
| Copy references | A reference that presents text as copy (`copy: '...'`, or a fully quoted reference on a copy element) must be in the ad copy or CTA, or in a retrieval step. |

`unverified`: prose of findings and rationale, image and video references, `net_value` and other value-term primaries, forecasts whose formula is not identified, and the MEDIUM-2 warning (test arms name one ad but the creative edit is on another ad). On the 300 development rows of `p5f-1-d` and of `p5f-2-d` the layer gives 0 `incorrect` claims; nine mutations of real rows that harness 2.1 passes all become `incorrect` (`../analysis/p57_corrections/agent2_evaluator/`).

## Development results

Rows 1 and 2 are development measurements of the current line of builds; they hold no holdout case. Row 3 is the baseline B0 on all 500 scored cases (200 of them are now holdout cases). No final scored run is in this table.

| Build | Cases | Evaluator result | Allocation agreement | Est. cost and time |
| --- | --- | --- | --- | --- |
| Freeze preparation (`67a2841`, prompt p5.0, ScaleDown off), 2 repeats | 300 development | harness-v2: 288 pass, 12 warn, 0 fail in both repeats. harness-v2.1: 288 / 11 / 1 in both repeats (`case_323`) | 300 of 300 equal to B0 in both repeats; repeat agreement 100% | $0.0035 per case; 4.7 model calls per case; wall p95 53–54 s |
| Same build | 37 worked examples | – | 37 of 37 equal to the worked plans in both repeats | – |
| Baseline B0 (2026-12-12), `b0-full-muse-01` | 500 scored | harness-v1: 438 pass, 61 warn, 1 fail (`case_642`, a harness-v1 false positive) | reference for the rows above | $2.07; 1716 s wall at concurrency 12 plus 2 resume sessions; 42.1M input tokens (38.4M cached), 2.6M output tokens |

- **Provenance:** `../analysis/redteam_p5/freeze_prep/EXPERIMENTS.md` (freeze preparation), `../analysis/redteam_p5/FREEZE_READINESS.md` (Phase 5), `../analysis/baseline_b0/` (B0 reports).
- **The integrated build differs from the measured build `67a2841`** by three changes: the review fixes to the timestamp rule (replay of 1889 recorded plans, 0 differences), the gateway dashboard-row rule (it changes only `case_323`; 3 of 3 live runs pass harness-v2.1), and harness-v2.1 itself. The integrated build has no full live run yet.
- **Costs are estimates** from the unverified price table. At the measured development rate, 500 cases cost about $1.75 (an extrapolation, not a measurement).
- **The `output.csv` on disk** is the B0 result. The final run replaces it.

### Nondeterminism

- The models are sampled at the provider's default temperature. A rerun can give a different plan. Every accepted plan passes the same verifier.
- The solver, the calculator, the assembler and the evaluator are deterministic.
- Known variance: in about 1 of 300 to 600 case-runs the model misjudges a placement condition (`case_581`, `case_52`, `case_451` in earlier builds). The owner accepted this risk.

## Recovery

- **A run stops or a case fails:** `python main.py resume --run-id <id>`. Each case file is written atomically.
- **Resume identity:** resume reuses an accepted case only when five identities are equal: the build (hash of the `orchestrate/` source), the config (settings without paths and concurrency, plus the prompt version), the visible evidence, the media, and the media files. A change of the code or the prompt reruns every case.
- **Provider outage:** the model adapter tries 4 times, then the loop waits 20, 45 and 90 s. A case that still fails stays failed, and resume runs it again.
- **No complete CSV:** exit code 3 lists the missing cases. `--partial` writes `output.partial.csv` for debugging only; do not submit it.
- **Wrong row:** fix the solution and run again. Never edit `output.csv` by hand.

## Tests

`pytest -q -m "not live"` runs the offline suite (CI: `../.github/workflows/tests.yml`, Windows, pinned `requirements-dev.txt`). The marker `live` needs keys and the network. The evaluator tests use synthetic fixtures (`evaluation/fixtures/`), the worked examples, and 15 development rows of B0 (`tests/data/b0_dev_subset.json`). The `SECONDARY_PROOF_UNVERIFIED` rule is tested on invented data (`tests/test_eval_v2_secondary_unverified.py`). No test loads a holdout output row or a holdout label, and `tests/conftest.py` removes `AUDIT_SEALED_DIR` for the test session. Some tests read the request rows of all 500 scored cases as inputs only (for example the visibility test of the gateway).

## Known limitations

- No full live run of the integrated build yet. No build after B0 is evaluated on the holdout.
- Placement-judgment variance (see [Nondeterminism](#nondeterminism)).
- A wrong-ad timestamp citation is an advisory only, so it can go out.
- A group with a signed funnel row and a dashboard outcome row can be counted differently by the gateway, the evaluator and the oracle. No development or sample request has this pattern.
- The Z3 oracle checks optimisation, not legality.
- Prices are not verified. All costs in the reports are estimates.
- Optimality is claimed only where `proved_optimal = true` (see [Solver](#solver)). Two of the p5f-2-d solver calls returned a feasible greedy fill with no proof.
- Deferred (review LOW-1): the model sometimes gives `calc` a rounded display value (for example $5.62) instead of a D id. A forecast can then differ by 0.01 from the exact value. No allocation error came from this on the development runs.
- The evaluator oracle reads a fixed set of request sentence patterns. A request with other wording is unverified: it cannot fail on the oracle's account, and a possible allocation issue becomes a warning.
- `scripts/redact_transcript.py` applies patterns (configured secrets, key and token shapes, e-mail addresses, user names). It is not a full privacy review; read the copies before the upload.

## Layout

| Path | Contents |
| --- | --- |
| `main.py`, `orchestrate/cli.py`, `orchestrate/commands.py`, `orchestrate/pipeline.py` | Entry point and run glue |
| `orchestrate/config.py` | Typed settings, config layers, env file |
| `orchestrate/contracts/` | Typed contracts |
| `orchestrate/gateway/`, `orchestrate/calc/`, `orchestrate/solver/` | Sandbox, exact metrics, solver |
| `orchestrate/obligations/`, `orchestrate/verify/` | Grounding and the legality verifier |
| `orchestrate/media/`, `orchestrate/ledger/`, `orchestrate/assemble/`, `orchestrate/runner/` | Media, evidence ledger, row assembly, checkpointed runner |
| `orchestrate/llm/`, `orchestrate/advisor/` | Model adapter, usage meter, ScaleDown advisor |
| `orchestrate/agent/`, `orchestrate/tools/` | Prompts, dossier, agent loop, the 8 tools |
| `evaluation/harness.py`, `evaluation/v2.py`, `evaluation/oracle_v2/`, `evaluation/data.py`, `evaluation/semantic.py`, `evaluation/report.py` | Independent evaluator (versions 1, 2, 2.1), oracle, reports |
| `evaluation/fixtures/`, `evaluation/mutations.py`, `evaluation/probes.py` | 11 synthetic fixture datasets and test generators |
| `evaluation/main.py` | Empty starter file of the organisers; the evaluator entry point is `main.py evaluate` |
| `tests/`, `pytest.ini` | Test suite; `tests/z3_oracle.py` is the test-only Z3 model |
| `configs/`, `config.example.toml` | Runtime configuration (no secrets) |
| `requirements*.in`, `requirements*.txt` | Dependency inputs and pins |
| `scripts/stage_submission.py` | Stages, builds and verifies `code.zip` |
| `scripts/redact_transcript.py` | Writes redacted submission copies of transcripts |
| `CONTRACTS.md`, `DEPENDENCIES.md` | Interfaces and metric definitions; dependency notes |
