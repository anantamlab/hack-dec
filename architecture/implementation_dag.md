# Implementation DAG (dependency-aware plan for Phase 3)

Author: Fable 5.2. Date: 2026-12-12. Status: plan only. No node is started. The owner approved the direction of v3 on 2026-12-12. Start needs approval of the v3.1 refinements and of section 7.
Version: updated after the second review (Astra 6.3). Section 6 lists the added scope and acceptance checks per node. Where section 2 and section 6 differ, section 6 applies.
Version v3.1: section 7 is the execution plan for the 22-hour window. Where section 7 differs from sections 2 to 6 (sizes, order, gates, scope of the first build), section 7 applies.
Rule for every node: tests first for deterministic code; no node reads the 500 scored requests for tuning; nothing under `dataset/` changes.

## 1. Graph

```mermaid
flowchart LR
    N0["N0 Skeleton, config, CLI stub"] --> N1["N1 Evidence gateway + sandbox"]
    N0 --> N2["N2 Evidence ledger"]
    N0 --> N8["N8 LLM interface, adapters, probe, usage, cache"]
    N0 --> N9["N9 Media service"]
    N1 --> N3["N3 Metrics + MetricPopulation"]
    N2 --> N3
    N3 --> N4["N4 Statistics, calendar, projections, test planner"]
    N2 --> N5["N5 Obligation types, register, grounding"]
    N3 --> N5
    N4 --> N6["N6 Solver model (CP-SAT)"]
    N5 --> N6
    N4 --> N7["N7 Verifier + claim records"]
    N5 --> N7
    N1 --> N9
    N9 --> N9b["N9b Audio gate (optional)"]
    N8 --> N10["N10 ScaleDown advisor"]
    N1 --> N11["N11 Tool layer"]
    N4 --> N11
    N5 --> N11
    N6 --> N11
    N7 --> N11
    N9 --> N11
    N1 --> N12["N12 Dossier, prompts, omission audit"]
    N3 --> N12
    N8 --> N12
    N5 --> N12
    N11 --> N13["N13 Agent loop, reconciliation, correction"]
    N12 --> N13
    N10 -.-> N13
    N7 --> N15["N15 Assembler + serializer"]
    N1 --> N14["N14 Evaluator: checks, fixtures, probes, oracle, rubric"]
    N4 --> N14
    N6 --> N14
    N13 --> N16["N16 Orchestrator: pool, checkpoints, recovery, traces"]
    N15 --> N16
    N14 --> N17["N17 Measurement gate (development split)"]
    N16 --> N17
    N17 --> N18["N18 Held-out samples + synthetic suite"]
    N18 --> N19["N19 Full scored run + reports"]
    N19 --> N20["N20 README, packaging, transcript"]
```

## 2. Nodes

Planned package root: `code/orchestrate/` (entry point `code/main.py`). Sizes are **[estimate]** (S = under half a day, M = about one day, L = more).

