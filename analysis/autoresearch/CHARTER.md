# Phase 4 AutoResearch charter (all tracks)

Base: `phase4/integration` at `cbe514c` (B0 code + audit + frozen `harness-v2`). Primary model `muse-ember-1.1` (`code/configs/muse-ember.toml`). Main checkout `M` = `C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26`.

## Evidence you start from

- `analysis/audit_b0/AUDIT_REPORT.md` (read first), `analysis/audit_b0/oracle/REPORT.md`, `analysis/audit_b0/ablation/REPORT.md`, `analysis/audit_b0/harness_v2/REPORT.md`.
- Dev per-case audit labels: `analysis/audit_b0/oracle/results.dev.jsonl`, `analysis/audit_b0/semantic/r*/case_*.json`.
- B0 per-case rows and traces: `M/runs/b0-full-muse-01/` (read-only). Re-run the agent only on dev cases.
- B0 under harness-v2 on the 300 dev cases: 56 pass, 244 pass_with_warnings, 0 fail. Case counts per code: `INTERNAL_LABEL_IN_TEXT` 237, `BREAKDOWN_NO_DIMENSION` 15, `FORECAST_STATUS_CONFIRMED` 10, `METRIC_UNVERIFIED` 10, `METRIC_SOURCE_DASHBOARD` 1, `CITATION_SUPERSEDED` 1. Allocations: 300/300 equal to the oracle optimum.

## Data rules (hard)

1. Holdout cases (`analysis/audit_b0/split.json` key `holdout`) are never run, read, inspected or used for a stopping decision. Never read `~/.hack-dec/sealed/`. Never set `AUDIT_SEALED_DIR`.
2. Allowed cases: the 37 samples, the 300 dev cases, and fixtures you construct yourself.
3. Scored-case findings identify general mechanisms only. No case-specific rule, id or string in code or prompts.
4. `code/evaluation/` (harness-v2) is frozen. If you find an evaluator defect, report it with evidence; do not change it.
5. Do not change `code/configs/muse-ember.toml`; put experiment configs in your track folder.

## Architecture rules (hard)

- The primary LLM authors every plan; code never writes or edits a plan row.
- Deterministic legality checks and strict output verification stay at least as strict as B0.
- Every claim stays grounded in cited evidence visible at `as_of`.

## Measurement

- Regression set `dev-regress`: the 37 samples + the 42 dev cases in `analysis/audit_b0/ablation/dev_cases.json`. B0-configuration runs of exactly this set already exist: `M/runs/abl-on-{1,2}-{s,d}` (advisor on, the B0 setting) and `M/runs/abl-off-{1,2}-{s,d}`. Evaluate them with harness-v2 (no API cost) for your reference numbers. Noise floor: allocation agreement between repeats 97.5% to 98.7%.
- Targeted set: dev cases that show your mechanism (choose them from dev labels or harness-v2 codes; record the list and how you chose it).
- Run the agent from your worktree's `code/`: `ORCH_ENV_FILE=C:/Users/arsat/.hack-dec/secrets.env <python> main.py --config <your config> run --requests <csv> --cases <ids> --run-id <track>-<exp>-<n> --output <your run dir>/output.csv --concurrency 4`. Python: `M/code/.venv/Scripts/python.exe`. Evaluate: `python main.py evaluate --run-id <id> --requests <csv>` (harness-v2 is the default). Concurrency at most 4 per track (four tracks share the provider quota).
- Repeat each arm at least twice or compare with the two existing B0 repeats; report differences against the noise floor.

## Acceptance (keep a change only when all hold)

- Target metric improves beyond noise on the targeted set, reproduced in a second run.
- `dev-regress`: allocation agreement with B0/worked plans not below the B0 repeat noise floor; zero harness-v2 fails; no new harness-v2 warning code; no oracle regret.
- Cost per case and p95 latency within +15% of B0 (unless the track is Optimisation, which must reduce one of them).
- Full test suite passes (`<python> -m pytest -q` from `code/`); new behaviour has tests.

## Method and record

Plan → Implement → Run → Debug → Correct → Review. Write `analysis/autoresearch/<track>/EXPERIMENTS.md`: starting metrics; demonstrated opportunities with evidence; each hypothesis (falsifiable), acceptance criterion, change, runs (ids), results, failure traces, root cause, decision (kept / rejected) and rejected alternatives; stop reason. A verified "no change" is a valid outcome. Stop when the evidence shows no meaningful headroom.

## Git and log

- Branch `phase4/track-<x>-<name>` in your own worktree. Meaningful commits ending with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Push only with `lci push --remote anantamlab --json` (never to `origin`). PR into `phase4/integration` with `gh pr create -R anantamlab/hack-dec --base phase4/integration --head <branch>`; body ends with `🤖 Generated with [Claude Code](https://claude.com/claude-code)`. Do not merge.
- Append ONE entry to `M/log.txt` at the end (`>>`, UTF-8, LF; time from `TZ=Asia/Kolkata date -Iseconds`): heading `## <ISO timestamp> Phase 4 Track <X> <name> (subagent)`, labels `User Prompt:` (labelled summary), `Agent Response Summary:`, `Actions:`, `Context:` (`tool=Claude Code (T3 Code harness)`, `model=claude-opus-5-5`, worktree, branch, `parent agent=Phase 4 integrator`).
- Keep tool output small. Never print or copy key values.
