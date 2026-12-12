# Independent review packet: selected architecture v1 ("Ledgered Autonomous Planner")

Prepared by Fable 5.2 (`claude-fable-5-2`) on 2026-12-12 for an independent critique.
This packet is self-contained. It holds: (1) the task, (2) the owner's complete foundational rulebook, verbatim, (3) the relevant dataset findings, (4) the selected architecture, (5) the unresolved assumptions.
Tags: **[measured]** = produced by a read-only script on the dataset. **[estimate]** = not measured; an architectural expectation.

---

## Part 1. Task summary (from the official challenge documents)

HackerRank Orchestrate December 2026, "Are the Campaigns Working?". For each of 500 scored requests (30 campaigns) write one plan row:
`case_id, allocations_json, unallocated_budget_usd, decision_metrics_json, creative_recommendations_json, comparisons_json, evidence_refs_json, rationale`.

- The plan funds `(ad, scope)` pairs in whole USD. `unallocated_budget_usd = budget - sum(allocations)`, from rollout allocations only (test costs never reduce it).
- Use only evidence available by `as_of`. Fund eligible scopes only. Respect scope caps, ad-specific limits, the budget and the secondary-metric limit. "Leave unsupported spending unallocated and explain what would change the plan."
- Inspect copy, image or video when a creative detail could change the decision; cite the exact timestamp, image detail or line of copy. Video segment timestamps are measured from the start of the original video. When the request depends on which portion played, include the window bounds.
- Completed A/B comparisons: report both arms, what changed, how both metrics moved. Give a creative element credit only when the comparison isolates it. Proposed tests: arms, varied, held fixed, decision rule; when the request gives prices, `estimated_cost_usd` (both arms plus one-time fees), `available_for_test_usd` (budget left after rollout), `fits_budget`; `fits_deadline` only when the request gives a deadline.
- Peer ads give ideas. Peer performance is a benchmark only when goal, audience and measurement window are comparable.
- Statuses: `confirmed`, `pending`, `unavailable`, `partial_window`, `projected`. `null` = pending or undefined. `0` = measured zero. `meets_limit` is `true`, `false` or `null`.
- Also required: an evaluator with one verdict per case, scored agent traces, a token and cost report. `output.csv` must be produced by the solution, never edited by hand. UTF-8, LF, compact JSON.
- Scoring considers: eligible ads and placements, budget reconciliation, objective and secondary limit, and whether metrics, creative recommendations, comparison findings or test proposals, citations and rationale follow from the evidence at `as_of`.

Data stores: `marketing_requests.csv` (500), `sample_marketing_requests.csv` + `sample_output.csv` (37 worked plans, the only labelled data), 30 campaign briefs, and SQLite stores `ads` (221; 14 peer), `case_scopes` (1,239), `delivery_report` (2,155), `outcome_reports` (4,571 snapshots), `secondary_reports` (2,193 snapshots), `ad_limits` (792 rows, versioned, with free-text `reason`), `ab_tests` (98 comparisons, free-text design fields), `video_segment_metrics` (594 rows), `media/` (60 JPEG, 28 MP4 with audio).

---

## Part 2. The owner's foundational rulebook (verbatim)

### Foundational Rulebook
- Build a modular, model-agnostic framework with a unified LLM interface.
- Integrate ScaleDown AI for intent classification and tool selection; verify supported capabilities at https://scaledown.ai/.
- Give one primary LLM full autonomy over reasoning, planning, investigation, tool usage, and decision-making.
- Enable iterative investigation with complementary, powerful, typed tools.
- Maintain a per-request evidence ledger with traceable provenance.
- Enforce temporal filtering before evidence reaches the agent.
- Support multimodal inspection, complex free-text constraints, numerical optimization, and uncertainty reasoning.
- Implement intelligent caching, batching, concurrency, bounded retries, timeouts, checkpointing, and resumability.
- Enforce native structured outputs wherever supported.

### Deterministic Boundaries
Explicitly distinguish model-owned decisions from deterministic operations.
Use deterministic code for:
- Database joins, temporal filtering, snapshot selection, and evidence integrity.
- Metric calculations, arithmetic, statistical computations, and unit conversions.
- Explicit eligibility, permissions, budget reconciliation, scope/ad/shared caps, fulfillment limits, and indivisible-block constraints.
- Secondary-limit verification, test feasibility, deadline calculations, and formal constraint checking.
- Tool argument validation, schema validation, identifier verification, cross-field consistency, and output serialization.

