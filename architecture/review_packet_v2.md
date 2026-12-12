# Independent review packet v2: selected architecture v2 ("Ledgered Autonomous Planner")

Prepared by Fable 5.2 (`claude-fable-5-2`) on 2026-12-12 for an independent critique.
This packet is self-contained. It holds: (1) the task, (2) the owner's complete foundational rulebook, verbatim, (3) the relevant dataset findings, (4) the selected architecture v2, complete, (5) the unresolved assumptions and risks (inside Part 4, sections 16.3 and 17, and in Part 5).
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

### 3.7 Findings measured after architecture v1 (all [measured])
- All 10 audited-floor requests hold more than one visible secondary metric. Example: the request field holds a first-attempt share with operator `>=` and limit 94 (window 7 days); the request text adds "Require zero live-mode misroutes in the separate live-mode routing review. The first-attempt floor and the zero-misroute requirement apply separately."; the rows hold a second metric with a 3-day window. One eligible delivery has the second metric only.
- A quote can hold several values for several subjects, for example "$22 per qualifying unit for ad_09 and $25 for ad_11".
- A rule "fund only a cell whose primary outcome is confirmed and above zero" alone (not the secondary limit) stops a cell in 41 scored cases: 20 minimum-evidence requests (covered by their explicit clause), 20 conditional-follow-up requests (10 pending, 10 measured zero), 1 bespoke request.
- All 30 briefs say "Up to USD N of the total" for the testing allowance; the minimum is 220; the maximum scored request budget is 215.
- Video frames are discrete: presentation times 0.0, 33.333, 66.667 ms and so on at 30 fps. A request for an arbitrary millisecond can only return the displayed frame.
- The positive `remaining_capacity` sample (12 beside a $55 limit; 8 outcomes on $72 of history) gives about 6 projected outcomes at $55, so it cannot test any capacity formula.

---

## Part 4. Selected architecture v2 (complete text)

The text below is the full current design document. It mentions earlier design files (`review_packet.md`, `independent_review.md`, `review_resolution.md`, `decision_log.md`, `implementation_dag.md`, `candidate_architectures.md`, `tooling_report.md`). Those files are not part of this packet.

## Final architecture: Ledgered Autonomous Planner (v2, after independent review)

Author: Fable 5.2 (`claude-fable-5-2`). Date: 2026-12-12. Status: **design, awaiting owner approval. Nothing is implemented.**
History: v1 is in `review_packet.md`; the review is in `independent_review.md`; every change from v1 is justified in `review_resolution.md`.
Tags: **[measured]** = from a read-only script on the dataset. **[estimate]** = not measured.

### 1. Principles

1. One primary LLM owns interpretation, investigation, relevance, trade-offs and the final decision.
2. Deterministic code owns evidence access, time filtering, arithmetic, formal constraint checks and serialization.
3. Construct, then verify. A legal plan is accepted unchanged. An illegal plan is rejected with exact reasons and the model corrects it.
4. Code never makes a funding decision. There is no decision tree, no keyword routing, no per-case rule, and no code-made fallback row.
5. Every number in the output comes from a ledger entry. Every citation is bound to the claim that it supports.
6. A hard rule needs an explicit source: a challenge document, a structured field, or a verified text clause. A pattern in the worked plans is not a hard rule.

### 2. Architecture diagram

```mermaid
flowchart TD
    CLI["CLI: run / resume / evaluate / report / probe"] --> ORCH["Run orchestrator<br/>asyncio pool, checkpoints, resume,<br/>usage meter, trace writer, budget governor"]
    DS[("dataset/ read-only<br/>8 SQLite, CSV, briefs, media")] --> GW["L1 Evidence gateway<br/>cutoff on every path, snapshot and<br/>limit-version resolution"]
    ORCH --> GW
    GW --> SB["CaseSandbox (immutable)<br/>typed records + scoped in-memory DB<br/>visible rows only"]
    SB --> DOS["Dossier (deterministic)<br/>request, brief, cells, limits, A/B,<br/>segments, creative text, flags"]
    SB --> LED["L2 Evidence ledger<br/>E source rows, D derived values,<br/>M media observations, O obligations,<br/>K claim records"]
    DOS --> BR["Blind obligation reading<br/>same primary model, separate context,<br/>source texts only"]
    DOS --> ADV["L5 ScaleDown advisor<br/>Classify facets + Toolcall suggestion<br/>hints only"]
    DOS --> AG["L6 Primary agent loop<br/>unified LLM interface, native tools,<br/>strict structured output, images"]
    ADV -. "hints (optional)" .-> AG
    AG -- "tool calls (validated)" --> TOOLS["L4 Typed tools<br/>evidence, limits, comparison, creative,<br/>media, calc, obligations, solver,<br/>test planner, query, check"]
    TOOLS --> LIB["L3 Deterministic library<br/>exact metrics, populations, statistics,<br/>dates, projections, CP-SAT model"]
    TOOLS --> MEDIA["Media service<br/>displayed frames, scene changes,<br/>crops, OCR, cache"]
    TOOLS --> LED
    BR --> REG["L7a Obligation register<br/>grounding check, dated versions,<br/>reconciliation of the two readings"]
    AG -- "register / resolve" --> REG
    AG -- "submit_plan(PlanDraft)" --> VER["L7b Legality verifier<br/>hard violations, answered notices,<br/>advisories"]
    REG --> VER
    LED --> VER
    VER -- "reject + reasons (max 3 rounds)" --> AG
    VER -- "accepted, unchanged" --> ASM["L8 Assembler + serializer<br/>numbers from ledger, unallocated,<br/>compact JSON, UTF-8, LF"]
    ASM --> CK["Per-case checkpoint + trace"]
    CK --> OUT["output.csv (only when all cases are complete)"]
    CK --> EVAL["L9 Evaluator<br/>hard checks, independent fixtures,<br/>oracle, probes, rubric"]
    EVAL --> REP["evaluation/evaluation.md<br/>evaluation/usage_report.md"]
```

