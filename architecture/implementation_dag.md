# Implementation DAG (dependency-aware plan for Phase 3)

Author: Fable 5.2. Date: 2026-12-12. Status: plan only. No node is started. Start needs owner approval of `final_architecture.md` (v3).
Version: updated after the second review (Astra 6.3). Section 6 lists the added scope and acceptance checks per node. Where section 2 and section 6 differ, section 6 applies.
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