Use the LLM for semantic interpretation, contextual reasoning, investigation strategy, evidence relevance, creative analysis, trade-offs, comparison interpretation, and final decisions.
Expose mathematical solvers as agent-callable tools, not autonomous decision overrides.
Extract semantic constraints into typed representations and enforce verified constraints deterministically.
Accept legal agent decisions unchanged. Reject illegal decisions with precise violation reasons and allow correction.
Never use hardcoded decision trees, regex-driven semantic routing, case-specific rules, or deterministic heuristics to replace model reasoning.
Follow construct-then-verify. Do not prematurely force abstention.
Define explicit policies for missing evidence, uncertainty, contradictions, and exhausted investigation budgets.

### Owner directions on open decisions (to be applied after verification against evidence)
- H-1: Treat NULL scope caps as no explicit scope-level ceiling unless evidence establishes otherwise.
- H-2: Determine `remaining_capacity` semantics from definitions, units, constraints, and examples.
- H-3: Break primary-performance ties using evidence strength, secondary-limit headroom, and uncertainty. Use stable ordering for otherwise equivalent choices.
- H-4: Enforce the brief's testing allowance when explicitly binding; distinguish it from remaining rollout budget.
- H-5: Accept any legal, evidence-supported allocation achieving the required objective unless an exact allocation is explicitly required.
- H-6: Allow 2025 deliveries when scope, measurement window, comparability, and temporal requirements permit.
- H-7: Prioritize accuracy and reliability while minimizing unnecessary latency, tokens, and API costs.

---

## Part 3. Relevant dataset findings

All items are [measured] unless marked.

### 3.1 Structure
- Join chain, 0 orphans: `request.case_id -> case_scopes -> delivery_report (scope_id, ad_id) -> outcome / secondary / segments / ab_tests by delivery_id`. `scope_id` belongs to one case. `ad_id` recurs across cases (never key evidence by `ad_id` alone). Peer ads and peer scopes (`case_id` NULL) link only through `ads.campaign_id`.
- Scored cases are small: median 2 scopes (max 4), 1 eligible scope, 3 deliveries (max 6), 2 ads (max 4). Samples are larger (median 4 scopes, 16 deliveries).
- Objectives: `cost_per_outcome` 418, `net_value` 52, `max_confirmed_outcomes` 30. Secondary operator `<=` 490, `>=` 10. Budgets 120 to 215 USD, whole dollars. `decision_deadline - as_of` is 2 to 4 days.
- 21 request archetypes; 41 requests are bespoke. Question length: 2 to 14 sentences, median 4.

### 3.2 Time and snapshots
- Visibility rule: `reported_on <= as_of`; limits also need `effective_on <= as_of`. Future rows are in the same tables: 54 scored outcome rows, 11 scored secondary rows, 184 scored limit rows with `effective_on > as_of` (116 of these also reported after `as_of`; 68 are announced but not yet in force).
- Snapshots are append-only per `(delivery, event | metric, reported_on)`. Latest visible wins. `report_id` order is not time order. 82 series are restated (for example 216 then 96). 32 series are pending at `as_of` and settle later.
- Pending rows have NULL count and a `settles_on` date. Missing rows mean `unavailable` (42 scored cases miss an outcome row on a delivery; 52 miss a secondary row). `partial_window` is signalled only by text in `measurement_definition` ("The final day is a partial export.").
- Sensitivity on 438 simple scored cases (allocations that change under a typical mistake): ignore eligibility 306; ignore ad limits 108; ignore secondary limit 73; use all limit versions 70; NULL cap read as 0: 61; ignore `as_of`: 33; pending secondary read as pass 10.

### 3.3 Metrics
- Reproduced on all 37 worked plans: cost per outcome = sum spend / sum outcomes; net value = n x unit value - spend (with incentive: n x (value - incentive) - spend); rate = 100 x numerator / denominator; equality passes both operators. 26 cells sit exactly on the limit; 6 flip under whole-number rounding.
- A funnel count is not the qualifying outcome. 20 deliveries carry two secondary metrics. 10 `(scope, ad)` cells have several deliveries (pool by summing counts, never average rates).
- Worked plans: allocation reproduced 37 of 37 by a greedy rule; every funded cell (59 of 59) is in an eligible scope and has a confirmed outcome and a confirmed passing secondary; all amounts are whole dollars; 752 of 752 cited `source_id`s resolve and are dated at or before `as_of`.