### 3. Components and responsibilities

| Layer | Component | Owns | Never does |
| --- | --- | --- | --- |
| L0 | Run orchestrator | Concurrency, time-outs, retries, checkpoints, resume, usage accounting, traces | Any plan content |
| L1 | Evidence gateway | The only reader of `dataset/`; cutoff; snapshot and limit resolution; sandbox | Interpretation of text |
| L2 | Evidence ledger | Provenance of rows, derived values, media observations, obligations, claims | |
| L3 | Deterministic library | Exact metrics, input populations, statistics, calendar, projections, solver model | Choosing objectives or plans |
| L4 | Tools | Typed, validated access to L1 to L3 and media | Hidden state changes |
| L5 | ScaleDown advisor | Intent facets and one suggested tool call, as hints | Gating, routing, budgets, prefetch (off by default) |
| L6 | Primary agent | Reading, strategy, obligations, creative and comparison judgment, trade-offs, final plan | Arithmetic in free text; raw data access |
| L7a | Obligation register | Grounding, date validity, version selection, reconciliation of two readings | Inventing obligations |
| L7b | Legality verifier | Hard checks, answered notices, advisories | Editing or replacing a plan |
| L8 | Assembler and serializer | Numbers from the ledger, `unallocated`, feasibility fields, CSV | Text authorship |
| L9 | Evaluator | Verdict per case, independent fixtures, probes, reports | Tuning on scored requests |

### 4. Evidence contracts

#### 4.1 CaseSandbox (built per request, immutable)

| Content | Rule |
| --- | --- |
| Request row, parsed brief | Marked `undated` |
| Client scopes of the case; ads seen in its deliveries; campaign peer ads, peer scopes, peer deliveries | Ads and scopes are `undated`. Peer rows carry `is_peer = true` |
| Deliveries | `delivery_date <= as_of` (always true in the data [measured]; still enforced) |
| Outcome, secondary, A/B and segment rows | `reported_on <= as_of` only |
| Limit rows | `reported_on <= as_of` only; class by dates: `in_force` (latest `effective_on <= as_of` per `(scope, ad)`), `superseded`, `announced_not_effective` |
| Resolved series | Latest visible snapshot per `(delivery, event or metric)`; tie on `reported_on`: higher `report_id`, flagged; earlier rows tagged `superseded` and kept |

Rules:
- A row reported after `as_of` is never loaded. The gateway logs only the number of withheld rows, for the evaluator. The agent never sees that number.
- The same filter is applied to peer joins, comparison membership, segment rows, restored tool results and cached model responses (through the cache key, section 13).
- The scoped in-memory SQLite database holds only the approved case views. The query tool opens it with a read-only authorizer that allows `SELECT` on those views and nothing else.
- Free text from data travels as quoted field values inside structured tool results. It is evidence. It is never appended to instructions.

#### 4.2 Ledger entries

| Kind | Fields |
| --- | --- |
| `E` source row | `source_id` (dataset id, for example `outcome-report_812`), table, key, `reported_on`, `effective_on`, visibility class, surfaced-by (dossier or tool call id), content hash |
| `D` derived value | formula id, operands (`E` or `D` ids), `MetricPopulation`, exact value (rational), display value and rounding, unit, status |
| `M` media observation | ad id, media path, content hash, panel index, delivery id and played-window bounds when given, requested and real frame times, crop box, OCR text, model statement |
| `O` obligation | section 6.2 |
| `K` claim record | claim type, role, scope, ad, delivery set, event or metric, operand ids, text field that carries the claim |

#### 4.3 MetricPopulation (input accounting for every metric)

Each `D` entry for a cell, an arm or a pooled figure lists: `expected` deliveries, `included`, `missing`, `pending`, `incompatible` (different event, stage, definition or window), with their source ids.
Rules:
1. Resolve each series to its latest visible snapshot first. Join spend once per delivery.
2. Sum counts, numerators and denominators. Never average rates.
3. Status: `confirmed` only if every expected input is settled and compatible; else `pending` (any pending), else `unavailable` (any missing or a zero denominator). A partial sum may be shown as a labelled side value. It never becomes `confirmed`.
4. `0` is a measurement. `null` is pending or undefined. A zero count gives a `null` cost per outcome.
5. `partial_window` is set when the model registers a definition note (for example "The final day is a partial export.") against the series; code then propagates the status.
6. Compatibility of free-text definitions is the model's judgment. It is registered once and then applied by code.
7. Comparisons with a limit use exact cross-multiplication. Equality passes `<=` and `>=`. Display rounding (2 decimals) never decides.

### 5. Tool interfaces

All inputs and outputs are pydantic models with JSON schemas. An invalid call returns a typed error to the model. Every result is ledgered.

