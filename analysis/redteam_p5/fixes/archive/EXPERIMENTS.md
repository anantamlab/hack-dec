# P5-16 archive privacy and freeze-readiness (slug: archive)

Date: 2026-12-13 (IST). Branch `phase5/archive` from `main` @ 578bc91. No live model call; no holdout data read.

## Hypothesis

The local profile path in run reports comes from three writers, not from the frozen evaluator:

1. `orchestrate/commands.py:cmd_run` writes absolute `requests` / `output` into `invocation.json`.
2. `orchestrate/pipeline.py` writes absolute `requests_csv` into `run.json`.
3. `orchestrate/commands.py:cmd_evaluate` passes absolute paths to `evaluation.harness.main`, which prints them verbatim into the `## Run` block of `evaluation.md` (`str(a.requests)` etc.).

Traces, `cases/*.json`, `usage.json` and `usage_report.md` carry no path (0 hits in `runs/p45-int-s`).

## Reproduction (before)

`python scripts/stage_submission.py --run-id p45-int-s --requests ../dataset/sample_marketing_requests.csv` (staged into a scratch dir outside the repo) exits 1 with 7 violations, all expected:

```text
evaluation/evaluation.md:7,9,10,11: absolute-local-path   (+ :7 local user name)
evaluation/run/run.json:46: absolute-local-path            (+ local user name)
```

`invocation.json` is not staged (not needed for the archive), but had the same absolute paths.

## Change

- `orchestrate/config.py`: `repo_relative(path, base=REPO_ROOT)` (POSIX, relative; absolute only across drives) and `from_repo(recorded)` (inverse; legacy absolute paths pass through). `load_settings(path)` now raises when an explicit config file does not exist (before: silently fell back to the SubQ default model, e.g. when the README command is run outside `code/`).
- `orchestrate/commands.py`: `invocation.json` records `requests`, `output`, `config` repo-relative; `cmd_resume` resolves them with `from_repo` (legacy cwd-relative config still loads); `cmd_evaluate` passes the evaluator cwd-relative paths, so `evaluation.md` shows `..\dataset`, `..\runs\<id>`. Frozen `code/evaluation/` unchanged.
- `orchestrate/pipeline.py`: one line, `run.json` `requests_csv` is repo-relative.
- `orchestrate/cli.py`: `evaluate --report` help text matched the real default (`runs/<id>/evaluation.md`).
- New `code/scripts/stage_submission.py`: deterministic stage + `code.zip` + verification of the ZIP (rules in `code/README.md`, "Build and check code.zip"). Archive root = content of `code/`; run adds `evaluation/evaluation.md`, `evaluation/usage_report.md`, `evaluation/traces/<case>.jsonl`, `evaluation/run/{run,usage,evaluation}.json`. Fixed entry times: two builds give identical bytes (md5 checked).
- New `code/tests/test_submission_archive.py` (15 tests): relativisation round trip, `invocation.json` + resume, evaluator argv, clean stage, determinism, planted token / private key / Windows path / JSON-escaped path / `/home/` path / email / configured secret value (value never printed) / user name / nested archive (magic bytes and hand-added `.zip`) / exact dataset copy / missing and duplicate verdicts / README with two reproduce commands or a missing config / missing `--config` file.

## Results (after)

| Check | Result |
| --- | --- |
| New-format run simulated from `p45-int-s` (scratch copy; `run.json`/`invocation.json` rewritten with `repo_relative`, evaluator rerun with the fixed `cmd_evaluate`) | `evaluation.md` body below `## Run` byte-identical to the original; stage + verify **OK**, 0 violations |
| Archive | 284 files, 791,266 bytes ZIP (4.71 MB uncompressed); no `.venv`, caches, `runs/`, dataset, `.env`, `config.toml`, nested archive |
| Secret scan | 4 configured key values from `secrets.env` + patterns: 0 hits in the staged code, traces and reports |
| Dataset copy | 0 exact copies (evaluator fixtures are small synthetic extracts, not copies; the `.sqlite` suffix alone is not a violation) |
| Fresh env | extract into `<tmp>/code/` beside a dataset copy; `uv venv` + `uv pip install -r requirements.txt` ~12 s (uv cache), venv 392 MB; `python main.py --help` OK; `inspect-case case_01` with `configs/muse-ember.toml` OK (offline); evaluator on the `p45-int-s` CSV: exit 0, 37 per-case verdict rows identical to the run's report |
| Fresh-env test suite (extracted committed archive, `uv pip install -r requirements-dev.txt`) | 796 passed, 11 skipped, 2 deselected (live), 1 xfailed |
| Worktree suite | 796 passed, 13 skipped, 1 xfailed |

False-positive replay: no verifier rule in the planning path changed. Scanner false positives: 0 hits on the 284 staged files and 0 hits on 637 recorded dev/sample traces (`wt-audit/runs/int-p41-1-d`, `int-p41-2-d`, `int-p41-1-s`) plus their usage report. The dataset holds no email address.

## Consistency audit

| Pair | Finding | Action |
| --- | --- | --- |
| requirements vs imports | runtime imports = pydantic, httpx, diskcache, ortools, numpy, scipy, PIL (pillow), av; tests add pytest, hypothesis, z3. All declared; pandas / python-dateutil are ortools transitive pins | none |
| `config.example.toml` vs `config.py` defaults | identical | none |
| `configs/muse-ember.toml` vs README | model `muse-ember-1.1`, `MUSE_API_KEY`; prices inherit the placeholder defaults, as README says | none |
| missing `--config` file | silently ignored before; README run from the wrong folder would use `subq-savant-1.4` | now raises |
| output header vs `problem_statement.md` | `OUTPUT_COLUMNS` = published header = `dataset/sample_output.csv` header; `p45-int-s` CSV: LF, 37 rows | none |
| JSON fields vs `dataset/output_json.md` | every `_json` cell is an array of objects; all documented keys present; extras are allowed fields (forecasts, test cost/fit) | none |
| `PROMPT_VERSION` / harness version | `p4.1` in `run.json` and trace `start` events; harness `2` in `evaluation.md` `## Run` | none |
| README reproduce command vs CLI | parses with `orchestrate.cli.build_parser`; config is in the archive; verified by the stager | none |
| `evaluate --report` help | said `code/evaluation/evaluation.md`; code writes `runs/<id>/evaluation.md` | help text fixed |
| README results table | still describes B0 runs (`b0-full-muse-01`, 500 cases) | update after the final run (numbers come from it) |
| `code/evaluation/evaluation.md`, `usage_report.md` (tracked) | stale B0 reports with absolute paths | the stager replaces both with the chosen run's reports; not edited (frozen folder) |