### 3.4 Constraints that exist only in text
- **Shared cap** (18 requests): "The shared cap covers ad_135 and ad_136 together. The shared cap published and effective on 2026-09-29 was $133. The shared cap published and effective on 2026-10-05 is $110." The per-ad limits in force sum to 125. In 9 of 18 cases the shared cap is below that sum; in 9 it is equal. No shared-cap version is dated after `as_of`.
- **Indivisible block** (10 requests): "Book at most one complete block at its signed amount. No partial blocks. For each block, divide its quoted budget by the historical spend on that ad and multiply by the qualifying outcomes from that same delivery. Round the projected count down to a whole outcome. Use the settled historical secondary rate to check eligibility." Block prices are signed `ad_limits` rows ("Signed indivisible booking ... $150 total"); a provisional quote row is superseded. In `case_54` the projections are 11 (block of $150) and 7 (block of $71) with a budget of $160; the cheaper cost-per-outcome ad gives fewer whole outcomes.
- **Net-value reservations** (10 requests): "The reservations are full-budget alternatives. Use at most one and leave the budget unallocated if neither offers positive net value. ... project whole qualifying outcomes by multiplying its reservation price by historical outcomes per historical ad dollar and rounding down. Use the signed contribution per qualifying order before incentives, subtract the per-order incentive in this request, then subtract the reservation price." Contribution per order is in the signed limit row text ("Contribution is $9.20 per qualifying order ..."); a "next-cycle finance revision" row is dated after `as_of`. In `case_59` the ad with fewer projected outcomes has the higher net value (46.65 against 26.00). One projection equals 28.998 before the floor.
- **Net-value product block** (6 requests): contribution per ad is given in the request text with an effective date.
- **Minimum evidence** (40 requests): "Require at least N confirmed outcomes before funding an unproven option." No eligible confirmed cell is below N; in 20 cases the unproven option has a pending outcome.
- **Audited floor** (10 requests, operator `>=`), with clauses such as "The first-attempt floor and the zero-misroute requirement apply separately."
- **Test terms** in limit text: media per arm, one-time setup fee, recipients required per arm, recipients assignable per day, review days, start date; the deadline is in the request. Worked plans: `available_for_test_usd = budget - rollout`.
- **Creative or placement requirements**: request text ("Placement approval requires the shipped creative to use football-season first-app-session explainer") or signed limit rows ("Signed trafficking handoff ... The training-story slot needs the forward-facing outdoor running footage with the training caption. A fit-only side profile does not satisfy this placement. ... Apply the limit to the footage that actually played in this placement."), with a superseded preliminary row and a future "next booking proposal" row beside it (30 cases, 3 rows per ad).
- **Limit version families**: provisional / current signed / next window (68 cases); provisional / updated operations approval / next release (34 cases; in 17 the updated row sets cap 0 and `remaining_capacity` 0).
- `remaining_capacity`: 18 rows; 17 are 0 with `max_spend_usd` 0; one sample row has 12 beside `max_spend_usd` 55 and the worked plan allocates $55 to that cell.
- NULL scope cap on an eligible scope: 80 scopes; 62 have an ad limit in force; 18 have none and sit in plain "Which creative earns the next $N" or simple next-dollar requests. Cap 0 exists separately (20 scopes).
- Briefs carry a "Testing allowance" (220 to 420 USD). The word "allowance" occurs in no request and no worked plan.