| Tool | Input | Output | Notes |
| --- | --- | --- | --- |
| `get_cell_evidence` | `scope_id`, `ad_id` | Deliveries, funnel rows, visible snapshot history, definitions, windows, populations | The dossier already holds the resolved view of every cell |
| `get_limits` | `scope_id?`, `ad_id?` | All visible versions, class, dates, full reason text | |
| `get_comparison` | `comparison_id` | Arms, deliveries per arm, design text, pooled arm metrics with populations, diagnostics (impression imbalance, arm status, arm scope eligibility, arms in different scopes), intervals | Validity is the model's judgment |
| `get_creative` | `ad_ids[]` | Copy, CTA, media list with metadata, null markers | |
| `get_peer_ads` | none | Peer ads, peer deliveries, definitions, windows, comparability facts (window days, event name) against the client | Peers are never fundable |
| `get_video_segments` | `delivery_id` | Segment bounds (ms and `mm:ss`), playbacks, CTA clicks, retention, CTA per 100 playbacks; played-window union | "No segment data" is an explicit result |
| `inspect_media` | `ad_id`, `panel?`, `delivery_id?`, `mode`: `played_window` \| `times` \| `scene_changes` \| `crop`, `times_ms[]?`, `crop_box?`, `resolution` | Image blocks with real presentation times, window bounds, OCR text with boxes | Section 9 |
| `calc` | `operation` (typed menu: metric, pooled metric, net value, projection with stated rounding, per-$100, share, stress test, interval, difference, capacity sensitivity), operand ids or registered parameters | A `D` entry | The model does no arithmetic in prose |
| `register_obligation` | Atomic obligation (section 6.2) | `accepted` or `rejected` with reason | |
| `amend_obligation` / `withdraw_obligation` | id, typed reason (`superseded`, `duplicate`, `corrected_interpretation`), evidence | New version; dependants flagged for re-check | Append-only |
| `reconcile_obligations` | none | Agreement table between the agent's register and the blind reading; open disputes | |
| `resolve_dispute` | dispute id, `adopt` \| `reject`, reason, evidence | Updated register | |
| `solve_allocation` | Objective expression from a typed menu or the offered default; decision unit; forecast basis; optional lexicographic preferences | Feasible plan, proved-optimal flag, exact objective value, binding constraints, per-cell headroom, runners-up, register version | Advisory. CP-SAT, one worker, fixed seed |
| `plan_test` | Registered `TestTerms` id, rollout (draft allocations) | Cost of both arms plus fees, recipients check, delivery days, result date, `fits_budget`, `fits_deadline` (only with a deadline), each as `D` entries | |
| `query_evidence` | One `SELECT` | Rows (ledgered) | For bespoke needs. Aggregates return the contributing source ids as well |
| `request_more_steps` | reason | Granted or refused | One bounded extension |
| `check_plan` | `PlanDraft` | Same verdict as the final gate | Dry run |
| `submit_plan` | `PlanDraft` | `accepted`, or `rejected` with violations, notices, advisories | Strict schema |

### 6. Deterministic boundaries and legality

#### 6.1 Who decides what

| Decision or operation | Owner |
| --- | --- |
| Which rows are visible; which snapshot is current; which limit version is in force | Code |
| Joins, pooling arithmetic, rates, costs, net value, projections, floors, intervals, dates, unit conversions | Code |
| Eligibility, budget, scope cap, ad limit, zero capacity, shared cap, block size, at-most-one, minimum count, secondary pass or fail | Code (after the obligation is verified, for text clauses) |
| Test cost, result date, `fits_budget`, `fits_deadline` | Code |
| Tool argument validation, identifier checks, schema checks, cross-field consistency, serialization | Code |
| Meaning of a request sentence or a limit text; which clause binds and on what | Model (code checks grounding and dates) |
| Whether a creative meets a placement requirement; what a frame shows | Model (code checks the window and the binding) |
| Whether a comparison isolates a change; confounding; what it supports | Model (code supplies diagnostics) |
| Whether definitions or windows are comparable in meaning | Model (code supplies recorded windows and event names and rejects a false attestation) |
| Objective expression, forecast basis, use of the solver result | Model |
| Funding a cell whose primary evidence is weak, pending or zero | Model, with a typed `FundingBasis` |
| Trade-offs, tie-breaks, creative ideas, test design, rationale, final allocation | Model |

#### 6.2 Atomic obligations (semantic constraints)

An obligation is one binding statement. Fields: `type`, `subject` (cells, ads, deliveries, metric), `operator`, `value`, `unit`, `effective_on`, `condition`, `consequence`, `family_id` (for dated versions), `source_id`, `parent_span`, and one `span` per parameter. Deliverable obligations link to an output field.

| Type | Enforcement by code |
| --- | --- |
| `GroupCap` | Sum over the members at most the cap. Among dated versions of one family, the latest with date `<= as_of` binds |
| `IndivisibleBlock` | Allocation is 0 or exactly the price |
| `AtMostOne` / `MaxBlocks` | Count of funded members at most k |
| `MinConfirmedOutcomes` | Funded covered cells need a confirmed qualifying count of at least n (pending and funnel counts do not count) |
| `AdditionalMetricLimit` | Named metric, own denominator and window, confirmed and passing, checked separately from the request's secondary |
| `CellExclusion` | Allocation 0. Kinds: creative compliance, placement requirement, stock, other. A creative kind needs an `M` observation bound to the delivery window |
| `PlacementRequirement` | Records the requirement text in force; every cell of the placement needs a model compliance verdict with an `M` observation before it can be funded |
| `PositiveNetValueRequired` | Funded cells need a projected net value above 0 (exactly 0 fails) |
| `UnitEconomics` | Contribution and incentive per ad or cell, dated; feeds `calc` |
| `ProjectionRecipe` | Operands and rounding; feeds `calc` |
| `TestTerms` | Media per arm, setup fee, recipients required, available, per day, review days, start, deadline; feeds `plan_test` |
| `TestBudgetCeiling` | Only from an explicit quote (H-4) |
| `ReferenceDisposition` | A named reference delivery must get a stated role (reference only, comparable benchmark, not comparable) and must not be funded |
| `OutputCondition` | Simple predicate over a ledger value that requires or forbids an output element (for example a follow-up test only if a settled count is zero) |
| `Deliverable` | An output element that the request asks for (completed-test report, proposed test, cost and timing, creative brief, timestamp citation) |