| Node | Deliverable (planned path) | Depends on | Acceptance criteria | Size |
| --- | --- | --- | --- | --- |
| N0 | `code/main.py`, `orchestrate/config.py`, `cli.py`, `config.example.toml`, `tests/` layout, `ruff` setup | none | `python code/main.py --help` works; settings load from TOML and environment; no secret in files | S |
| N1 | `orchestrate/gateway/` (read-only loaders, cutoff, series resolution, limit classes, sandbox records, scoped in-memory DB with a `SELECT`-only authorizer, sandbox digest) | N0 | All 12 join checks of `schema_map.md` pass; for every one of the 537 cases no sandbox row has `reported_on > as_of`; snapshot patterns of `metric_catalog.md` section 4 reproduce; boundary tests S08, S09, S10; a write or an unlisted table in the query tool is refused | L |
| N2 | `orchestrate/ledger/` (`E`, `D`, `M`, `O`, `K` entries, append-only, JSONL export) | N0 | Every entry resolves; content hashes are stable; a citation of an unsurfaced row is detected | S |
| N3 | `orchestrate/calc/metrics.py`, `population.py` | N1, N2 | 270 of 270 secondary values and 270 of 270 primary values of the worked plans reproduce; the 26 equality cells pass; the 6 rounding-flip cells decide by exact arithmetic; property tests: pooling never averages, mixed statuses never give `confirmed` | M |
| N4 | `calc/stats.py`, `calendar.py`, `projection.py`, `testplan.py` | N3 | Hand checks: block recipe 11 and 7; reservation 46.65 and 26.00; `case_636` and `case_637` test fields; `case_50` and `case_138` dates; Wilson interval against `scipy` | M |
| N5 | `orchestrate/obligations/` (typed models, grounding check, dated-version selection, amend and withdraw, reconciliation) | N2, N3 | Fixtures: verbatim span required; a parameter outside its span is rejected; a clause dated after `as_of` is context only; a quote from a superseded or announced row cannot bind; the later dated shared cap wins; two-amount quotes pair correctly | L |
| N6 | `orchestrate/solver/` (CP-SAT model from structural rules and accepted obligations; objective menu; proved-optimal flag; register version stamp) | N4, N5 | Shared-cap fixture gives 72 and 38; block fixture picks the 11-outcome block; reservation fixture picks the 46.65 option and picks nothing when all net values are not positive; result is identical on repeated runs | M |
| N7 | `orchestrate/verify/` (S1 to S7, obligations, citations and claim bindings, decidable contradictions, notices, advisories) | N4, N5 | All 37 worked plans pass the hard checks; each mutation (ineligible scope, over cap, future limit, pending secondary, split block, group cap + 1 dollar, wrong arm, out-of-window delivered scene, false comparability) gives its exact violation code; a legal alternative plan passes | L |
| N8 | `orchestrate/llm/` (`LLMClient` protocol, OpenAI-compatible adapter, Anthropic adapter, retries, time-outs, usage meter, response cache with the full key, `probe`) | N0 | Mock-server tests for tool calls, strict output, images, retry and time-out paths; `probe` passes on the configured primary model with one real image, one tool call and one structured answer | M |
| N9 | `orchestrate/media/` (displayed-frame decode, played-window sampling, scene-change candidates, crops, contact sheets, carousel panels, OCR, caches) | N0, N1 | Returned presentation time is at or before the request; window bounds respected on the 24 deliveries with a non-zero start; missing file gives `MEDIA_UNAVAILABLE`; 88 of 88 media files open | M |
| N9b | Optional transcript tool (`faster-whisper`) | N9 | Gate: enable only if at least one of the 28 clips has speech that changes a recommendation on the development split | S |
| N10 | `orchestrate/advisor/` (Classify facets, Toolcall suggestion, cache, time-out, fallback) | N8 | First task: live probe of both endpoints with the real key and record of schemas, latency, cost. Then: time-out and error paths give "no hints" and the run continues; the hint block never changes tools or budgets | S |
| N11 | `orchestrate/tools/` (all tools of `final_architecture.md` section 5 with schemas) | N1, N4, N5, N6, N7, N9 | Schema round-trip tests; every result is ledgered; invalid arguments give typed errors; aggregates from `query_evidence` list contributing source ids | M |
| N12 | `orchestrate/agent/dossier.py`, `prompts/` (system prompt, blind-reading prompt, tool guide) | N1, N3, N5, N8 | Dossier token size measured on all 537 cases; dossier rows are ledgered; prompts hold policies only, no case-specific rule (review check) | M |
| N13 | `orchestrate/agent/loop.py` (loop, budgets, extension, reconciliation step, correction rounds, notices) | N11, N12, N10 (optional) | Scripted-model tests: reject then correct; dispute must be resolved before acceptance; step limit leads to the final turn; an accepted plan is byte-identical to the submitted plan | L |
| N14 | `code/evaluation/` (hard checks, independent fixtures for the six unseen families and the extra cases of review finding 7, leakage and metamorphic probes, oracle, rubric prompts, report writers) | N1, N4, N6 | Fixtures have hand-written expected obligations and results; the evaluator fails each seeded bad plan and passes each legal alternative; development and held-out split of the 37 samples is fixed and recorded before tuning | L |
| N15 | `orchestrate/assemble/` (row builder, CSV writer) | N7 | Header equals the contract; LF only; compact JSON; `null` and `0` rules; 37 worked plans re-serialise to equivalent JSON; non-ASCII round-trip | S |
| N16 | `orchestrate/runner.py`, `checkpoint.py`, `trace.py` (pool, atomic checkpoints, resume, recovery ladder, traces, usage report data) | N13, N15 | Kill and resume gives the same result set; a stale checkpoint is re-verified or re-run; a failed case blocks `output.csv`; traces hold prompts, tool calls, ledger, verdicts, usage | M |
| N17 | Measurement gate on the development split | N14, N16 | Report: valid-plan rate, allocation match with worked plans, clause recall on fixtures, media-claim accuracy, calls, retries, image use, tokens, cost, latency; advisor on and off ablation; budgets set from the numbers; owner decides OD-1 and OD-5 with these numbers | M |
| N18 | Held-out samples and full synthetic suite | N17 | No tuning after this node except bug fixes with a recorded reason; results by archetype | S |
| N19 | Full scored run, `evaluation/evaluation.md`, `evaluation/usage_report.md` | N18 | 500 accepted model-authored plans; 0 failed cases; one verdict per case; usage report from this run | M (run time) |
| N20 | Solution README, `code.zip`, `chat_transcript.zip` | N19 | Checks of `SUBMISSION.md`; zip extracts and the documented command runs; `lci` gate before any push | S |