### 3.5 Creative, media, A/B, peers
- 31 scored cases have eligible, passing cells with identical spend and outcome count. 20 are placement-review requests with an explicit creative requirement; 11 are bespoke ("reconcile the signed placement note with the actual art and button"). In one checked case the ad with more secondary headroom is not the ad that the creative requirement names.
- 236 scored cases contain a video ad. Segment rows exist for 270 deliveries; 633 video deliveries have none. The played window can be a short part of the video. In one checked case two ads share one MP4 and differ only in the played window (0.4 to 4.4 s and 31.7 to 35.8 s of 53.94 s); frames from the two windows show different scenes and the scene changes inside the 4 s window.
- Request wording counts: timestamp or window 118; image detail 74; copy line 46; caption or overlay 7; audio 0.
- 8 ads have no media; 3 have NULL copy; 18 have NULL CTA; 6 carousels (several paths in one field).
- A/B: 98 comparisons (96 scored). Validity is described only in free text (`assignment_method`, `changed_element`, `held_fixed`). 12 are confounded by a second change, 1 is contaminated, 26 have arm impressions that differ by more than 5%, 11 have a pending or missing arm secondary, 14 have an arm with two deliveries, 4 have an arm in an ineligible scope.
- Peers: 14 ads, 45 deliveries; peer events use their own definitions; 8 rows use 14-day windows against 7-day client windows. 57 requests name a delivery as a "reference extract" (40 in an ineligible scope of the same case, 17 peer).
- 43 scored cases have only deliveries older than 180 days. No request has wording about recency.
- No instruction-like text was found in requests. Free text exists in ad copy, limit reasons and definitions.
- OCR smoke test on one creative (RapidOCR): readable but with spelling errors ("WIMNING", "Partmer").

### 3.6 ScaleDown (from its public documentation, not tested; no API key available yet)
Products: Compress (`POST /compress/raw/`), Summarize, Extract (schema-driven extraction, supports `response_format` JSON schema and image input), Classify (Decisions API `POST /v1/scaledown`, model `classify-1`, question types `choice`, `noul`, `score`), Toolcall (OpenAI-compatible `POST /v1/chat/completions`, model `toolcall`, returns exactly one tool call, up to 64 tools, no streaming, median latency about 750 ms by its own report). Auth header `x-api-key`. No Python SDK confirmed; the OpenAI SDK works against `https://api.scaledown.ai/v1`. "Intent classification" is not a named product.

---

## Part 4. Selected architecture v1: Ledgered Autonomous Planner

### 4.1 Principle
One primary LLM owns interpretation, investigation and the final decision. Deterministic code owns evidence access, arithmetic and legality. The model constructs a plan; code verifies it; the model corrects it. Legal plans are accepted unchanged.

### 4.2 Diagram

```
                      +-------------------- Run orchestrator (CLI) ---------------------+
                      | asyncio worker pool, per-case checkpoint, resume, usage meter,  |
                      | trace writer, budget governor                                   |
                      +---------------------------------+-------------------------------+
                                                        |
 dataset/ (read-only) --> [L1 Evidence gateway] --> CaseSandbox (visible rows only, immutable)
                                 |                       |
                                 |                +------+--------+
                                 |                | L2 Evidence   |<---- every tool result, derived value,
                                 |                |    ledger     |      media observation, constraint
                                 |                +------+--------+
                                 v                       |
                          Dossier (deterministic prefetch: request, brief, cells, limits, A/B, segments)
                                 |
        [L5 ScaleDown advisor] --+--> hints (intent facets, suggested tools, optional media prefetch); never a gate
                                 v
                    +------------------------------------------+
                    | L6 Primary LLM agent loop                |
                    | (unified LLM interface, native tool      |
                    |  calling, strict structured output)      |
                    +---+----------------------------------+---+
                        | tool calls (validated)           | submit_plan(PlanDraft)
                        v                                  v
        +---------------------------------+     +------------------------------+
        | L4 Typed tools                  |     | L7 Constraint register +     |
        |  evidence / limits / A/B /      |     |    legality verifier         |
        |  media (frames, OCR) / calc /   |     |  accept | reject(violations) |
        |  solver / test planner /        |     |  + advisories                |
        |  constraint register / query    |     +---------------+--------------+
        +---------------+-----------------+                     | accepted, unchanged
                        |                                       v
                 L3 Deterministic library            [L8 Assembler + serializer] --> output.csv row,
                 (exact metrics, statistics,                                         trace, usage
                  dates, projections)                                       [L9 Evaluator reads traces]
```

### 4.3 Components