Grounding check (code): the source is a ledger entry of this case; each span is a verbatim substring after normalising whitespace and quote marks; each parameter value is read from its own span (numbers, dates by `python-dateutil`, identifiers that exist in the case); a quote from a limit row binds only when the row is `in_force`; a clause dated after `as_of` is stored as context; type sanity holds.

Completeness (three mechanisms):
1. **Blind reading.** The same primary model, in a separate context with the source texts only (numbered request sentences, request fields, brief, visible limit texts with class and dates, definitions), lists the atomic obligations. It runs in parallel with the start of the main loop.
2. **Reconciliation.** Code matches the two lists by type, subject and span overlap. Every `only in one reading` or `parameter mismatch` becomes a dispute. The agent must resolve each dispute (`adopt` or `reject` with a reason and evidence). Open disputes block submission.
3. **Coverage map.** Every numbered request sentence, every in-force limit text and every definition used must map to an obligation, a deliverable, a definition or `context`. Code checks only that the map is complete.
These reduce omissions. They cannot prove semantic completeness (section 16).

#### 6.3 Structural rules (always hard; each has an explicit source)

| # | Rule | Source |
| --- | --- | --- |
| S1 | Ids exist in the sandbox; the ad is a client ad of the request's campaign; the cell has at least one visible delivery; one allocation entry per cell | Schema; problem statement |
| S2 | The scope has `eligible = 1` | `case_scopes`; problem statement |
| S3 | Whole-dollar positive amounts; `sum <= budget_usd` | Request field; worked plans; output guide |
| S4 | Scope cap: NULL adds no ceiling (H-1); 0 blocks; else scope total at most the cap | `case_scopes.max_spend_usd` |
| S5 | Ad limit in force: cell amount at most `max_spend_usd`; 0 blocks | `ad_limits` |
| S6 | `remaining_capacity = 0` blocks the cell | `ad_limits` ("cannot be transferred") |
| S7 | The funded cell's secondary metric is `confirmed` for its whole population and passes the request limit exactly | Request fields; problem statement |

#### 6.4 Verifier verdict on `submit_plan`

**Hard violations** (reject with exact reasons; at most 3 correction rounds):
- S1 to S7 and every accepted obligation;
- open obligation disputes; incomplete coverage map; a missing required `Deliverable`;
- citations: every `source_id` resolves to a visible, surfaced `E` entry; every claim record has compatible provenance (the cited rows belong to the claimed scope, ad, delivery, event or metric); the rows behind each funded cell's primary and secondary values and behind each limit that bounded an allocation are cited (the verifier lists the missing ids; the model writes the detail text);
- decidable contradictions: a `delivered_scene` reference outside the played window of its delivery; a peer benchmark attested as comparable when recorded windows or events differ; wrong arm membership in an analyzed comparison; an analyzed comparison without both arms, both metrics, statuses and counts; test feasibility fields that differ from `plan_test` on the final rollout; a structured number that differs from its `D` entry;
- output contract: types, `null` and `0` convention, `proposed` with a null comparison id, `analyzed` with a recorded id.