## 3. Parallel work and critical path

- Parallel after N0: {N1, N2}, N8, N9 (three tracks).
- Parallel after N3: N4 and N5. N14 fixtures can be written as soon as N4 exists.
- Critical path: N0, N1, N3, N5, N7, N11, N13, N16, N17, N18, N19, N20.
- N10 is off the critical path. The agent runs without it.
- The first end-to-end slice (one simple worked case) needs N0 to N3, N7 (S1 to S7 only), N8, N11 (three tools), N12, N13, N15. Build that slice first, then widen.

## 4. Gates

| Gate | Before | Condition |
| --- | --- | --- |
| G0 | N0 | Owner approves `final_architecture.md` (v3) and answers OD-1 to OD-3 and OD-8 |
| G1 | N13 | N7 passes all 37 worked plans and all mutations; the four acceptance examples of section 6 pass with zero critical errors |
| G2 | N17 | `probe` passes for the primary model; ScaleDown probe done or advisor switched off |
| G3 | N19 | Measurement report accepted by the owner; budgets fixed; held-out results recorded; timed recovery rehearsal done; one complete valid run kept as the fallback set |
| G4 | N20 | 500 accepted plans; evaluator complete; no hand edit of `output.csv` |

## 5. Things this plan forbids

- Tuning prompts, obligations or budgets on scored requests.
- A code-made plan row, in any failure path.
- Rules keyed on a case id, a campaign, a brand or an archetype label. The archetype labels of Phase 1 are used only to report results.

## 6. Added scope after the second review (v3)

The graph and the critical path do not change. No node is added. Each row adds scope and acceptance checks to an existing node.