**L1 Evidence gateway (deterministic; the only reader of `dataset/`).**
- Opens every SQLite file read-only. For one case it builds an immutable `CaseSandbox`:
  - the request row and the parsed brief;
  - client scopes of the case; ads seen in its deliveries; campaign peer ads with their peer scopes and deliveries;
  - outcome, secondary, A/B and segment rows with `reported_on <= as_of`; limit rows with `reported_on <= as_of`;
  - a resolved view: latest visible snapshot per series (tie on `reported_on`: higher `report_id`, flagged); full visible history kept, each row tagged `current` or `superseded`;
  - limit rows tagged by dates only: `in_force` (latest `effective_on <= as_of` per `(scope, ad)`), `superseded`, `announced_not_effective` (`effective_on > as_of`).
- Rows reported after `as_of` are never loaded into the sandbox. No tool, including the free query tool, can reach them. The gateway records only the count of withheld rows, for the trace and the evaluator; the agent never sees the count.
- The sandbox exists in two forms built from the same rows: frozen typed records, and an in-memory SQLite database for the read-only query tool.
- All free text from data is passed as quoted data fields in tool results. It is evidence, never instruction.

**L2 Evidence ledger (per request, append-only).** Entry kinds:
- `E` source row: `source_id` (dataset identifier, for example `outcome-report_812`), table, key, `reported_on`, `effective_on`, visibility class, the tool call that first surfaced it, content hash.
- `D` derived value: formula id, input entries, exact value (rational), display value, unit, status.
- `M` media observation: ad, media path, frame timestamps, played-window bounds, OCR text, and the model's stated observation.
- `C` constraint: type, parameters, source entry, quote, verification result.
Every output citation must resolve to an `E` entry that was surfaced to the agent in this request.

**L3 Deterministic library (pure functions, exact arithmetic with `fractions.Fraction` and `decimal`).**
Metrics (cost per outcome, counts, net value, rates, per-$100, funnel shares), pooling, exact limit comparison by cross-multiplication, status resolution, block and reservation projections with floor, stress tests, Wilson intervals and two-proportion difference intervals, A/B diagnostics (impression imbalance, arm status, arm scope eligibility), test cost and calendar, unit conversions (milliseconds to `mm:ss`).

**L4 Tools (typed input and output, pydantic-validated, every result ledgered).**

| Tool | Purpose | Notes |
| --- | --- | --- |
| `get_cell_evidence(scope_id, ad_id)` | Deliveries, funnel, visible snapshot history, definitions, windows | The dossier already holds the resolved view |
| `get_limits(scope_id?, ad_id?)` | All visible limit versions with class and full reason text | |
| `get_comparison(comparison_id)` | Arms, deliveries, design text, pooled arm metrics, diagnostics, intervals | Validity judgment stays with the model |
| `get_creative(ad_ids)` / `get_peer_ads()` | Copy, CTA, media metadata; peer ads with their definitions and windows | Peer rows carry a comparability flag set (window, event) |
| `get_video_segments(delivery_id)` | Segment bounds and engagement, derived retention and CTA rate | |
| `inspect_media(ad_id, delivery_id?, at_ms[] \| window \| "played_windows", detail)` | Returns frames or the image as image blocks, with timestamps, plus OCR text | Frames are sampled inside the played window when a delivery is given: boundaries plus at least 1 frame per second, with denser sampling on request. Timestamps are from the original video |
| `calc(operation, inputs)` | Typed calculators over ledger values; returns a `D` entry | The model never does arithmetic in free text |
| `register_constraint(typed constraint, source_id, quote)` | Proposes a semantic constraint | See L7 |
| `solve_allocation(objective, options)` | Exact optimum under all structural and registered constraints; returns the best plan, runners-up, binding constraints, per-cell headroom | Advisory. CP-SAT, single worker, fixed seed |
| `plan_test(terms)` | `estimated_cost_usd`, delivery days, result date, `fits_budget` against a given rollout, `fits_deadline` | |
| `check_plan(draft)` | Dry run of the verifier | Same code as the final gate |
| `query_evidence(sql)` | Read-only SELECT on the sandbox database | For bespoke needs; rows returned are ledgered |
| `submit_plan(PlanDraft)` | Final answer | Strict JSON schema |