**Answered notices** (block until the model answers; the answer is the model's decision and is recorded):
- `UNSUPPORTED_PRIMARY`: a funded cell whose primary is pending, unavailable or a measured zero. The model removes the allocation or attaches a typed `FundingBasis` (kind, cited ledger evidence, forecast `D` entry if any).
- `STALE_DRAFT`: the register or ledger changed after the last check; re-verification is forced.

**Advisories** (shown once; the model may keep its plan with a stated reason):
objective gap against a proved optimum under the same register version; unallocated budget while a legal passing cell has headroom; a prose number that matches no ledger value; positive `remaining_capacity` sensitivity; a pass whose interval crosses the limit; identical-metric cells without a recorded compliance or tie-break note; old evidence without a stated age.

Abstention is never forced by code. A zero-allocation plan is legal and must still fill every section.

### 7. Constraint precedence

1. Temporal visibility (by construction).
2. Request fields: budget, objective, secondary metric, operator and limit.
3. Eligibility, scope cap, ad limit in force, zero capacity.
4. Verified binding clauses of the request text, in force at `as_of`.
5. Verified binding clauses of in-force limit text (signed handoff, finance terms, test terms).
6. The brief, as context; its allowance binds only through a `TestBudgetCeiling`.
7. The model's objective among the cells that survive 1 to 6.
8. Tie-break (H-3), only among options that are equal after every filter, including creative compliance: larger confirmed base, wider secondary margin (interval-aware), no pending parts, then lower `scope_id`, then lower `ad_id`. The model may choose differently with a reason.
9. Conventions of the worked plans (style, optional keys).

A lower layer never relaxes a higher one. Limits are conjunctive: the most restrictive binds. One quantity with dated values: the latest in force at `as_of`. Two in-force sources that disagree on a value: the model must state the conflict; for caps the verifier enforces the lower value.

### 8. Uncertainty, missing evidence, contradictions

| Situation | Policy |
| --- | --- |
| Pending | Value `null`, status `pending`, `settles_on` reported. Not a pass for S7. The rationale states what would change the plan |
| Missing row, zero denominator | `unavailable`. The plan says what is missing. Never an invented zero |
| Missing media, null copy, null CTA | Typed `MEDIA_UNAVAILABLE` or null marker. No claim about that element |
| Measured zero | `0`; cost per outcome `null`; triggers `UNSUPPORTED_PRIMARY` if funded |
| Small base | Wilson interval from code; advisory when the interval crosses the limit; pass or fail still follows exact arithmetic |
| Restated series | Latest visible snapshot; the superseded value is visible in history and never used for a metric |
| Comparison | Diagnostics from code; the model classifies it as clean, confounded or contaminated and credits an element only when isolated. Pending arms keep status `pending` |
| Peer data | Ideas always allowed with attribution. Benchmark use needs a comparability attestation; code rejects it when recorded windows or events differ |
| Old deliveries (H-6) | Usable. Age is a dossier flag and is stated |
| Forecasts | Status `projected`; operands, rounding and recipe source recorded |
| Contradiction between sources | Section 7. Unresolved contradictions are named in the rationale and in the trace |
| Instruction-like text in data | Treated as data. The system prompt states it. No tool acts on it |

### 9. Multimodal inspection

| Rule | Detail |
| --- | --- |
| Frame semantics | A requested time returns the **displayed** frame (latest presentation time at or before the request) with its real time. Frames are discrete (33.333 ms at 30 fps [measured]) |
| Played window | With a `delivery_id`, sampling is limited to the union of that delivery's segment windows, in original-video time. Bounds are reported with the frames. A frame interval that overlaps a bound is included and labelled |
| Default sample | First and last displayed frame of each played interval, plus scene-change candidates (frame-difference score on downscaled frames inside the window), plus a floor of 1 frame per second |
| Decisive claims | Before a claim that changes funding or a compliance verdict, the model inspects neighbouring frames and a native-resolution crop. The system prompt requires it; the claim record must cite the `M` entries |
| Images and carousels | Each panel is inspected on its own. Full image first, crops on request |
| OCR | Locates text and returns boxes. The model verifies the text on the pixels (crop). OCR text alone never supports a claim (measured errors: "WIMNING", "Partmer") |
| No segment rows | The tool says so. A timestamp may then be cited only as `original_asset` |
| Reference kinds | `delivered_scene` (must lie in the played window; hard check) or `original_asset` (allowed for an edit proposal, labelled) |
| Audio | Optional transcript tool behind a measured gate (DAG node N9b). Without it, audio claims are forbidden by policy |
| Cost control | Downscaled contact sheets with time labels for survey; native crops only for decisive claims; frames cached by `(file hash, presentation time, size)`; observations cached by `(delivery window, model version)` |

### 10. ScaleDown integration and fallback

| Item | Design |
| --- | --- |
| Intent classification | Classify (Decisions API, `POST /v1/scaledown`, model `classify-1`): yes/no facet questions (media inspection needed; completed-comparison review; proposed test; test cost or timing; block or alternative booking; group cap in text; second audit in text; peer or reference extract; new creative brief; conditional spend) and one `choice` question for the main intent |
| Tool selection | Toolcall (`POST /v1/chat/completions`, model `toolcall`): one suggested first tool call with arguments, from the real tool catalog |
| Effect | A labelled "advisor hints" block in the first user message. The primary model accepts, changes or ignores it. No tool is removed. No prompt, code path, step allowance or verification depends on it |
| Speculative prefetch | Off by default. May be enabled after measurement, only for a read-only scoped tool that adds no evidence beyond the sandbox and does not use the model's step allowance |
| Failure | 2 s time-out, one retry, then no hints. The run continues unchanged. Calls and failures are billed in the usage report |
| Cache | Keyed by request text, tool catalog version and advisor prompt version |
| Proof of value | Ablation on the development split (advisor on and off): retrieval completeness, turns, cost. The switch `advisor.enabled` stays in the configuration |
| Open item | No API key yet. Behaviour is from documentation only. The first task of node N10 is a live probe of both endpoints |

### 11. Execution lifecycle (one request)

1. Read the checkpoint. Skip only if a completed, accepted plan exists whose configuration digest and sandbox digest match.
2. Gateway builds the sandbox. The ledger starts. The dossier is built; every dossier row is ledgered as surfaced.
3. In parallel: the blind obligation reading and the ScaleDown advisor.
4. Agent loop: the model reads the dossier (and hints), investigates with tools, registers obligations, inspects media where a creative detail can change the decision, computes with `calc`, may call `solve_allocation`.
5. `reconcile_obligations`: disputes between the two readings are resolved by the model.
6. `check_plan` (optional) and `submit_plan`. The verifier returns hard violations, notices and advisories. The model corrects (at most 3 rounds) and answers notices.
7. Accepted: the plan is frozen unchanged. The assembler fills numbers and derived fields. Trace and checkpoint are written atomically.
8. Not accepted within the budgets: recovery ladder (section 12).
9. After all cases are complete: serializer writes `output.csv`; evaluator and reports run.

### 12. Failure handling and recovery

| Failure | Handling |
| --- | --- |
| Transport error, rate limit, time-out | SDK retry plus bounded exponential backoff with jitter (4 attempts), per-call time-out, circuit breaker per provider |
| Invalid tool arguments | Typed error to the model; counts as a step |
| Structured output not parsable | Native strict schema first; one repair request; then the step fails |
| Tool or media error | Typed error (`MEDIA_UNAVAILABLE`, `DECODE_ERROR`, `NO_SEGMENTS`); the model continues without that evidence |
| Step allowance reached | Soft limit: "finalise" message. One model-requested extension. Hard limit: a final turn with only `check_plan` and `submit_plan` |
| No accepted plan in this attempt | 1. Resume the same model with its ledger, register and outstanding violations, with a reserved correction allowance. 2. A fresh attempt by the same model. 3. A fresh attempt by an explicitly configured replacement model, recorded as the owner of that plan. 4. The case is `failed`: it stays resumable, it is listed in the run report, and `output.csv` is not written |
| Reuse of an earlier plan | Only the exact model-authored plan, after full re-verification against the final ledger and register versions |
| Crash | Per-case checkpoints; `resume` continues; cached model responses replay only under an identical cache key |
| Adapter capability gap | `probe` checks image input, tool calling and strict output for every configured model before a run; a model that fails cannot be primary or replacement |

There is no code-made row. The model can always submit a supported zero-allocation plan.

### 13. Efficiency (H-7)

- One agent loop per case; the dossier removes most retrieval turns. Expected 5 to 9 model calls per case including the blind reading [estimate]; to be measured.
- Provider prompt caching for the static prefix (system prompt, tool schemas).
- Concurrency: bounded pool (default 6) with rate-limit awareness; CPU work (frames, OCR, solver) in a thread pool.
- Caches (`diskcache`): frames, OCR, media observations, ScaleDown answers, model responses.
- Model response cache key: digest of sandbox digest, `as_of`, ordered messages, tool and prompt versions, model id and settings, media content hashes. Any change in evidence or prompts gives a miss.
- Determinism: temperature 0 where supported, logged seeds, single-worker solver, stable ordering. Remaining nondeterminism is stated in the solution README.
- Budgets (defaults, tunable after measurement): 12 steps plus one extension of 6; token cap and wall-clock cap per case.

### 14. Configuration, CLI and output contracts

#### 14.1 Configuration (`code/config.example.toml`; secrets only in environment variables)

```toml
[paths]
dataset = "dataset"            # read-only
runs = "runs"                  # checkpoints, traces, caches
output = "output.csv"

[primary]                      # owner decision OD-1
provider = "openai_compatible" # or "anthropic"
base_url_env = "PRIMARY_BASE_URL"
api_key_env = "PRIMARY_API_KEY"
model = "<set by owner>"
temperature = 0
max_output_tokens = 8000

[replacement]                  # optional; used only by the recovery ladder
enabled = false

[advisor]                      # ScaleDown
enabled = true
api_key_env = "SCALEDOWN_API_KEY"
timeout_s = 2
prefetch = false

[agent]
max_steps = 12
step_extension = 6
max_correction_rounds = 3
case_timeout_s = 600

[media]
survey_long_edge_px = 768
min_frames_per_second = 1
audio_transcripts = false

[run]
concurrency = 6
seed = 0
```

#### 14.2 CLI (`python code/main.py <command>`; no argument means `run`)

| Command | Action |
| --- | --- |
| `run [--requests PATH] [--cases ID,...] [--run-id ID]` | Full run with checkpoints; writes `output.csv` only when every case is complete |
| `resume --run-id ID` | Continue a run |
| `run --partial` | Also writes `output.partial.csv` (debug only; never a submission) |
| `evaluate --run-id ID` | Writes `evaluation/evaluation.md` |
| `report --run-id ID` | Writes `evaluation/usage_report.md` |
| `probe` | Capability probe of every configured model and of both ScaleDown endpoints |
| `inspect-case ID` | Prints the dossier and the withheld-row count (developer tool) |

#### 14.3 PlanDraft (strict schema; what the model writes)

```json
{
  "allocations": [{"ad_variant_id": "ad_12", "scope_id": "scope_110", "allocation_usd": 55}],
  "reported_cells": [{"ad_variant_id": "ad_12", "scope_id": "scope_110", "role": "funded|rejected|reference|pending",
                      "primary_ref": "D17", "secondary_ref": "D18", "extra_refs": ["D21"], "funding_basis": null}],
  "creative_recommendations": [{"ad_variant_id": "ad_13", "element": "...", "proposed_change": "...",
                                "reference": "00:03–00:04", "reference_kind": "delivered_scene|original_asset|copy_line|image_detail",
                                "reason": "...", "source_ids": ["video-segment_02"], "observation_refs": ["M3"]}],
  "comparisons": [{"status": "analyzed|proposed", "comparison_id": "ab-test_NN or null", "arms": ["..."], "varied": ["..."],
                   "held_fixed": ["..."], "finding": "...", "arm_result_refs": {"arm_01": ["D30", "D31"]},
                   "validity": "clean|confounded|contaminated|incomplete", "decision_rule": "...", "test_plan_ref": "D40"}],
  "evidence_refs": [{"source_id": "secondary-report_02", "detail": "...", "claim_refs": ["K5"]}],
  "rationale": "...",
  "coverage_map": [{"unit": "Q3", "maps_to": "O2"}],
  "notice_answers": [], "advisory_answers": []
}
```

#### 14.4 Output row (what the assembler writes)

| Column | Built from |
| --- | --- |
| `allocations_json` | `allocations`, as `{"ad_variant_id", "scope": {"scope_id"}, "allocation_usd"}` |
| `unallocated_budget_usd` | `budget_usd - sum(allocations)`, by code |
| `decision_metrics_json` | `reported_cells`; `name`, `value`, `unit`, `status`, `operator`, `limit`, `meets_limit` from `D` entries; forecast and interval fields from `extra_refs` |
| `creative_recommendations_json` | Model text; keys `ad_variant_id`, `element`, `proposed_change`, `reference`, plus `reason` and `source_id` as in the worked plans |
| `comparisons_json` | Model design and finding; arm numbers, statuses, counts, `estimated_cost_usd`, `available_for_test_usd`, `fits_budget`, `fits_deadline` from `D` entries on the final rollout |
| `evidence_refs_json` | `{"source_id", "detail"}`; internal bindings stay in the trace |
| `rationale` | Model text |

File: UTF-8, LF, compact single-line JSON, `csv` module quoting, request order, exactly one row per request. Internal fields (`role`, refs, kinds, coverage) go to the trace, not to the CSV.

### 15. Evaluator (outline; built in Phase 3)

| Part | Content |
| --- | --- |
| Hard checks | S1 to S7, budget arithmetic, citations, cutoff, output format. Reuses the gateway and the pure library, not the agent's register |
| Independent fixtures | Small synthetic cases with hand-written expected obligations and results for the six unseen families, each with a boundary case, plus: wrong-source attribution, future correction, compound clause, missing audit, stale checkpoint, legal alternative plan, request that permits a forecast |
| Oracle | Objective value against a solver optimum computed from the fixture's or the hand-checked constraint set; accepts any legal plan of equal value (H-5) |
| Probes | Leakage (future rows present or removed: plan unchanged); metamorphic (ineligible better twin, future better limit, pending swapped for failing) |
| Semantic rubric | Model-graded, separate from mechanical checks: creative claims against media observations, comparison interpretation, test design |
| Split | 37 worked plans split into development and held-out before any tuning; the 500 scored requests are never tuned on |
| Reports | One verdict per case with reason and steps; per-archetype tables; usage and cost |

### 16. Coverage of the Phase 1 registers

#### 16.1 Observed edge cases (68)

| Ids | Mechanism |
| --- | --- |
| E01 to E04 | S2 reads the `eligible` flag only |
| E05 to E08 | S4, S5 (min of budget, scope cap, ad limit) |
| E06 | S4 with H-1 (NULL adds no ceiling) |
| E09 | S1 (no delivery, no allocation) |
| E10, E46 | Zero-allocation plan stays legal; `Deliverable` obligations keep the other sections filled |
| E11 to E13, E20 | Gateway limit classes by date |
| E14 | S6 for 0; sensitivity advisory for a positive value |
| E15 | `GroupCap` with dated-version selection |
| E16 to E18 | `IndivisibleBlock`, `AtMostOne`, `ProjectionRecipe`, exact floor, latest visible snapshot |
| E19, E54 | Limit cap 0 (S5) and `PlacementRequirement` / `CellExclusion` with media observation |
| E21, E41, E42 | `UnitEconomics` from in-force text or request text; incentive from the request field |
| E22, E62 | `TestTerms`, `plan_test`; `unallocated` from rollout only |
| E23 | Sandbox holds visible rows only |
| E24 to E27 | Resolved series, statuses, `null` and `0` rules |
| E28 to E32, E45 | S7 with exact comparison and the request operator |
| E33 | Stated numerator and denominator only |
| E34 | Wilson interval advisory |
| E35 | Age flag (H-6) |
| E36, E37 | `MinConfirmedOutcomes` |
| E38 to E40, E63 | `ReferenceDisposition`; peers never fundable (S1); comparability attestation |
| E43, E58 | `MetricPopulation` pooling |
| E44 | Compliance first, then H-3 |
| E47 to E49 | Played-window sampling, `reference_kind`, explicit "no segment data" |
| E50 to E53 | Null markers; per-panel carousel inspection |
| E55 to E61 | `get_comparison` diagnostics; model validity class; pooled arms; arm statuses; arm scope eligibility |
| E64 to E68 | Serializer (LF, compact JSON, UTF-8); worked-plan extra keys kept; string normalisation only for matching; citation check |

#### 16.2 Synthetic scenarios (18)

| Ids | Mechanism |
| --- | --- |
| S01 | Zero denominator gives `unavailable` |
| S02, S07 | Integrity flags in the dossier (zero spend, clicks above impressions, outcome above funnel); the model decides; `UNSUPPORTED_PRIMARY` style notice for a zero-spend cell |
| S03, S04 | `PositiveNetValueRequired` (0 fails) |
| S05 | Zero-dollar allocations are not written (S3) |
| S06 | Whole dollars; the remainder stays unallocated |
| S08 | Same-date tie: higher `report_id`, flagged |
| S09, S10 | Cutoff is `<=` for `reported_on` and `effective_on` |
| S11 | Caps bind; remainder unallocated |
| S12 | Unknown operator: typed input error; the case fails loudly, no guess |
| S13 | `csv` module and compact JSON |
| S14 | `MEDIA_UNAVAILABLE` |
| S15 | Data text is data |
| S16 | Unknown id: typed "not found" |
| S17, S18 | `plan_test`: `fits_deadline` false; `result_date` null with the missing term named |

#### 16.3 Ambiguities (12)

| Id | Resolution | Status |
| --- | --- | --- |
| C1 | H-1: NULL adds no ceiling | Inference; risk R1 |
| C2 | H-2: 0 blocks; positive value is a sensitivity output | Open in meaning; no effect on observed rows |
| C3 | Shared cap, per-ad limits, scope caps and budget are conjunctive | Resolved from the data [measured] |
| C4 | Compliance first; then H-3 | Resolved |
| C5 | Guard on pending cells; enforced as a typed obligation | Resolved [measured] |
| C6 | `MetricPopulation` | Resolved |
| C7 | Exact arithmetic decides; interval advisory | Resolved as policy |
| C8 | H-4; the allowance (minimum 220) is above every scored budget (maximum 215) [measured] | Resolved |
| C9 | Ideas yes; benchmark only with a checked attestation | Resolved as policy |
| C10 | H-5; any legal plan; objective-gap advisory | Scorer unknown; risk R4 |
| C11 | H-6; usable with stated age | Resolved [measured] |
| C12 | Unknown; the design follows the published contract | Open; risk R4 |

#### 16.4 Archetypes (21) and the six unseen clause families

| Archetype (n) | Main mechanisms |
| --- | --- |
| BREAKDOWN_ELIGIBLE_SPLIT (44), NEXT_DOLLARS_SIMPLE (12), CREATIVE_EARNS_NEXT_DOLLARS (36), ROOM_ALLOCATION_ACCOUNT_NOTE (34) | S1 to S7, solver, H-1 |
| ADDITIONAL_SPEND_BEFORE_CUTOFF (34) | Limit classes (announced-not-effective) |
| MIN_EVIDENCE_COMMIT_LAST (40) * | `MinConfirmedOutcomes`, pending statuses |
| PAST_REPORT_BENCHMARK (38) *, PEER_CREATIVE_IDEA (19) | `ReferenceDisposition`, peer tool, attestation |
| CREATIVE_CREDIT_CLAIM (30), REVIEW_AB_REPORT (18), GO_LIVE_COMPLETED_AB_PLUS_FOLLOWUP (30) | `get_comparison`, validity class, media tool, proposed-test deliverable |
| CONDITIONAL_FOLLOWUP_ZERO_COUNT (20) | `OutputCondition`, `UNSUPPORTED_PRIMARY` |
| PLACEMENT_REVIEW_CREATIVE_REQUIREMENT (20) | `PlacementRequirement`, media observations, compliance before tie-break |
| SHARED_CAP_ROLLOUT (18) * | `GroupCap`, draft-question deliverable |
| ROLLOUT_PLUS_COMPARISON_SPEND_EFFECT (16) * (draft creative question) | Proposed comparison; test cost never changes `unallocated` |
| TEST_COST_AND_FIT (14) | `TestTerms`, `plan_test` |
| INDIVISIBLE_BLOCK_PROJECTION (10) * | `IndivisibleBlock`, `AtMostOne`, `ProjectionRecipe` |
| NET_VALUE_RESERVATION_ALTERNATIVES (10), NET_VALUE_PRODUCT_BLOCK (6) | `UnitEconomics`, `PositiveNetValueRequired`, exact projection |
| AUDITED_RATE_FLOOR (10) * | Operator `>=`, `AdditionalMetricLimit` with its own window |
| BESPOKE_LONG_TAIL (41) | General obligations, `query_evidence`, blind reading, full toolset |

`*` = clause family with no worked sample. Each has a fixture set in the evaluator (DAG node N14) with the acceptance checks of the review (answer Q5).

### 17. Limitations and unresolved risks

| # | Risk | Mitigation | Residual |
| --- | --- | --- | --- |
| R1 | H-1 is an inference; 61 allocations depend on it | Flag in the trace for every NULL-cap allocation; one switch to change the policy | Wrong if the organisers mean "not bookable" |
| R2 | A binding clause is missed by both readings | Two independent readings, coverage map, fixtures | Not provable complete |
| R3 | A vision error on a decisive creative check (31 + 30 cases) | Window-bound sampling, scene changes, native crops, bound claim records, rubric review | Code cannot see pixels |
| R4 | The official scorer may want one exact vector or a style | Solver optimum shown to the model; worked-plan conventions; any-legal-plan evaluator | Unknown scorer |
| R5 | `UNSUPPORTED_PRIMARY` leaves 21 cases to model judgment | Typed funding basis, solver default excludes undefined cells, evaluator flag | Model may fund a pending cell |
| R6 | ScaleDown untested; no key | Probe first; hints only; switch | May add cost without benefit |
| R7 | Cost and latency are estimates | Measurement gate before the full run | |
| R8 | A persistent failure on one case blocks `output.csv` | Replacement model; owner decision OD-4 for the deadline | |
| R9 | Positive `remaining_capacity` meaning unknown | Sensitivity output only | None on observed rows |
| R10 | Audio ignored by default | Policy forbids audio claims; optional tool | A useful audio cue can be missed |
| R11 | Model nondeterminism | Temperature 0, caches, logged settings | Provider-side variance |
| R12 | OCR handles Latin text best; 5 scopes use Marathi, Telugu or Spanish | The vision model reads the pixels; OCR is only an aid | |

### 18. Approval request

Implementation has not started. Before Phase 3 the owner should confirm:
1. The final architecture in this file.
2. Open decisions OD-1 to OD-5 in `decision_log.md` (primary model and access route; ScaleDown key; replacement model; deadline last resort; advisor default).
3. The treatment of H-1 (risk R1) and of `UNSUPPORTED_PRIMARY` (risk R5).


---

## Part 5. Assumptions the author is least sure about (please challenge these)

| # | Assumption | Basis | Risk |
| --- | --- | --- | --- |
| U1 | NULL scope cap means no scope ceiling | Owner direction H-1; cap 0 is a separate value; plain requests would otherwise have no plan | No worked sample has this situation; 61 allocations depend on it |
| U2 | "Secondary confirmed and passing" is a hard rule, while "primary confirmed and above zero" is only an answered notice with a typed funding basis | The secondary limit is an explicit request field; the primary rule is only a pattern in 59 worked cells | 21 scored cases depend on model judgment |
| U3 | A blind second reading by the same model in a separate context is independent enough to catch omitted clauses | Design reasoning | Same model, same blind spots |
| U4 | The official scorer accepts any legal plan of equal objective value | Owner direction H-5 | Unknown scorer |
| U5 | The whole resolved case fits in the dossier, so few tool turns are needed | Case sizes | Token cost is not measured |
| U6 | One vision-capable primary model with window-bound sampling, scene-change candidates and native crops can judge creative compliance | One checked case | Vision errors are not caught by code |
| U7 | ScaleDown Classify and Toolcall behave as documented and hints add value | Documentation only | Not tested; no key yet |
| U8 | Audio can stay optional | 0 requests mention audio | The problem statement lists audio as a creative tag |
| U9 | Withholding `output.csv` when a case has no accepted model-authored plan is the right last resort | Principle "code never decides" | A persistent failure near the deadline |
| U10 | The numeric recipes in request text are applied exactly as written, with exact rational arithmetic | Request text | No worked sample for blocks or reservations |
| U11 | The obligation type list is expressive enough for 41 bespoke requests | Phase 1 reading of clause families | A clause with no matching type can only be recorded as context |
| U12 | Three correction rounds and 12 + 6 steps are enough | Estimate | Not measured |