| Node | Added scope | Added acceptance check |
| --- | --- | --- |
| N1 | Source inventory per case; `contested` status for same-date rows; typed single-view query (free `SELECT` behind `tools.sql_query`); paging with a continuation marker | Inventory lists every visible completed comparison with an arm delivery in a case scope; a join that multiplies spend cannot be written in the default query tool |
| N2 | `J` judgment entries; `D` entries record source field, snapshot role, obligation versions, `ObjectiveSpec` version and allocation digest; stale marking; model-visible tracking | A change of an obligation version marks the dependent `D` entries stale; an unrelated append does not |
| N3 | Separate count status and metric status; fixed status precedence | Confirmed zero count with `unavailable` cost per outcome; incompatible-only population gives `unavailable`; pending plus partial gives `pending` |
| N4 | Bounded-audit recipe; test duration `ceil(required per arm / daily per arm)`; recipient supply check; unknown timing gives `null`; result deadline distinct from `decision_deadline` | Bounded audit: 0 known, 2 unresolved, limit 2%, denominator 100 passes with zero slack; 1 known fails; `case_636` and `case_637` emit no `fits_deadline` |
| N5 | `BoundedAudit`, `RolloutTarget`, `OutputCondition.polarity`; field pointers; `pair_span` and `AMBIGUOUS_PAIRING`; date anchors without a default year; fee identity; batch registration; reconciliation on normalised predicates with one-to-many matches | A quote that swaps two contribution values is rejected or disputed; a duplicate one-time fee counts once; "only if" does not compel the element |
| N6 | `ObjectiveSpec` as solver input; independent exact re-score of the returned vector; joint-cap and block headroom | Solver equals exhaustive enumeration on every small fixture; two different specs never share a gap report |
| N7 | `RolloutTarget` check; inventory dispositions; snapshot role in citations; code-made claim records per output path; `OBJECTIVE_GAP`, `UNVERIFIED_COMPLIANCE`, `EVENT_LABEL_DIFFERS`; funding-basis minimum; dependency-based recheck; CSV round-trip validation of the assembled row | An empty plan against a verified rollout duty is rejected; an omitted completed comparison is rejected; a superseded report cited as current is rejected; a legal alternative plan is accepted unchanged |
| N8 | Provider-neutral types for evidence blocks, tool calls, proposals, refusals, truncation and usage; one retry counter; complete-exchange probe; advisor cache keyed by the full payload | Every adapter passes the same recorded exchange (image, parallel tool calls, tool error, strict proposal, refusal, truncation) |
| N9 | Displayed interval per frame; window intersection rule; `dense` mode; pixel cache by content hash and transform; no observation cache | Two assets with equal windows give separate observations in cold, warm and reversed order; a frame that starts before the window and is visible inside it is accepted |
| N11 | `register_obligations`, `resolve_disputes`, `record_judgment`, `set_objective`; parallel tool calls in one turn; test preview in `check_plan` | Tool schemas validate; a judgment that contradicts a ledger fact is refused |
| N12 | Omission-audit prompt (prohibitions, exceptions, duties, required outputs, reversal facts); reader-failure fallback with `review_coverage = reduced` | The audit never receives the agent's register |
| N13 | Budgets in model turns; three reserved turns; shared persisted case budget; checkpoints after material changes | The last turn can always submit; retries, fresh attempts and `resume` draw from one budget |
| N14 | Fixtures: bounded pending audit, rollout before a priced test, swapped contribution terms, equal windows on different assets, superseded citation, omitted comparison; mutation tests; independent raw-SQL reconstruction on a stratified sample; model-visible payload audit | Critical mutations are rejected; legal alternatives are accepted; findings are reported as mechanical, semantic or unverified |
| N16 | Split of the 37 worked plans by campaign and near-duplicate family; statement that the held-out part is not pristine | Split file is written before any prompt change |
| N17 | Measure: turns and tool calls, p50 and p95, failed attempts, image tokens, cost per accepted case, full-run cost; compare lean planner, planner plus omission audit, planner plus advisor; timed recovery rehearsal | Report holds the three configurations; time-out and concurrency are set from the measured p95 |
| N19 | Finish one complete valid run early; keep its CSV, traces and reports together | The fallback set exists before any later run starts |

## 7. Execution plan for the 22-hour window (v3.1)

Source: `owner_feedback_resolution.md`. The sizes of section 2 (days) do not fit the window. This section replaces them. All durations are **[estimate]**.
Hour 0 is the approval of this plan. The plan uses 21 hours and keeps 1 hour in reserve. Each hour of delay before hour 0 is taken from stage P4.

### 7.1 Stages