**L5 ScaleDown advisor (advisory only).**
- Classify (Decisions API): one call per request with yes/no facet questions (needs media inspection; asks for a completed-comparison review; asks for a proposed test; asks for test cost or timing; block or alternative booking; group cap in text; peer or reference extract; new creative brief; conditional spend) and one `choice` question for the main intent.
- Toolcall: given the request and the tool catalog, returns one suggested first tool call. If the suggestion is a read-only tool with valid arguments, the orchestrator runs it as a speculative prefetch and puts the result in the dossier under a "prefetched" label.
- Effects are limited to: a hints section in the dossier, the speculative prefetch, and the step-budget tier. It never removes a tool, never routes to a different prompt or code path, never changes verification.
- Fallback: time-out 2 s, one retry, then no hints. The agent runs with the full toolset and the default budget tier. Results are cached by request hash.

**L6 Primary agent loop.**
- Unified interface `LLMClient.complete(messages, tools, response_schema, images) -> Completion(usage, tool_calls, parsed)` with adapters for OpenAI-compatible APIs (OpenAI, OpenRouter, others) and the Anthropic API. Model, temperature, effort and limits come from configuration. The primary model must support tool calling, strict structured output and image input.
- Context: a static system prompt (role, policies, output contract, tool guide; identical for all cases, cached as a prompt prefix), then the dossier. The dossier is built by code and holds: request fields and question split into numbered sentences; the brief; scopes with eligibility and caps; one row per `(scope, ad)` cell with resolved primary and secondary values, statuses, exact pass or fail, limit in force; all visible limit rows with reason text and class; A/B rows; segment rows; creative text; flags (pending with `settles_on`, restated, announced-not-effective, old delivery age, weak denominator, identical-metric cells). Scored cases are small, so this fits in a few thousand tokens [estimate].
- The model then investigates as it chooses, registers constraints, may call the solver, and submits.
- **Clause coverage**: with the plan, the model returns a map from every numbered request sentence and every in-force limit reason text to one of `constraint` (with the constraint id), `definition`, `deliverable`, `context`. Code checks only that every text unit is mapped. This is a completeness check, not routing.
- Budgets: step limit by tier (8 / 14 / 20), token limit, wall-clock limit per case.

**L7 Constraint register and legality verifier (deterministic).**

Structural constraints (from structured fields; always on):
1. Identifiers exist in the sandbox; the funded ad is a client campaign ad; the `(scope, ad)` cell has at least one delivery.
2. Scope `eligible = 1`.
3. Whole-dollar positive amounts; `sum <= budget`.
4. Scope cap: NULL adds no ceiling; 0 blocks; otherwise the scope total is at most the cap.
5. Ad limit in force: allocation to the cell is at most `max_spend_usd`.
6. `remaining_capacity`: 0 blocks; a positive value requires `floor(allocation x outcomes / spend) <= remaining_capacity`.
7. Secondary limit: the funded cell's pooled secondary is `confirmed` and passes by exact comparison. Pending or unavailable is not a pass.
8. Evidence support (policy P-EVID, default on): the funded cell's primary outcome is `confirmed` with a count above zero.

Semantic constraints (proposed by the model from text, then verified and enforced):

| Type | Parameters | Enforcement |
| --- | --- | --- |
| `GroupCap` | cells or ads, cap, effective date, family id | sum over the group at most the cap; among dated versions of one family code selects the latest with date `<= as_of` |
| `IndivisibleBlock` | cell, price | allocation is 0 or exactly the price |
| `AtMostOne` / `MaxBlocks` | set, k | count of funded members at most k |
| `MinConfirmedOutcomes` | n, applies-to | funded cells need a confirmed count of at least n |
| `CellExclusion` | cell, kind (creative compliance, placement requirement, stock, other), supporting media observation or row | allocation is 0 |
| `AdditionalMetricLimit` | metric, operator, limit | same check as the secondary limit |
| `UnitEconomics` | ad or cell, contribution, incentive, effective date | feeds `calc` net-value operations |
| `ProjectionRecipe` | kind, rounding | feeds `calc` projections |
| `PositiveNetValueRequired` | | funded cells need projected net value above 0 |
| `TestTerms` | media per arm, setup fee, recipients, per day, available, review days, start, deadline | feeds `plan_test` |
| `TestBudgetCeiling` | amount, basis | used only when a quote makes the allowance binding (H-4) |
| `OutputCondition` | simple predicate over a ledger value, required or forbidden output element | consistency check on the plan |

