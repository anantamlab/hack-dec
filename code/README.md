# Ledgered Autonomous Planner (baseline B0)

For each marketing request, a primary LLM agent investigates the case through 8 typed tools and submits a plan. Deterministic code checks the plan and writes the row only when the plan is legal. Code never changes a plan and never writes a row the model did not submit.

## Setup

Python 3.11 and [uv](https://docs.astral.sh/uv/) (pip also works).

```bash
cd code
uv venv .venv --python 3.11
uv pip install -r requirements.txt --python .venv          # add requirements-dev.txt for the tests
```

Give the API keys as environment variables, or in a KEY=VALUE file outside the repository named by `ORCH_ENV_FILE`:

```text
MUSE_API_KEY=...          # primary model of the submitted run (configs/muse-ember.toml)
SCALEDOWN_API_KEY=...     # advisory classifier (optional; off by default, see [advisor] enabled)
SUBQ_API_KEY=...          # only for configs/subq-latest.toml or the default config
```

## Reproduce `output.csv`

From `code/`:

```bash
python main.py --config configs/muse-ember.toml run --requests ../dataset/marketing_requests.csv --run-id repro --output ../output.csv
```

- The command writes `../output.csv` only when every case is accepted. The rows keep the request order.
- Checkpoints, traces and usage go to `../runs/repro/`.
- If the run stops, continue it with `python main.py resume --run-id repro`. Accepted cases are not run again.

Other commands:

| Command | What it does |
| --- | --- |
| `python main.py evaluate --run-id <id> [--requests ...] [--semantic]` | Runs the independent evaluator. Writes `runs/<id>/evaluation.md`, `evaluation.json` and `usage_report.md` |
| `python main.py inspect-case case_01 --requests ../dataset/sample_marketing_requests.csv` | Prints the dossier that the agent sees |
| `python main.py probe` | Live capability test of the configured model and ScaleDown |
| `pytest -q -m "not live"` | Offline tests (no network) |
| `python scripts/stage_submission.py --run-id <id>` | Stages `../submission-stage/`, builds `../code.zip` and verifies it (see below) |

### Build and check `code.zip`

After `python main.py evaluate --run-id <id>` on the final run, run `python scripts/stage_submission.py --run-id <id>` from `code/`.

- The archive root is the content of `code/`. Extract it into a `code/` folder beside the kickoff `dataset/` folder; the commands above then work unchanged.
- The run adds `evaluation/evaluation.md`, `evaluation/usage_report.md`, the scored traces (`evaluation/traces/`) and the run manifests (`evaluation/run/`).
- The script leaves out virtual environments, caches, `runs/`, the dataset, local `config.toml`, `.env` files and archives.
- It then reads the ZIP and checks: required files, no nested archive, no dataset copy, no configured key value (from `ORCH_ENV_FILE`), no key, token, private-key or email pattern, no absolute local path or user name, one verdict per scored case, the usage report request count, and this README's setup and reproduce command.
- On a violation it prints `file:line: rule` only and exits 1. `--verify ../code.zip` checks an existing archive.
- Run manifests and reports record paths relative to the repository or the working folder, so they do not contain the local profile path.

## How it works

1. **Sandbox (gateway).**
   - Loads the case rows visible at `as_of` (`reported_on <= as_of`).
   - Marks the latest snapshot per series as current and keeps superseded rows apart.
   - Classifies each limit as in force, superseded or announced but not yet effective.
   - Keeps peers apart from the client's own ads.
2. **Dossier.**
   - Gives the agent the complete visible evidence: request sentences Q1..Qn, brief, scopes, cells with their rows, limits, comparisons, creatives and peers.
   - Code computes the metrics of each cell with exact fractions. Each value gets a ledger id (D1, D2, ...).
3. **Agent loop.** The primary LLM owns every decision. It uses 8 tools:
   - `get_evidence`: views of the visible rows.
   - `inspect_media`: images; video frames with exact displayed times; frames inside a delivery's played window.
   - `calc`: exact arithmetic that returns D ids.
   - `register_obligations`: request clauses as typed obligations with verbatim spans; code grounds each span in the text.
   - `record_judgments`: the model's judgments.
   - `solve_allocation`: CP-SAT solver, advisory only.
   - `plan_test`: test cost and timing.
   - `submit_plan`: submits the plan.

   ScaleDown gives advisory facets only. It is off by default: two ablations (B0 and Track D) showed no effect above noise. `[advisor] enabled = true` turns it on; then the first model call waits at most `[advisor] deadline_s` (2 s) for the facets.
4. **Verifier.**
   - Checks the legality rules S1–S7: ids, eligibility, budget, scope caps, in-force limits, zero capacity, and proof of the secondary limit.
   - Checks every binding obligation, including `RolloutTarget` and `BoundedAudit`.
   - Checks the citations: they must be visible, surfaced to the model, and complete for each funded cell.
   - Checks that every number in the prose is bound to a value.
   - Checks coverage of every request sentence, the comparison inventory and the output contract.

   A legal plan is accepted unchanged. An illegal plan goes back to the model with exact violations, for up to 2 correction rounds and one recovery attempt.
5. **Assembler.**
   - Builds the 8 CSV columns from the accepted plan. All numbers come from code-computed values.
   - Writes UTF-8 with LF line endings and compact JSON.

### How comparison results are used

- **Completed comparisons (A/B tests):**
  - The dossier lists every completed comparison visible at the cutoff, with its arms, assignment, changed element and held-fixed text.
  - Code computes the pooled metrics of each arm.
  - The model reports a comparison as `analyzed` only with its recorded ids. It credits a single element only when the test isolates it (randomized, one change, the rest fixed).
  - Every comparison in the inventory needs a disposition (used or excluded, with a reason).
- **Proposed tests:**
  - A proposed test carries a decision rule.
  - When the request gives test prices, the model registers `TestTerms`. Code then adds the cost, the money left after the rollout, and whether the test fits the budget and deadline.
  - A test never changes the unallocated budget.

### How the evaluator reviews decisions

`evaluation/` is independent. It reads the dataset with plain `sqlite3` and does not import the agent's gateway, calculator, solver or verifier. It checks:

- **Mechanical checks:** the CSV contract, allocation legality, metric definitions and values, citations (unknown, not visible or from another case), comparison ids and arms, and test cost fields.
- **Oracle:** an oracle solver reports the objective gap.
- **Regression:** with a reference CSV (the 37 worked examples), it reports the allocation match.
- **Semantic evaluation:** optional (`--semantic`) and separate from the mechanical checks.

The evaluator was frozen as tag `harness-v1` before the first agent run.

## Models, cost and nondeterminism

| Run | Model | Result | Time | Tokens | Cost |
| --- | --- | --- | --- | --- | --- |
| 37 worked examples (`b0-samples-muse-02`) | `muse-ember-1.1` | 36 pass, 1 pass with warning (objective gap), 0 fail; 36/37 allocations equal to the worked plans | 173 s wall at concurrency 10 | 3.65M in, 0.22M out | see `evaluation/usage_report.md` |
| 500 scored requests (`b0-full-muse-01`, submitted `output.csv`) | `muse-ember-1.1` | 500/500 accepted by the verifier; evaluator: 438 pass, 61 pass with warnings, 1 fail (see below) | 1716 s wall at concurrency 12, plus 2 resume sessions; p50 39 s per case | 42.1M in (38.4M cached), 2.6M out; 2914 model calls | about $2.07 at the placeholder price table (`evaluation/usage_report.md`) |

- **The one evaluator fail (`case_642`, `S7_SECONDARY_NOT_PROVED`):** the evaluator applies request-text obligations only to its fixtures. The request authorizes a bounded audit: 0 known events of 100, 2 unresolved, so the worst case is 2% against a limit of <= 2%, with zero slack. The agent registered that audit, and the verifier checked it before it accepted the plan.
- **Run sessions:** the run used three sessions; see `evaluation/contingency_b0.json`.
  - Two resumes reran only the failed cases, after two general fixes (forced `tool_choice` on providers that accept only `auto`; bounded-audit results for the assembler).
  - Accepted cases were not run again.
- **Why Muse Ember:** the planned primary, `subq-savant-1.4`, returned HTTP 429 "Concurrent requests limit exceeded" for every request during the run window.
  - `subq-savant-latest` works but needs about 9 minutes per case.
  - The model choice is one config file (`configs/*.toml`); the code is the same for every OpenAI-compatible provider.
- **Prices:** cost figures use the price table in the config. The Muse Ember prices are not verified, so its costs are estimates.
- **Nondeterminism:** the models are sampled at the provider's default temperature, which SubQ requires. A rerun can give a different plan.
  - Every accepted plan passes the same verifier.
  - The solver, the calculator, the assembler and the evaluator are deterministic (CP-SAT uses one worker and a fixed seed).
  - Resume skips accepted cases only when the config digest and the sandbox digest match.

## Layout

| Path | Contents |
| --- | --- |
| `main.py`, `orchestrate/cli.py`, `orchestrate/commands.py`, `orchestrate/pipeline.py` | Entry point and run glue |
| `orchestrate/contracts/` | Frozen typed contracts |
| `orchestrate/gateway/`, `orchestrate/calc/`, `orchestrate/solver/` | Sandbox, exact metrics, CP-SAT solver |
| `orchestrate/obligations/`, `orchestrate/verify/` | Grounding and the legality verifier |
| `orchestrate/media/`, `orchestrate/ledger/`, `orchestrate/assemble/`, `orchestrate/runner/` | Media, evidence ledger, row assembly, checkpointed runner |
| `orchestrate/llm/`, `orchestrate/advisor/` | Model adapter, usage meter, ScaleDown advisor |
| `orchestrate/agent/`, `orchestrate/tools/` | Prompts, dossier, agent loop, the 8 tools |
| `evaluation/` | Independent evaluator, fixtures, mutations, probes, reports |
| `configs/`, `config.example.toml` | Runtime configuration (no secrets) |
| `scripts/stage_submission.py` | Stages, builds and verifies `code.zip` |
| `CONTRACTS.md`, `DEPENDENCIES.md` | Frozen interfaces and metric definitions; dependency notes |