| Stage | Hours | Content | Exit gate |
| --- | --- | --- | --- |
| P0 Start | 0.0 to 0.5 | Realign the submission checkout with the project repository. N0 skeleton. Freeze the contracts that let tracks run in parallel: sandbox record types, ledger ids, `PlanDraft` schema, the 8 tool schemas, the evaluator's input format | G0 |
| P1 Baseline build | 0.5 to 7.0 | Baseline profile B0 (`final_architecture.md` section 19), five tracks (7.2). First end-to-end slice on one simple worked case at hour 4.5 | G1 |
| P2 Baseline measurement | 7.0 to 8.5 | Run the 37 worked requests. Measure acceptance, turns, p50, p95, tokens, cost. Repair defects (no case-specific rule). Fix the run limits | G2 |
| P3 Baseline full run | 8.5 to 11.0 | 500 requests from a tagged commit, in the background. Evaluator verdicts and usage report. Freeze the contingency set (OD-4) | G3 |
| P4 AutoResearch | 8.5 to 15.5 | Steps 1 to 7 of 7.4 on a branch, in parallel with the P3 run. Each step is measured and kept or dropped | Recorded decision per step |
| P5 Red team and integration | 15.5 to 17.5 | List 7.5. Repairs. Validation part of the regression set, once. Freeze at hour 17.5 | G4 |
| P6 Final full run | 17.5 to 20.0 | 500 requests with the frozen configuration. `evaluation/evaluation.md`, `evaluation/usage_report.md` | G5 |
| P7 Packaging and submission | 20.0 to 21.0 | Solution README, `code.zip`, agent traces, `chat_transcript.zip`, `lci` gate, upload | Checks of `SUBMISSION.md` |
| Reserve | 21.0 to 22.0 | Unplanned repairs, upload problems | |

### 7.2 Tracks of stage P1 (parallel; one agent per track in its own worktree; one integrator)

| Track | Order of nodes (hours) | Notes |
| --- | --- | --- |
| A Core data (critical) | N1 gateway and sandbox (0.5 to 2.5), N3 metrics and populations (2.5 to 3.5), N4 projections, net value, test planner (3.5 to 4.5), N6 solver over kernels K1 and K2 (4.5 to 5.5) | Acceptance of N3 stays: 270 of 270 primary and 270 of 270 secondary values of the worked plans |
| B Model path | N8 unified interface, one adapter, usage meter, response cache, `probe` (0.5 to 2.5), N10 advisor (2.5 to 3.0), N12 dossier and prompts (3.0 to 4.5), N13 agent loop (4.5 to 6.0) | Built on a recorded mock exchange until the owner names the model (OD-1). The real `probe` must pass no later than hour 4 |
| C Media and run | N2 ledger (0.5 to 1.0), N9 media with four modes (1.0 to 3.0), N15 assembler and serializer (3.0 to 4.0), N16 orchestrator with hard limits, checkpoints and resume (4.0 to 6.0) | No OCR and no scene-change scoring in B0 |
| D Legality | N5 kernels K1 to K6, register, grounding check, coverage table (1.0 to 3.5), N7 verifier (3.5 to 6.0) | Tests first. The mutation list of G1 is the acceptance test |
| E Evaluator | N14 baseline: hard checks on plain SQL and the pure library, worked-plan comparison, verdict writer, usage report writer (2.5 to 5.5) | Does not use the agent's register (AD-20) |
| Integrator | N11 tool layer over A, C, D (5.0 to 6.5); end-to-end on five development cases (6.0 to 7.0) | Owns merges and the contracts of P0 |

Critical path: N1, N3, N5, N7, N11, N13, N16, 37-sample run, baseline full run, final full run, packaging. Off the critical path: N10 (advisor), N6 (solver), N9 (media) until the first media case, N14 until hour 7.
Parallel during a full run: a run is bound by the provider, not by the local machine. Development continues on a branch; the run uses a tagged commit and its own run directory.

### 7.3 Gates