Grounding check for a proposed constraint (all deterministic):
1. The source is a ledger entry in this case (request text, brief, limit row, A/B text), and the quote is a verbatim substring of it after whitespace and quote-mark normalisation.
2. Every number, date and identifier parameter is anchored in the quote or is an identifier that exists in the case.
3. Date validity: a constraint dated after `as_of` is stored as context and not enforced. A quote from a limit row grounds a binding constraint only when the row's class is `in_force`.
4. Type sanity (non-negative caps, positive prices).
Result: `accepted` (enforced from then on) or `rejected` with a reason. The model can amend or withdraw its own constraint with a stated reason; every change is in the trace.

Verifier on `submit_plan` (hard violations give a rejection with exact reasons; at most 3 correction rounds):
- all structural and accepted semantic constraints;
- every citation resolves to a visible, surfaced ledger entry; the rows behind each funded cell's primary and secondary value, and each limit that bounded an allocation, are cited (the verifier lists missing ids; the model writes the detail text);
- comparisons: `analyzed` entries use a visible `comparison_id` and its recorded arm ids; `proposed` entries use a null id; feasibility fields equal the `plan_test` result computed against the final rollout;
- output contract types and the null / zero convention;
- clause coverage is complete.

Advisories (returned to the model once; the model may revise or keep its plan with a stated reason; never a rejection):
- objective gap against the solver optimum under the same constraints;
- budget left unallocated while a legal passing cell has headroom;
- a number in free text that matches no ledger value;
- a cited timestamp outside the played window of the cited delivery;
- peer benchmark used where the comparability flags differ;
- weak-denominator pass (interval crosses the limit).

**L8 Assembler and serializer.** The model writes: allocations (ad, scope, whole dollars), which cells to report and their role, creative recommendations, comparisons (design, finding, decision rule), evidence details, rationale. Code fills: every metric value, unit and status from `D` entries; `meets_limit`; `unallocated_budget_usd`; test feasibility numbers; then writes compact JSON, UTF-8, LF with a CSV library. Rows are written in request order from per-case checkpoint files. Nothing is edited by hand.

**L9 Evaluator (separate package; outline only).** Reads traces and plans. Hard checks reuse the gateway and verifier library. An independent oracle (solver) scores objective value. Leakage and metamorphic probes run on synthetic variants. A model-graded rubric covers reasoning and creative claims. One verdict per case.

### 4.4 Execution lifecycle for one request
1. Load the checkpoint; skip if a completed result with the same configuration hash exists.
2. Gateway builds the sandbox; ledger starts; dossier is built.
3. ScaleDown advisor runs (in parallel with step 2); hints and optional prefetch are attached.
4. Agent loop: the model reads, calls tools, registers constraints, optionally calls the solver and `check_plan`.
5. `submit_plan`; the verifier accepts, or rejects with violations (up to 3 rounds); advisories are answered once.
6. Assembler builds the row; the trace (prompts, tool calls, ledger, verdicts, usage) and the checkpoint are written atomically.
7. After all cases: the serializer writes `output.csv`; the usage report and the evaluator run.

### 4.5 Policies

| Situation | Policy |
| --- | --- |
| Missing evidence | Status `unavailable`; the cell cannot be funded; the plan says what is missing. Missing media gives a typed `MEDIA_UNAVAILABLE` result; no visual claim |
| Pending evidence | Value `null`, status `pending`, `settles_on` reported; not fundable; the rationale says what would change the plan |
| Uncertainty | Statuses and intervals are computed by code. Small bases are flagged. After all filters, ties are broken by: larger confirmed base, wider secondary margin (interval-aware), no pending parts, then lower `scope_id` and `ad_id` (H-3). The model may choose differently with a stated reason |
| Contradictions | Limits are conjunctive: the most restrictive applies. For one quantity with several dated values, the latest in force at `as_of` applies. If two in-force sources disagree on a value, the model must state the conflict; for caps the verifier enforces the lower value |
| Constraint precedence | (1) temporal visibility; (2) request fields: budget, objective, secondary limit; (3) eligibility, scope cap, ad limit, capacity; (4) binding request-text clauses in force; (5) binding limit-text clauses in force; (6) brief as context; (7) objective among the survivors; (8) tie-break; (9) style conventions of the worked plans |
| No legal cell | Allocation `[]`, `unallocated = budget`, all other sections still filled. Abstention is never forced by code: it is the model's decision or the result of the legality checks |
| Exhausted investigation budget | Soft limit: a "finalise now" message. Hard limit: one final call with only `submit_plan` available. Then, in order: a fresh attempt on resume; the configured fallback model; the last draft that passed `check_plan`; a degraded row (no allocation, deterministic metrics, stated reason). Degraded rows are listed in the run report and the run exits non-zero unless explicitly allowed |
| Transport or schema failure | SDK retries plus bounded exponential backoff with jitter; per-call time-out; tool argument errors are returned to the model as typed errors; circuit breaker per provider |
| Injection | Data text is data. The system prompt states it. Tool results are structured fields |

### 4.6 Efficiency
- One loop per case; the dossier removes most retrieval turns. Expected 4 to 8 model turns per case [estimate].
- The static prefix (system prompt and tool schemas) is cached by the provider. Media frames are downscaled, grouped in labelled contact sheets and cached on disk by `(file hash, timestamp, size)`. OCR results and ScaleDown answers are cached. LLM responses are cached by request hash for resumed runs.
- Concurrency: 4 to 8 cases in parallel with a rate-limit-aware semaphore.
- Determinism: temperature 0 where supported, logged seeds, single-thread solver, stable ordering.

### 4.7 Tooling (selected, installed and pinned in `code/requirements.txt`)
Python 3.11; stdlib `sqlite3` (read-only URIs), `fractions`, `decimal`, `asyncio`, `argparse`, `tomllib`; `pydantic` 2 and `pydantic-settings`; `openai` and `anthropic` SDKs behind the unified interface; `httpx`; `tenacity`; `diskcache`; `ortools` (CP-SAT); `numpy`, `scipy`; `pillow`; `av` (PyAV) for frames at millisecond offsets; `rapidocr` on `onnxruntime`; `rapidfuzz`; `python-dateutil`; dev: `pytest`, `hypothesis`, `ruff`. Optional and not installed: `faster-whisper` for audio transcripts.
Smoke test [measured]: CP-SAT returns 72 + 38 for the `case_82` numbers; PyAV decodes frames at the exact requested milliseconds; RapidOCR reads overlay text with errors.

---

## Part 5. Unresolved assumptions (please challenge these)

| # | Assumption | Basis | Risk |
| --- | --- | --- | --- |
| U1 | NULL scope cap means no scope ceiling | H-1; cap 0 is a separate value; plain requests would otherwise have no plan | No worked sample has this situation; 61 allocations depend on it |
| U2 | `remaining_capacity` is a fulfilment count; 0 blocks; positive bounds projected outcomes | One sample row; file description "spend or fulfillment limits" | One row cannot separate "bound" from "informational" |
| U3 | Funding requires a confirmed primary outcome above zero (P-EVID) | 59 of 59 funded cells in worked plans; "Leave unsupported spending unallocated" | It is a default policy, not a quoted rule. It limits the model |
| U4 | The shared cap, per-ad limits, scope caps and budget all apply together | Data inspection | No worked sample |
| U5 | The official scorer accepts any legal optimal plan, not one vector | H-5 | Unknown scorer |
| U6 | The whole resolved case fits in the dossier, so few tool turns are needed | Case sizes | Token cost is not measured |
| U7 | A single model call can judge creative compliance from sampled frames | One checked case | Sampling can miss a short scene; vision errors are not caught by code |
| U8 | The model will extract every binding text clause; the clause-coverage map is enough to prevent omissions | Design | A sentence can be mapped as `context` wrongly |
| U9 | ScaleDown Classify and Toolcall behave as documented | Documentation only | Not tested; no key yet |
| U10 | Audio is not needed | 0 requests mention audio | The problem statement lists audio as a creative tag |
| U11 | Tie-breaks after filters follow H-3; creative compliance comes first | 31 identical-metric cases | The verifier cannot check a creative judgment |
| U12 | The numeric recipes in request text (floor, per-dollar projection) are applied exactly as written | Request text | No worked sample for blocks or reservations |
| U13 | Withdrawal of a registered constraint by the model is allowed with a reason | Autonomy rule | It weakens deterministic enforcement |
| U14 | The degraded row (last step of the budget ladder) is acceptable | The CSV needs 500 rows | It is a code-made abstention |