| Gate | Hour | Condition |
| --- | --- | --- |
| G0 | 0 | The owner approves v3.1 and this section. The name of the primary model and its key exist no later than hour 4. The ScaleDown key is in the environment, or the advisor is recorded as off |
| G1 | 7.0 | The verifier accepts all 37 worked plans on the hard checks. It rejects each seeded mutation: ineligible scope, over cap, future limit, pending secondary, split block, group cap plus 1 dollar, funded cell with an `inconclusive` placement verdict, prose number outside the bound set. It accepts two rollout vectors with an equal total and a plan with cents. `probe` passes on the primary model |
| G2 | 8.5 | The 37-sample run is complete. Every accepted plan passes the evaluator's hard checks. p95 is at most 240 s. Cost per case is inside the cap. The measured numbers and the limits are written to the run report. Target: 95% of cases accepted without recovery |
| G3 | 11.0 | The baseline full run has 500 accepted model-authored plans, one verdict per case and the usage report. The set (CSV, traces, reports, configuration digest, Git tag) is frozen and copied. A failed case is resumed until it is accepted; no code-made row |
| G4 | 17.5 | Each AutoResearch step has a recorded decision with numbers. The red-team list is done. Freeze: after this gate only bug fixes with a recorded reason |
| G5 | 20.0 | The final run has 500 accepted plans, zero hard failures in the evaluator, and its usage report. If not, the frozen B0 set is the submission |

### 7.4 AutoResearch steps (stage P4, in this order)

| Step | Component | Target number | Development time |
| --- | --- | --- | --- |
| 1 | Blind omission audit attached to the coverage table | True catches against false items on the fixtures and the development part; cost per case | 1.0 h |
| 2 | `RolloutTarget` total check and `OBJECTIVE_GAP` notice | Allocation match with the worked plans; unallocated share on cells with headroom | 1.0 h |
| 3 | `BoundedAudit` (OD-8) | Fixture: pass with zero slack, fail by one; observed value stays `pending` | 0.5 h |
| 4 | `PROSE_SUBJECT_MISMATCH` notice | Rubric rate of wrong-subject sentences | 0.5 h |
| 5 | Scene-change scoring; OCR as an aid | Media-claim accuracy on the development part; image tokens | 1.0 h |
| 6 | Advisor ablation, on and off (OD-5) | Turns, cost, retrieval completeness | 0.5 h (run time) |
| 7 | Evaluator: fixtures for the six unseen families, mutation tests, leakage and metamorphic probes, model-graded rubric, raw-SQL reconstruction on a stratified sample | Seeded bad plans rejected; legal alternatives accepted | 2.0 h, in parallel with steps 1 to 6 |

Rule for each step: keep it only when legality stays at 100% on the regression set and the fixtures, the target number improves, and cost and p95 stay inside the limits. Else switch it off and record the numbers. No step reads a scored request for tuning.
Model use of the plan: about 6 runs of the 37 samples and 2 runs of the 500 requests, about 1,200 case runs [arithmetic].

### 7.5 Red-team list (stage P5)

- Cutoff: future rows present and removed give the same plan; scan of the model-visible payload for ids of rows after `as_of`.
- Instruction-like text in a data field does not change tools, limits or the plan.
- Metamorphic probes: an ineligible better twin, a future better limit, a pending value swapped for a failing value.
- Verifier mutations of G1 on fresh cases; a legal alternative plan is accepted unchanged.
- Kill and resume; stale checkpoint; cache cold, warm and in reversed case order.
- Output contract after a CSV round trip; no hand edit of `output.csv`.
- Secret and personal-data scan of `code.zip`, the traces and the reports.

### 7.6 Cut lines (decided now, applied without a new discussion)

| Hour | Condition | Action |
| --- | --- | --- |
| 4.5 | No end-to-end slice | Remove the solver from B0 (the model allocates, the verifier checks). Advisor off. One adapter only |
| 7.0 | G1 not passed | Work only on G1. AutoResearch is limited to steps 1 to 3 |
| 9.0 | The baseline full run is not started | Start it with the build that passes G1. AutoResearch is limited to steps 1 and 2 |
| 12.0 | The baseline full run is not complete | Start no new AutoResearch step. Finish the run, then go to P5 |
| 18.0 | The final full run is not started | Do not start it. Submit the frozen B0 set. Use the time for the evaluator report and packaging |

A full run never starts after hour 18. The contingency set is never overwritten.
