# Final architecture: Ledgered Autonomous Planner (v3.1, after two independent reviews and the owner review)

Author: Fable 5.2 (`claude-fable-5-2`). Date: 2026-12-12. Status: **direction approved by the owner on 2026-12-12. v3.1 holds the refinements of the owner review. Nothing is implemented.**
History: v1 is in `review_packet.md` (reviewed by Astra 6.2). v2 is in `review_packet_v2.md` (reviewed by Astra 6.3). Both reviews are in `independent_review.md`. Every change is justified in `review_resolution.md` (Part A: v1 to v2; Part B: v2 to v3) and in `owner_feedback_resolution.md` (v3 to v3.1; changed text carries the mark **[v3.1]**).
Tags: **[measured]** = from a read-only script on the dataset. **[estimate]** = not measured.

## 1. Principles

1. One primary LLM owns interpretation, investigation, relevance, trade-offs and the final decision.
2. Deterministic code owns evidence access, time filtering, arithmetic, formal constraint checks and serialization.
3. Construct, then verify. A legal plan is accepted unchanged. An illegal plan is rejected with exact reasons and the model corrects it.
4. Code never makes a funding decision. There is no decision tree, no keyword routing, no per-case rule, and no code-made fallback row.
5. Every number in the output comes from a ledger entry. Every citation is bound to the claim that it supports.
6. A hard rule needs an explicit source: a challenge document, a structured field, or a verified text clause. A pattern in the worked plans is not a hard rule. A rule without such a source is labelled **policy** and has a configuration switch.
7. A ceiling check is not sufficient. The verifier also checks positive duties that a verified clause states (required rollout, required use of completed comparisons).
8. Every emitted claim is bound to the current source row, population, asset and decision version until serialization.
9. **[v3.1]** A mandatory condition on funding must be established. A verdict of `inconclusive`, `unknown` or `pending` never funds a cell. The only paths are the proofs that a rule names (S7, section 6.2).

## 2. Architecture diagram

```mermaid
flowchart TD
    CLI["CLI: run / resume / evaluate / report / probe"] --> ORCH["Run orchestrator<br/>asyncio pool, checkpoints, resume,<br/>usage meter, trace writer, budget governor"]
    DS[("dataset/ read-only<br/>8 SQLite, CSV, briefs, media")] --> GW["L1 Evidence gateway<br/>cutoff on every path, snapshot and<br/>limit-version resolution"]
    ORCH --> GW
    GW --> SB["CaseSandbox (immutable)<br/>typed records + scoped in-memory DB<br/>visible rows only"]
    SB --> DOS["Dossier (deterministic)<br/>request, brief, cells, limits, A/B,<br/>segments, creative text, flags"]
    SB --> LED["L2 Evidence ledger<br/>E source rows, D derived values,<br/>M media observations, O obligations,<br/>K claim records"]
    DOS --> BR["Blind omission audit<br/>same primary model, separate context,<br/>source texts only"]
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
    VER -- "reject + reasons (max 2 rounds per attempt)" --> AG
    VER -- "accepted, unchanged" --> ASM["L8 Assembler + serializer<br/>numbers from ledger, unallocated,<br/>compact JSON, UTF-8, LF"]
    ASM --> CK["Per-case checkpoint + trace"]
    CK --> OUT["output.csv (only when all cases are complete)"]
    CK --> EVAL["L9 Evaluator<br/>hard checks, independent fixtures,<br/>oracle, probes, rubric"]
    EVAL --> REP["evaluation/evaluation.md<br/>evaluation/usage_report.md"]
```

## 3. Components and responsibilities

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

## 4. Evidence contracts

### 4.1 CaseSandbox (built per request, immutable)

| Content | Rule |
| --- | --- |
| Request row, parsed brief | Marked `undated` |
| Client scopes of the case; ads seen in its deliveries; campaign peer ads, peer scopes, peer deliveries | Ads and scopes are `undated`. Peer rows carry `is_peer = true` |
| Deliveries | `delivery_date <= as_of` (always true in the data [measured]; still enforced) |
| Outcome, secondary, A/B and segment rows | `reported_on <= as_of` only |
| Limit rows | `reported_on <= as_of` only; class by dates: `in_force` (latest `effective_on <= as_of` per `(scope, ad)`), `superseded`, `announced_not_effective` |
| Resolved series | Latest visible snapshot per `(delivery, event or metric)`; earlier rows tagged `superseded` and kept. Two rows with the same key and the same `reported_on` but different values get status `contested` (0 such rows in the data [measured]); the model records which row it uses and why |
| Source inventory | Code lists, per case: visible completed comparisons with an arm delivery in a case scope, their arm deliveries, decision cells, definitions in use, and references named by id in the request. Section 6.4 requires a disposition for each |

Rules:
- The cutoff applies to evidence rows. A future date written inside a visible text (a test start, a review date) is a planning parameter. It is never historical evidence.
- "Surfaced" means that the row was inside a message that the model received. A long tool result is paged with an explicit continuation marker. It is never cut silently.
- A row reported after `as_of` is never loaded. The gateway logs only the number of withheld rows, for the evaluator. The agent never sees that number.
- The same filter is applied to peer joins, comparison membership, segment rows, restored tool results and cached model responses (through the cache key, section 13).
- The scoped in-memory SQLite database holds only the approved case views. The query tool (section 5) reads one view at a time with typed filters. Free `SELECT` is off by default.
- Free text from data travels as quoted field values inside structured tool results. It is evidence. It is never appended to instructions.

### 4.2 Ledger entries

| Kind | Fields |
| --- | --- |
| `E` source row | `source_id` (dataset id, for example `outcome-report_812`), table, key, `reported_on`, `effective_on`, visibility class, surfaced-by (dossier or tool call id), content hash |
| `D` derived value | formula id, operands (`E` or `D` ids), source field, snapshot role (`current` or `historical`), `MetricPopulation`, exact value (rational), display value and rounding, unit, count status and metric status. A value that depends on a decision also records the obligation versions, the `ObjectiveSpec` version and the allocation digest. A change in one of these marks the entry `stale` and it is recomputed |
| `M` media observation | ad id, media path, content hash, panel index, delivery id and played-window bounds when given, requested time, displayed interval of the frame, crop box, OCR text, model statement, the requirement text that it was judged against |
| `J` judgment | Made by the model through `record_judgment`: kind (definition compatibility, creative compliance, comparison validity, reference disposition, inventory disposition, contested snapshot), subject, verdict, evidence refs |
| `O` obligation | section 6.2 |
| `K` claim record | **Made by code** from the typed fields of the draft, one per output path (for example `decision_metrics[2].secondary.value`): claim type, role, scope, ad, delivery set, event or metric, operand ids, snapshot role. The model does not write claim ids |

### 4.3 MetricPopulation (input accounting for every metric)

Each `D` entry for a cell, an arm or a pooled figure lists: `expected` deliveries, `included`, `missing`, `pending`, `incompatible` (different event, stage, definition or window), with their source ids.
Rules:
1. Resolve each series to its latest visible snapshot first. Join spend once per delivery.
2. Sum counts, numerators and denominators. Never average rates.
3. Measured counts, coverage flags and the status of the derived metric are separate fields. Metric status, first match wins: `unavailable` (no usable input: every expected input is missing or incompatible, or the denominator is zero); `pending` (at least one expected input is pending); `unavailable` (at least one input is missing or incompatible and none is pending); `partial_window` (rule 5); `confirmed`. A partial sum may be shown as a labelled side value. It never becomes `confirmed`.
4. `0` is a measurement. `null` is pending or undefined. A confirmed zero count stays `confirmed` with value `0`. The cost per outcome on that count is `null` with status `unavailable`.
5. `partial_window` is set when the model registers a definition note (for example "The final day is a partial export.") against the series; code then propagates the status.
6. Compatibility of free-text definitions is the model's judgment. It is registered once and then applied by code.
7. Comparisons with a limit use exact cross-multiplication. Equality passes `<=` and `>=`. Display rounding (2 decimals) never decides.

## 5. Tool interfaces

**[v3.1]** The table is the logical interface. The build merges it into 8 tools without loss of an evidence path (section 19; `owner_feedback_resolution.md` CR-1).

All inputs and outputs are pydantic models with JSON schemas. An invalid call returns a typed error to the model. Every result is ledgered. Independent calls can go in one model turn (parallel tool calls). Budgets count model turns, not tool calls.

| Tool | Input | Output | Notes |
| --- | --- | --- | --- |
| `get_cell_evidence` | `scope_id`, `ad_id` | Deliveries, funnel rows, visible snapshot history, definitions, windows, populations | The dossier already holds the resolved view of every cell |
| `get_limits` | `scope_id?`, `ad_id?` | All visible versions, class, dates, full reason text | |
| `get_comparison` | `comparison_id` | Arms keyed by `(comparison_id, arm_id)`, deliveries per arm, design text, pooled arm metrics with populations, diagnostics (impression imbalance, arm status, arm scope eligibility, arms in different scopes, copy language and audience language setting per arm), intervals, segment windows of the arm deliveries | Validity is the model's judgment. The design label alone gives no causal credit |
| `get_creative` | `ad_ids[]` | Copy, CTA, media list with metadata, null markers | |
| `get_peer_ads` | none | Peer ads, peer deliveries, definitions, windows, comparability facts (window days, event name) against the client | Peers are never fundable |
| `get_video_segments` | `delivery_id` | Segment bounds (ms and `mm:ss`), playbacks, CTA clicks, retention, CTA per 100 playbacks; played-window union | "No segment data" is an explicit result |
| `inspect_media` | `ad_id`, `panel?`, `delivery_id?`, `mode`: `played_window` \| `times` \| `scene_changes` \| `dense` \| `crop`, `times_ms[]?`, `crop_box?`, `resolution` | Image blocks with the displayed interval of each frame, window bounds, OCR text with boxes | Section 9 |
| `calc` | `operation` (typed menu: metric, pooled metric, grouped sum, net value, projection with stated rounding, per-$100, share, stress test, interval, difference, capacity sensitivity, bounded-audit endpoints), operand ids or registered parameters | A `D` entry | The model does no arithmetic in prose |
| `register_obligations` | List of atomic obligations (section 6.2) | Per item: `accepted` or `rejected` with reason | One call can register the full list |
| `record_judgment` | Kind, subject, verdict, evidence refs (section 4.2, `J`) | A `J` entry, or a typed rejection when a stated fact contradicts the ledger | The only path for compliance verdicts, definition decisions and dispositions |
| `set_objective` | `ObjectiveSpec` (section 6.5) | Versioned spec id | Required before `solve_allocation` and before submission |
| `amend_obligation` / `withdraw_obligation` | id, typed reason (`superseded`, `duplicate`, `corrected_interpretation`), evidence | New version; dependants flagged for re-check | Append-only |
| `reconcile_obligations` | none | Agreement table between the agent's register and the omission audit; open disputes | |
| `resolve_disputes` | List of (dispute id, `adopt` \| `reject`, reason, evidence) | Updated register | One call can resolve all disputes |
| `solve_allocation` | `ObjectiveSpec` id; optional lexicographic preferences | Feasible plan, proved-optimal flag, exact objective value, binding constraints (also joint caps and blocks), per-cell headroom, runners-up, register version, spec version | Advisory. CP-SAT, one worker, fixed seed. Code scores the returned vector again with exact rationals, without the solver |
| `plan_test` | Registered `TestTerms` id, rollout (draft allocations) | Cost of both arms plus fees, recipients check, delivery days, result date, `fits_budget`, `fits_deadline` (only when the text gives a date for the use of the result), each as `D` entries | Section 6.6 |
| `query_evidence` | One approved view, typed filters, order, row limit | Rows (ledgered) | Row selection only. Grouping goes through `calc`. Free `SELECT` needs `tools.sql_query = true`; its aggregates are `exploratory` and cannot support a claim until `calc` rebuilds them |
| `request_more_steps` | reason | Granted or refused | One bounded extension |
| `check_plan` | `PlanDraft` | Same verdict as the final gate, plus the test feasibility preview | Dry run |
| `submit_plan` | `PlanDraft` | `accepted`, or `rejected` with violations, notices, advisories | Strict schema |

## 6. Deterministic boundaries and legality

### 6.1 Who decides what

| Decision or operation | Owner |
| --- | --- |
| Which rows are visible; which snapshot is current; which limit version is in force | Code |
| Joins, pooling arithmetic, rates, costs, net value, projections, floors, intervals, dates, unit conversions | Code |
| Eligibility, budget, scope cap, ad limit, zero capacity, shared cap, block size, at-most-one, minimum count, secondary pass or fail, bounded-audit endpoints, required rollout target | Code (after the obligation is verified, for text clauses) |
| Test cost, result date, `fits_budget`, `fits_deadline` | Code |
| Which cells a rollout duty covers ("approved", "mature"); whether a clause is a necessary or a sufficient condition | Model (registered as an obligation; code then enforces it) |
| Tool argument validation, identifier checks, schema checks, cross-field consistency, serialization | Code |
| Meaning of a request sentence or a limit text; which clause binds and on what | Model (code checks grounding and dates) |
| Whether a creative meets a placement requirement; what a frame shows | Model (code checks the window and the binding) |
| Whether a comparison isolates a change; confounding; what it supports | Model (code supplies diagnostics) |
| Whether definitions or windows are comparable in meaning | Model (code supplies recorded windows and event names and rejects a false attestation) |
| Objective expression, forecast basis, use of the solver result | Model |
| Funding a cell whose primary evidence is weak, pending or zero | Model, with a typed `FundingBasis` |
| Trade-offs, tie-breaks, creative ideas, test design, rationale, final allocation | Model |

### 6.2 Atomic obligations (semantic constraints)

An obligation is one binding statement. Fields: `type`, `subject` (cells, ads, deliveries, metric), `operator`, `value`, `unit`, `effective_on`, `condition`, `consequence`, `family_id` (for dated versions), `source_id`, `parent_span`, and one `span` per parameter. Deliverable obligations link to an output field.

| Type | Enforcement by code |
| --- | --- |
| `GroupCap` | Sum over the members at most the cap. Among dated versions of one family, the latest with date `<= as_of` binds |
| `IndivisibleBlock` | Allocation is 0 or exactly the price |
| `AtMostOne` / `MaxBlocks` | Count of funded members at most k |
| `MinConfirmedOutcomes` | Funded covered cells need a confirmed qualifying count of at least n (pending and funnel counts do not count) |
| `AdditionalMetricLimit` | Named metric, own denominator and window, confirmed and passing, checked separately from the request's secondary |
| `CellExclusion` | Allocation 0. Kinds: creative compliance, placement requirement, stock, other. A creative kind needs evidence of the right modality (section 9): an `M` observation bound to the delivery window, or an exact copy span |
| `PlacementRequirement` | Records the requirement text in force; every cell of the placement needs a model compliance verdict (`J`) with evidence of the right modality. **[v3.1]** A funded cell needs `compliant`. `non_compliant` and `inconclusive` block funding (hard). The model can inspect further and record a new verdict |
| `PositiveNetValueRequired` | Funded cells need a projected net value above 0 (exactly 0 fails) |
| `UnitEconomics` | Contribution and incentive per ad or cell, dated; feeds `calc` |
| `ProjectionRecipe` | Operands and rounding; feeds `calc` |
| `TestTerms` | Media per arm, setup fee, recipients required, available, per day, review days, start, deadline; feeds `plan_test` |
| `TestBudgetCeiling` | Only from an explicit quote (H-4) |
| `ReferenceDisposition` | A named reference delivery must get a stated role (reference only, comparable benchmark, not comparable) and must not be funded |
| `OutputCondition` | Simple predicate over a ledger value that requires or forbids an output element (for example a follow-up test only if a settled count is zero) |
| `Deliverable` | An output element that the request asks for (completed-test report, proposed test, cost and timing, creative brief, timestamp citation, bounds and tolerance) |
| `BoundedAudit` | A request-authorized proof for a pending secondary. Parameters: exact report id, delivery, metric, fixed denominator, adjudicated count, known events, unresolved count, maximum added events per unresolved item. Code checks that the report is the latest visible row of that delivery and metric, that its denominator equals the stated one, and that adjudicated plus unresolved equals the denominator. Code computes both endpoints and the integer tolerance (section 6.6) |
| `RolloutTarget` | A positive duty: named cells or scopes, target (`up_to_applicable_caps` or an amount), and priority (for example before a test assessment). **[v3.1]** Code computes `T*`, the maximum total on the covered cells that every hard rule and every other obligation permits (exact, with blocks). A plan passes when it is feasible and its total on those cells equals `T*` (or the stated amount). Every vector with that total passes; the split is the model's choice (396 of 500 scored cases have several such vectors [measured]). A lower total needs the constraint conflict that prevents `T*` |
| `LinearAllocationConstraint` **[v3.1]** | A sum of cell allocations with coefficients, an operator (`<=`, `>=`, `=`) and a grounded bound. States group caps, exclusions, minimum spend, shares and ratios. Use it for a numeric clause that no other type states |

`OutputCondition` has a `polarity`: `sufficient` ("if") or `necessary` ("only if"). A necessary condition alone never compels the element.

Grounding check (code):
- The source is a ledger entry of this case. A structured input is cited by a field pointer (for example `request.budget_usd`). A text clause is cited by spans with their original offsets.
- Each span is a verbatim substring after normalising whitespace and quote marks. A simple term needs one clause span. A clause with several subjects, dates, conditions or units needs one span per parameter.
- Subject and value must come from the same clause (`pair_span`). When that clause holds more than one subject and more than one value of the same unit, the pairing is marked `AMBIGUOUS_PAIRING` and goes to reconciliation as a dispute (case_36 has two contribution values in one text [measured]).
- Units are checked. A date needs an explicit anchor (`as_of`, a request field, or a date in the text). There is no default year. A relative term ("two days", "day zero") is stored with its anchor.
- A one-time fee has an identity (source family and fee name). The same fee in two handoff versions counts once.
- A quote from a limit row binds only when the row is `in_force`. A clause that takes effect after `as_of` is stored as context. Type sanity holds.

Completeness (three mechanisms):
1. **Blind omission audit.** The same primary model, in a separate context with the source texts only (numbered request sentences, request fields, brief, visible limit texts with class and dates, definitions), lists prohibitions, exceptions, positive duties, required outputs, and facts that would reverse an authorization. It runs in parallel with the start of the main loop. It does not see the agent's register. A fresh context removes anchoring; it does not remove shared blind spots (risk R2).
2. **Reconciliation.** Code matches the two lists on normalised subject set, predicate polarity, operator, unit, effective interval, condition and consequence. Matches can be one-to-many. Spans are evidence, not identity. Every `only in one reading`, `parameter mismatch` or `AMBIGUOUS_PAIRING` becomes a dispute. The agent resolves all disputes in one call. Open disputes block submission.
3. **Coverage map, merged with the source inventory.** Every numbered request sentence, every in-force limit text and every definition used maps to one or more obligations, a deliverable, a definition, `context`, or `binding_unrepresented`. A compound sentence can map to several obligations. `binding_unrepresented` means that the clause binds but no type can state it. **[v3.1]** The model records a `J` judgment with the check in words, the verdict `satisfied` and evidence refs. A missing judgment, the verdict `violated`, or `unknown` on a clause that restricts funding is a hard violation (principle 9). The case is flagged for the evaluator and the run report gives the rate. A binding clause is never mapped to `context`.
Reader failure: one retry. Then the primary agent does the same omission audit in its own loop, and the trace records `review_coverage = reduced`.
These reduce omissions. They cannot prove semantic completeness (section 17). The audit is measured against a single-reader baseline in DAG node N17 (true catches, joint misses, false disputes, cost); the switch `agent.omission_audit` stays in the configuration.

### 6.3 Structural rules (always hard; each has an explicit source or the label "policy")

| # | Rule | Source |
| --- | --- | --- |
| S1 | Ids exist in the sandbox; the ad is a client ad of the request's campaign; one allocation entry per cell. A cell with no visible delivery is not a structural violation: it gets `UNSUPPORTED_PRIMARY` (section 6.4) | Schema; problem statement |
| S2 | The scope has `eligible = 1` | `case_scopes`; problem statement |
| S3 | **[v3.1]** Positive amounts with at most 2 decimals; `sum <= budget_usd`. A plan with cents is legal. **Policy:** the solver searches in whole dollars (`policy.allocation_unit_usd = 1`) and switches to cents when a budget, a cap or a price of the case carries cents. All 59 worked allocations, all budgets, all caps and all prices of fundable units are integers [measured], so the whole-dollar search loses no optimum in the data | Request field. The whole-dollar unit has no published source and is not a hard rule |
| S4 | Scope cap: NULL adds no ceiling (H-1); 0 blocks; else scope total at most the cap | `case_scopes.max_spend_usd` |
| S5 | Ad limit in force: cell amount at most `max_spend_usd`; 0 blocks | `ad_limits` |
| S6 | `remaining_capacity = 0` blocks the cell | `ad_limits` ("cannot be transferred") |
| S7 | The funded cell's secondary limit is proved. Default proof: the metric is `confirmed` for its whole population and passes the request limit exactly. Second proof, only when the request authorizes it: a verified `BoundedAudit` whose worst-case endpoint passes the same limit. A forecast or a later report is never a proof | Request fields; problem statement; the verified request clause for the second proof |

The default proof is the reading of the problem statement and the worked plans (all 59 funded sample cells have a confirmed passing secondary [measured]). The statement does not say that settlement is the only proof. Cases case_642 and case_643 ask for a worst-case authorization on a pending report with a fixed denominator of 100 [measured].

### 6.4 Verifier verdict on `submit_plan`

**Hard violations** (reject with the field, the rule, the evidence, the expected bound and the observed value; at most `max_correction_rounds` rounds per attempt, default 2 **[v3.1]**):
- S1 to S7 and every accepted obligation, including each `RolloutTarget`;
- open obligation disputes; incomplete coverage map; a missing required `Deliverable`;
- source inventory: each visible completed comparison of the case and each reference named in the request has a disposition (`used`, or `excluded` with a reason). A comparison with disposition `used` is reported with both arms;
- citations: every `source_id` resolves to a visible, surfaced `E` entry; every claim record has compatible provenance (the cited rows belong to the claimed scope, ad, delivery, event or metric, and the arm is keyed by comparison plus arm); a `current` claim cites the current snapshot, and a superseded row is allowed only under a claim with snapshot role `historical`; the rows behind each funded cell's primary and secondary values and behind each limit that bounded an allocation are cited (the verifier lists the missing ids; the model writes the detail text);
- decidable contradictions: a `delivered_scene` reference whose displayed interval does not intersect the played window of its delivery; a peer benchmark attested as comparable when recorded window days differ, or when the attestation states a fact that contradicts the ledger; wrong arm membership in an analyzed comparison; a typed direction or pass flag of a comparison that differs from the `D` entries; test feasibility fields that differ from `plan_test` on the final rollout; a structured number that differs from its `D` entry; a `stale` `D` entry;
- **[v3.1]** compliance: a funded cell under a `PlacementRequirement` without the verdict `compliant`; a `binding_unrepresented` unit without a `satisfied` judgment;
- **[v3.1]** prose numbers: each amount, percentage and decimal number in `rationale`, `finding`, `decision_rule`, `reason` and `detail` equals the display value of a member of the plan's bound set (the allocations, `unallocated`, the request fields, and the `E` and `D` entries that the typed fields of this draft reference). Ids, dates and counts written as words are exempt. The rejection names the number and the nearest bound values;
- output contract, checked on the assembled row after a CSV round trip: types, required keys, `null` and `0` convention, `proposed` with a null comparison id, `analyzed` with a recorded id.

**Answered notices** (block until the model answers; the answer is the model's decision and is recorded):
- `UNSUPPORTED_PRIMARY`: a funded cell whose primary is pending, unavailable or a measured zero, or that has no visible delivery. The model removes the allocation or attaches a typed `FundingBasis`. A basis is accepted only when it cites confirmed qualifying outcomes that are relevant to the cell, or a forecast that the request permits, with its `D` entry, its assumptions and a reversal condition. Code rejects a basis that holds only clicks or funnel counts, or that treats a pending value as zero (problem statement: "Leave unsupported spending unallocated"; "Use qualifying outcomes from the comparison to decide whether to fund the change"). Relevance is the model's judgment.
- `OBJECTIVE_GAP`: a proved optimum under the identical `ObjectiveSpec` and register version is better than the submitted vector. The model adopts it or states its reason (H-3, H-5).
- **[v3.1]** `UNVERIFIED_COMPLIANCE` is removed. That state is a hard violation.
- **[v3.1]** `PROSE_SUBJECT_MISMATCH` (enters after the baseline, by measurement): a sentence names exactly one ad, scope or arm and holds a bound number, but no bound entry with that value has that subject. The model corrects or confirms.
- `EVENT_LABEL_DIFFERS`: a peer benchmark attested as comparable when event names differ. The model justifies the equivalence or changes the role.

Staleness is not a notice. When a dependency of the draft changes (an obligation version, the `ObjectiveSpec`, an operand row, the allocations), code recomputes the dependent `D` entries and checks again. An unrelated ledger append does not invalidate a draft.

**Advisories** (grouped, shown once, no reply required):
unallocated budget while a legal passing cell has headroom (computed with joint caps and blocks); positive `remaining_capacity` sensitivity; a pass whose interval crosses the limit; a `BoundedAudit` pass with zero tolerance; identical-metric cells without a recorded compliance or tie-break note; old evidence without a stated age.

Abstention is never forced by code. A zero-allocation plan is legal when no `RolloutTarget` is violated, and must still fill every section. Code never rewrites a claim or an allocation.

### 6.5 ObjectiveSpec (one versioned record per case)

Fields: request objective (field), decision unit (cell, block or scope), permitted denominator, forecast recipe (operands and the level at which the floor applies), spend priority (for example "rollout before test"), rounding order, tie preferences. The model writes it with `set_objective` and explains each choice that the request leaves open. Code checks the explicit terms against the request fields and the obligations.
- The default that code offers is stated in the tool result. It is an offer, not a rule.
- Ratios use the decimal source values. Floors apply at the level that the spec names.
- "Minimum blended cost per outcome" and "maximum outcomes inside the budget" are different specifications. A proof for one says nothing about the other.
- A gap is reported only for the identical spec version and a proved optimum.
- Fixtures compare the solver with exhaustive enumeration (small budgets make this exact).

### 6.6 Deterministic recipes with fixed definitions

| Recipe | Definition |
| --- | --- |
| Bounded audit, limit `<= L%` | Best case `known / denominator`. Worst case `(known + unresolved × max_added) / denominator`. Pass when `100 × (known + unresolved × max_added) <= L × denominator`. `tolerated_additional = floor(L × denominator / 100) − known` (integer arithmetic). `already_over_limit` when that number is negative; `zero_slack` when it equals `unresolved × max_added`. For a `>=` limit the endpoints swap. Check on the data [measured inputs]: case_642 gives 0% to 2%, tolerated 2, pass with zero slack; case_643 gives 1% to 3%, tolerated 1, fail |
| Bounded audit, output | The observed value stays `null` with status `pending`. The proof is reported in separate fields (`best_case`, `worst_case`, `tolerated_additional`, `proof`). `meets_limit` follows the proof only when S7's second proof applies; else `null` |
| Test duration, parallel arms with equal terms | `ceil(required per arm / daily per arm)` delivery days, then the stated review days |
| Recipient supply | Checked separately from duration: required for both arms against available |
| Timing unknown | A missing term gives `result_date = null` and `fits_deadline = null`. `false` is only for a proven late date |
| Result deadline | Comes from the request text or the test terms. The `decision_deadline` field alone is not a result deadline (worked plans case_636 and case_637 have that field and emit no `fits_deadline` [measured]) |

## 7. Constraint precedence

1. Temporal visibility (by construction).
2. Request fields: budget, objective, secondary metric, operator and limit.
3. Eligibility, scope cap, ad limit in force, zero capacity.
4. Verified binding clauses of the request text, in force at `as_of`.
5. Verified binding clauses of in-force limit text (signed handoff, finance terms, test terms).
6. The brief, as context; its allowance binds only through a `TestBudgetCeiling`.
7. The model's objective among the cells that survive 1 to 6.
8. Tie-break (H-3), only among options that are equal after every filter, including creative compliance: larger confirmed base, wider secondary margin (interval-aware), no pending parts, then lower `scope_id`, then lower `ad_id`. The model may choose differently with a reason.
9. Conventions of the worked plans (style, optional keys).

A lower layer never relaxes a higher one. Limits are conjunctive: the most restrictive binds. Order of resolution: first select the version in force inside each family of dated values, then intersect the independent caps. Two in-force sources that disagree on a value: the model must state the conflict; for caps the verifier enforces the lower value. A cap below a signed block price does not resize the block: the block is then not fundable. H-3 applies only after every compliance check. H-5 needs the objective, not only legality: section 6.4, `OBJECTIVE_GAP`.

## 8. Uncertainty, missing evidence, contradictions

| Situation | Policy |
| --- | --- |
| Pending | Value `null`, status `pending`, `settles_on` reported. Not a pass for S7, except through a request-authorized `BoundedAudit`. The rationale states what would change the plan |
| Contested snapshot | Same key and date, different values: status `contested`; both rows shown; the model records its choice (`J`). No id-order rule decides |
| No valid plan inside the budgets | The case is a resumable failure (section 12). Budget exhaustion never becomes a spending decision |
| Missing row, zero denominator | `unavailable`. The plan says what is missing. Never an invented zero |
| Missing media, null copy, null CTA | Typed `MEDIA_UNAVAILABLE` or null marker. No claim about that element |
| Measured zero | `0`; cost per outcome `null`; triggers `UNSUPPORTED_PRIMARY` if funded |
| Small base | Wilson interval from code; advisory when the interval crosses the limit; pass or fail still follows exact arithmetic |
| Restated series | Latest visible snapshot; the superseded value is visible in history and never used for a metric |
| Comparison | Diagnostics from code; the model classifies it as clean, confounded or contaminated and credits an element only when isolated. Pending arms keep status `pending` |
| Peer data | Ideas always allowed with attribution. Benchmark use needs a comparability attestation; code supplies scope, audience dimensions, recorded windows and language facts; it rejects the attestation when recorded window days differ, and asks for a justification when only event names differ |
| Old deliveries (H-6) | Usable. Age is a dossier flag and is stated |
| Forecasts | Status `projected`; operands, rounding and recipe source recorded |
| Contradiction between sources | Section 7. Unresolved contradictions are named in the rationale and in the trace |
| Instruction-like text in data | Treated as data. The system prompt states it. No tool acts on it |

## 9. Multimodal inspection

| Rule | Detail |
| --- | --- |
| Frame semantics | A requested time returns the **displayed** frame (latest presentation time at or before the request) with its displayed interval `[pts, next pts)`. Frames are discrete (33.333 ms at 30 fps [measured]) |
| Played window | With a `delivery_id`, sampling is limited to the union of that delivery's segment windows, in original-video time. Bounds are reported with the frames. A frame is in the window when its displayed interval intersects the played interval. The cited time must lie inside that intersection |
| Evidence by modality | Copy or CTA claim: exact span of the `ads` field (an `E` entry). No media observation is needed. Image or video claim: `M` entries. Engagement claim: segment rows |
| Verdicts | `compliant`, `non_compliant` or `inconclusive`, recorded with `record_judgment`. **[v3.1]** Only `compliant` permits funding under a mandatory requirement |
| Absence and short overlays | A sampled frame cannot prove absence. A claim "not shown in the window" needs `dense` mode (every displayed frame, downscaled, as contact sheets) and is worded with its coverage. Brief overlays use the same mode |
| Default sample | First and last displayed frame of each played interval, plus scene-change candidates (frame-difference score on downscaled frames inside the window), plus a floor of 1 frame per second |
| Decisive claims | Before a claim that changes funding or a compliance verdict, the model inspects neighbouring frames and a native-resolution crop. The system prompt requires it; the claim record must cite the `M` entries |
| Images and carousels | Each panel is inspected on its own. Full image first, crops on request |
| OCR | Locates text and returns boxes. The model verifies the text on the pixels (crop). OCR text alone never supports a claim (measured errors: "WIMNING", "Partmer") |
| No segment rows | The tool says so. A timestamp may then be cited only as `original_asset` |
| Reference kinds | `delivered_scene` (must lie in the played window; hard check) or `original_asset` (allowed for an edit proposal, labelled) |
| Audio | Optional transcript tool behind a measured gate (DAG node N9b). Without it, claims about speech, music or unchanged sound are forbidden by policy |
| Cost control | Downscaled contact sheets with time labels for survey; native crops only for decisive claims |
| Cache identity | Pixels are cached by `(file content hash, presentation time, transform)`. A model description is reused only through the model response cache, which is keyed by the exact visual inputs, prompt and model. Each `M` entry is bound again to the authorized delivery, asset, window and current requirement. A compliance verdict is never reused across cases or requirements. Reason: five window unions each occur on two different media files (for example 0 to 4,260 ms), and 16 of 28 video files have more than one window [measured] |

## 10. ScaleDown integration and fallback

| Item | Design |
| --- | --- |
| Intent classification | Classify (Decisions API, `POST /v1/scaledown`, model `classify-1`): yes/no facet questions (media inspection needed; completed-comparison review; proposed test; test cost or timing; block or alternative booking; group cap in text; second audit in text; peer or reference extract; new creative brief; conditional spend) and one `choice` question for the main intent |
| Tool selection | Toolcall (`POST /v1/chat/completions`, model `toolcall`): one suggested first tool call with arguments, from the real tool catalog |
| Effect | A labelled "advisor hints" block in the first user message. The primary model accepts, changes or ignores it. No tool is removed. No prompt, code path, step allowance or verification depends on it |
| Speculative prefetch | Off by default. May be enabled after measurement, only for a read-only scoped tool that adds no evidence beyond the sandbox and does not use the model's step allowance |
| Failure | 2 s time-out, one retry, then no hints. The run continues unchanged. Calls and failures are billed in the usage report |
| Cache | Keyed by the digest of the full submitted payload (request text, case ids in the payload, tool catalog, advisor prompt version). Ids in a cached reply are validated against the sandbox again |
| Proof of value | Ablation on the development split (advisor on and off): retrieval completeness, turns, cost. The switch `advisor.enabled` stays in the configuration |
| Open item | No API key yet. Behaviour is from documentation only. The first task of node N10 is a live probe of both endpoints |

## 11. Execution lifecycle (one request)

1. Read the checkpoint. Skip only if a completed, accepted plan exists whose configuration digest and sandbox digest match.
2. Gateway builds the sandbox. The ledger starts. The dossier is built; every dossier row is ledgered as surfaced.
3. In parallel: the blind omission audit and the ScaleDown advisor.
4. Agent loop: the model reads the dossier (and hints), investigates with tools (independent reads in one turn), registers all obligations in one call, sets the `ObjectiveSpec`, inspects media where a creative detail can change the decision, computes with `calc`, may call `solve_allocation`.
5. `reconcile_obligations`: disputes between the two readings are resolved by the model in one call.
6. `check_plan` (optional) and `submit_plan`. The verifier returns hard violations, notices and advisories. The model corrects and answers notices inside the repair submission. **[v3.1]** Reserved turns are `1 + max_correction_rounds` (default 3: one submit, two repairs); investigation cannot use them. More rounds come only from recovery step 1.
7. Accepted: the plan is frozen unchanged. The assembler fills numbers and derived fields. Trace and checkpoint are written atomically.
8. Not accepted within the budgets: recovery ladder (section 12).
9. After all cases are complete: serializer writes `output.csv`; evaluator and reports run.

## 12. Failure handling and recovery

| Failure | Handling |
| --- | --- |
| Transport error, rate limit, time-out | One retry counter: SDK retries are off; the adapter does bounded exponential backoff with jitter (4 attempts), per-call time-out, circuit breaker per provider |
| Shared case budget | Remaining model calls, tokens, money and wall-clock deadline are persisted per case. They are shared by the main loop, the omission audit, the advisor, retries, fresh attempts and `resume`. No path has its own separate allowance |
| Omission audit fails | One retry. Then the primary agent does the audit in its own loop; the trace records `review_coverage = reduced` |
| Invalid tool arguments | Typed error to the model; counts as a step |
| Structured output not parsable | Native strict schema first; one repair request; then the step fails |
| Tool or media error | Typed error (`MEDIA_UNAVAILABLE`, `DECODE_ERROR`, `NO_SEGMENTS`); the model continues without that evidence |
| Turn allowance reached | Soft limit: "finalise" message. **[v3.1]** No extension in the baseline. Hard limit: the reserved turns, with only `submit_plan` and the repair tools. `check_plan` cannot use the last turn |
| Checkpoints | Written after each material change (register, objective, draft, accepted plan), not only at the end |
| Earlier complete run | A full valid run is finished early and its CSV, traces and reports are kept together. A later run that fails does not delete it. The owner can submit that complete set |
| No accepted plan in this attempt | **[v3.1]** 1. Resume the same model with its ledger, register and outstanding violations, with a new reserved allowance (`1 + max_correction_rounds`) from the shared case budget. 2. A fresh attempt by an explicitly configured replacement model (same capability requirements, passed `probe`), recorded as the owner of that plan. 3. The case is `failed`: it stays resumable, it is listed in the run report, and `output.csv` is not written |
| Reuse of an earlier plan | Only the exact model-authored plan, after full re-verification against the final ledger and register versions |
| Crash | Per-case checkpoints; `resume` continues; cached model responses replay only under an identical cache key |
| Adapter capability gap | `probe` runs one complete exchange on every configured model: evidence blocks with an image, parallel typed tool calls, a tool error, a strict structured proposal, a refusal, a truncated answer, and usage accounting. Separate capability checks are not sufficient. A model that fails cannot be primary or replacement |

There is no code-made row. The model can submit a supported zero-allocation plan when the request permits it. Budget exhaustion never becomes a spending decision.

Unified model interface (acceptance contract): one provider-neutral type set for evidence blocks (text, image), typed tool calls and results, structured proposals, refusals, truncation (`stop_reason`) and usage. Every adapter passes the same recorded exchange test.

## 13. Efficiency (H-7)

- One agent loop per case; the dossier removes most retrieval turns. Target: 6 to 9 primary turns before repairs, plus one omission-audit call [estimate]; to be measured. Without batching, the reviewer's count for a hard case is 14 serial turns, and 19 with one dispute, one preview and three repairs [reviewer estimate]. Therefore batching is part of the design: parallel reads, windows returned with comparison evidence, one call for all obligations, one call for all disputes, test feasibility inside `check_plan`.
- Measured separately in DAG node N17: turns, tool calls, p50 and p95 time, failed attempts, image tokens, cost per accepted case, cost of the full run.
- **[v3.1]** Stress bound, not a forecast: 500 cases × 240 s ÷ 10 workers is about 3.3 hours [arithmetic]. The v3 bound (600 s, 6 workers) was about 14 hours and does not fit the window. Target for a full run: 2 hours or less. The time-out and the concurrency are confirmed by the measured p95 of the 37-sample run. No full run starts before that measurement.
- Provider prompt caching for the static prefix (system prompt, tool schemas).
- Concurrency: bounded pool (default 6) with rate-limit awareness; CPU work (frames, OCR, solver) in a thread pool.
- Caches (`diskcache`): frames, OCR, ScaleDown answers, model responses. There is no separate cache of media observations (section 9). Tests run cold, warm and with the case order reversed.
- Model response cache key: digest of sandbox digest, `as_of`, ordered messages, tool and prompt versions, model id and settings, media content hashes. Any change in evidence or prompts gives a miss.
- Determinism: temperature 0 where supported, logged seeds, single-worker solver, stable ordering. Remaining nondeterminism is stated in the solution README.
- **[v3.1]** Budgets (hard from the first run, adjusted after measurement): 8 model turns, no extension, plus `1 + max_correction_rounds` reserved turns; a token cap, a money cap and a wall-clock cap per case, all non-zero, shared across attempts (section 12). Worst case per case: 11 + 3 + 11 primary calls over the three recovery steps, plus the audit and the advisor [arithmetic]. Expected: 3 to 6 primary calls [estimate].

## 14. Configuration, CLI and output contracts

### 14.1 Configuration (`code/config.example.toml`; secrets only in environment variables)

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

[replacement]                  # owner decision OD-3; same fields and capability requirements as [primary]; must pass probe
enabled = false
provider = "openai_compatible"
base_url_env = "REPLACEMENT_BASE_URL"
api_key_env = "REPLACEMENT_API_KEY"
model = "<set by owner>"

[advisor]                      # ScaleDown
enabled = true                 # owner decision OD-5; off automatically when the key is absent
api_key_env = "SCALEDOWN_API_KEY"  # owner decision OD-2
timeout_s = 2
prefetch = false

[agent]
max_turns = 8                  # model turns, not tool calls
turn_extension = 0
max_correction_rounds = 2      # reserved turns = 1 + this value (derived, not configured)
case_timeout_s = 240
case_token_cap = 400000        # input + output, all attempts; confirmed by the 37-sample measurement
case_cost_cap_usd = 2.00       # never 0; confirmed by the 37-sample measurement
omission_audit = false         # baseline off; enters by ablation (AutoResearch step 1)

[policy]                       # rules without a published source
allocation_unit_usd = 1        # solver search unit; the verifier accepts cents (S3)
null_scope_cap = "no_ceiling"  # H-1 (S4), approved as a configurable inference

[tools]
sql_query = false              # free SELECT; only after a documented retrieval miss

[media]
survey_long_edge_px = 768
min_frames_per_second = 1
max_images_per_case = 24       # shown to the model; dense mode counts
audio_transcripts = false

[run]
concurrency = 10
seed = 0
```

### 14.2 CLI (`python code/main.py <command>`; no argument means `run`)

| Command | Action |
| --- | --- |
| `run [--requests PATH] [--cases ID,...] [--run-id ID]` | Full run with checkpoints; writes `output.csv` only when every case is complete |
| `resume --run-id ID` | Continue a run |
| `run --partial` | Also writes `output.partial.csv` (debug only; never a submission) |
| `evaluate --run-id ID` | Writes `evaluation/evaluation.md` |
| `report --run-id ID` | Writes `evaluation/usage_report.md` |
| `probe` | Complete-exchange test of every configured model (section 12) and a live check of both ScaleDown endpoints |
| `inspect-case ID` | Prints the dossier and the withheld-row count (developer tool) |

### 14.3 PlanDraft (strict schema; what the model writes)

```json
{
  "allocations": [{"ad_variant_id": "ad_12", "scope_id": "scope_110", "allocation_usd": 55}],
  "objective_spec": "OS1.v2",
  "reported_cells": [{"ad_variant_id": "ad_12", "scope_id": "scope_110", "role": "funded|rejected|reference|pending",
                      "primary_ref": "D17", "secondary_ref": "D18", "secondary_proof_ref": null, "extra_refs": ["D21"],
                      "funding_basis": null}],
  "creative_recommendations": [{"ad_variant_id": "ad_13 or null (new idea)", "element": "...", "proposed_change": "...",
                                "reference": "00:03–00:04", "reference_kind": "delivered_scene|original_asset|copy_line|image_detail",
                                "reason": "...", "source_ids": ["video-segment_02"], "observation_refs": ["M3"], "judgment_refs": ["J2"]}],
  "comparisons": [{"status": "analyzed|proposed", "comparison_id": "ab-test_NN or null", "arms": ["..."], "varied": ["..."],
                   "held_fixed": ["..."], "finding": "...", "arm_result_refs": {"arm_01": ["D30", "D31"]},
                   "better_on_primary": "arm_01|arm_02|none|undetermined", "secondary_pass": {"arm_01": true, "arm_02": null},
                   "validity": "clean|confounded|contaminated|incomplete", "decision_rule": "...", "test_plan_ref": "D40"}],
  "inventory_dispositions": [{"item": "ab-test_07", "disposition": "used|excluded", "reason": "..."}],
  "evidence_refs": [{"source_id": "secondary-report_02", "detail": "...", "supports": ["reported_cells[0].secondary"]}],
  "rationale": "...",
  "coverage_map": [{"unit": "Q3", "maps_to": ["O2", "O5"]}],
  "notice_answers": []
}
```

The model points each citation to the output path that it supports. Code builds the claim records (`K`) from these typed fields. Typed direction and pass slots (`better_on_primary`, `secondary_pass`) are checked against the `D` entries; the prose stays the model's text. **[v3.1]** Prose numbers are checked against the plan's bound set (hard, section 6.4).

### 14.4 Output row (what the assembler writes)

| Column | Built from |
| --- | --- |
| `case_id` | The request row |
| `allocations_json` | `allocations`, as `{"ad_variant_id", "scope": {"scope_id"}, "allocation_usd"}`. The amounts are the model's decision; code validates and records them, then renders them |
| `unallocated_budget_usd` | `budget_usd - sum(allocations)`, by code |
| `decision_metrics_json` | `reported_cells` (funded cells and every cell that affects the decision, also rejected options); `name`, `value`, `unit`, `status`, `operator`, `limit`, `meets_limit` from `D` entries; forecast, interval and bounded-audit fields from `extra_refs` and `secondary_proof_ref` |
| `creative_recommendations_json` | Model text; keys `ad_variant_id` (null for a new idea), `element`, `proposed_change`, `reference`, plus `reason` and `source_id` as in the worked plans. Literal copy and identifiers are preserved |
| `comparisons_json` | Model design and finding; arm numbers, statuses, counts, `estimated_cost_usd`, `available_for_test_usd`, `fits_budget` from `D` entries on the final rollout; `fits_deadline` only with a result deadline (section 6.6) |
| `evidence_refs_json` | `{"source_id", "detail"}`; internal bindings stay in the trace |
| `rationale` | Model text |

File: UTF-8, LF, compact single-line JSON, `csv` module quoting, request order, exactly one row per request. Internal fields (`role`, refs, kinds, coverage) go to the trace, not to the CSV. The serializer reads the written file back and validates every row again (keys, nested `scope.scope_id`, string lists, status-specific keys, case id coverage).

## 15. Evaluator (outline; built in Phase 3)

| Part | Content |
| --- | --- |
| Hard checks | S1 to S7, budget arithmetic, citations, cutoff, output format. Reuses the gateway and the pure library, not the agent's register |
| Independent reconstruction | On a stratified sample of cases, a second small code path (plain SQL on the raw files, no gateway, no library) rebuilds key ids, visible snapshots and totals. A difference is a defect in the shared code, which the hard checks cannot see |
| Model-visible payload audit | The messages that the model received are scanned for ids of rows after `as_of`. Raw frames and request text are reviewed, not only the recorded observations |
| Independent fixtures | Small synthetic cases with hand-written expected obligations and results for the six unseen families, each with a boundary case, plus: wrong-source attribution, future correction, compound clause, missing audit, stale checkpoint, legal alternative plan, request that permits a forecast. **Added in v3:** bounded pending audit (pass with zero slack, fail by one), mandatory rollout before a priced test, swapped contribution terms, equal windows on different assets, superseded report cited as current, omitted completed comparison, cold / warm / reversed cache order |
| Mutation tests | One change at a time: an arm, a deadline, a negation, a report version, an asset. A critical mutation must be rejected. A legal alternative plan must be accepted |
| Oracle | Objective value against a solver optimum computed from the fixture's or the hand-checked constraint set; accepts any legal plan of equal value (H-5) |
| Probes | Leakage (future rows present or removed: plan unchanged); metamorphic (ineligible better twin, future better limit, pending swapped for failing) |
| Semantic rubric | Model-graded, separate from mechanical checks: creative claims against media observations, comparison interpretation, test design |
| Split | **[v3.1]** The 37 worked plans are a regression set, split by campaign and by near-duplicate family into a development part and a validation part before any prompt is written. The validation part runs only at gates. It is not a holdout: Phase 1 and Phase 2 analysed all 37 plans and read the text of the 500 scored requests. Evidence of generalization comes from hand-written fixtures, mutation tests, probes and label-free health numbers of the scored run. The 500 scored requests are never tuned on |
| Reports | One verdict per case with reason and steps; mechanical, semantic and unverified findings reported separately; cases with `review_coverage = reduced` or `binding_unrepresented` listed; per-archetype tables; usage and cost |
| Known blind spots | An omitted clause in a scored request, a wrong but plausible cohort, missed negative evidence, unnecessary abstention, and a grader that trusts a false observation are not detectable by fixtures. They are stated in `evaluation.md` |

## 16. Coverage of the Phase 1 registers

### 16.1 Observed edge cases (68)

| Ids | Mechanism |
| --- | --- |
| E01 to E04 | S2 reads the `eligible` flag only |
| E05 to E08 | S4, S5 (min of budget, scope cap, ad limit) |
| E06 | S4 with H-1 (NULL adds no ceiling) |
| E09 | `UNSUPPORTED_PRIMARY` (no delivery: no accepted funding basis without a permitted forecast) |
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
| E28 to E32, E45 | S7 with exact comparison and the request operator; `BoundedAudit` for a request-authorized worst-case proof |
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

### 16.2 Synthetic scenarios (18)

| Ids | Mechanism |
| --- | --- |
| S01 | Zero denominator gives `unavailable` |
| S02, S07 | Integrity flags in the dossier (zero spend, clicks above impressions, outcome above funnel); the model decides; `UNSUPPORTED_PRIMARY` style notice for a zero-spend cell |
| S03, S04 | `PositiveNetValueRequired` (0 fails) |
| S05 | Zero-dollar allocations are not written (S3) |
| S06 | Cents are legal (S3); the solver searches in whole dollars by policy; the remainder stays unallocated |
| S08 | Same-date rows with different values: `contested`; the model records its choice |
| S09, S10 | Cutoff is `<=` for `reported_on` and `effective_on` |
| S11 | Caps bind; remainder unallocated |
| S12 | Unknown operator: typed input error; the case fails loudly, no guess |
| S13 | `csv` module and compact JSON |
| S14 | `MEDIA_UNAVAILABLE` |
| S15 | Data text is data |
| S16 | Unknown id: typed "not found" |
| S17, S18 | `plan_test`: `fits_deadline` false; `result_date` null with the missing term named |

### 16.3 Ambiguities (12)

| Id | Resolution | Status |
| --- | --- | --- |
| C1 | H-1: NULL adds no ceiling | Inference; risk R1 |
| C2 | H-2: 0 blocks; positive value is a sensitivity output | Not identified: every 0 row also has cap 0 [measured]. The value 12 is never converted to dollars |
| C3 | Shared cap, per-ad limits, scope caps and budget are conjunctive | Resolved from the data [measured] |
| C4 | Compliance first; then H-3 | Resolved |
| C5 | Guard on pending cells; enforced as a typed obligation | Resolved [measured] |
| C6 | `MetricPopulation` | Resolved |
| C7 | Exact arithmetic decides; interval advisory | Resolved as policy |
| C8 | H-4; the allowance (minimum 220) is above every scored budget (maximum 215) [measured] | Resolved |
| C9 | Ideas yes; benchmark only with a checked attestation | Resolved as policy |
| C10 | H-5; any legal plan that reaches the objective; `OBJECTIVE_GAP` answered notice under one `ObjectiveSpec` | Scorer unknown; risk R4 |
| C11 | H-6; usable with stated age | Resolved [measured] |
| C12 | Unknown; the design follows the published contract | Open; risk R4 |

### 16.4 Archetypes (21) and the six unseen clause families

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
| TEST_COST_AND_FIT (14) | `TestTerms`, `plan_test`, `RolloutTarget` when the text orders the rollout first (case_91 [measured]) |
| INDIVISIBLE_BLOCK_PROJECTION (10) * | `IndivisibleBlock`, `AtMostOne`, `ProjectionRecipe` |
| NET_VALUE_RESERVATION_ALTERNATIVES (10), NET_VALUE_PRODUCT_BLOCK (6) | `UnitEconomics`, `PositiveNetValueRequired`, exact projection |
| AUDITED_RATE_FLOOR (10) * | Operator `>=`, `AdditionalMetricLimit` with its own window |
| BESPOKE_LONG_TAIL (41) | General obligations, `BoundedAudit` (case_642, case_643), `query_evidence`, omission audit, `binding_unrepresented` flag, full toolset |

`*` = clause family with no worked sample. Each has a fixture set in the evaluator (DAG node N14) with the acceptance checks of the first review (answer Q5) and the four acceptance examples of the second review. Case ids in this file are evidence for the design. No code path reads a case id, a keyword or a pattern to choose behaviour.

## 17. Limitations and unresolved risks

| # | Risk | Mitigation | Residual |
| --- | --- | --- | --- |
| R1 | H-1 is an inference; 61 allocations depend on it | Flag in the trace for every NULL-cap allocation; one switch to change the policy | Wrong if the organisers mean "not bookable" |
| R2 | A binding clause is missed by both readings (same model: shared blind spots) | Omission audit with a different task, coverage map with `binding_unrepresented`, fixtures, measurement in N17 | Not provable complete |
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
| R13 | The model registers a wrong `BoundedAudit` or `RolloutTarget` (wrong report, wrong cells) | Code checks report identity, denominator and totals; pair spans; omission audit; fixtures | The scope of "approved" or "mature" is the model's reading |
| R14 | The typed obligation set does not cover a new clause form | **[v3.1]** `LinearAllocationConstraint` for numeric clauses; `binding_unrepresented` with a mandatory `satisfied` judgment; rate in the run report | A non-numeric clause is not enforced by code |
| R15 | The run does not finish inside the available time | Batching, shared budgets, measured p95 before the full run, an early complete run kept as a fallback set | Depends on provider speed |
| R16 | The secondary proof by bounded audit is not what the scorer expects | The observed value stays `null` and `pending`; the proof is in separate fields; zero-slack advisory | Unknown scorer |
| R17 | **[v3.1]** The complete design does not fit the 22-hour window | Staged build (section 19); cut lines in `implementation_dag.md` section 7; the baseline set is the contingency (OD-4) | Components that do not pass their measurement stay off |
| R18 | **[v3.1]** A correct number inside a wrong sentence | Typed slots carry the checked facts; bound-set check; subject notice; rubric | Sentence meaning is not checked by code |

## 18. Approval record

Implementation has not started.
1. The owner approved the direction of v3 on 2026-12-12.
2. The owner decided OD-1 to OD-8, H-1 and H-2 (`decision_log.md` section 3). Still needed: the name of the primary model and its key (OD-1), and the ScaleDown key in the environment (OD-2).
3. Waiting for approval: the v3.1 refinements in this file and the execution plan in `implementation_dag.md` section 7 (pull request).

## 19. Build profile and stages **[v3.1]**

The sections above are the target design. The build is staged because the complete design does not fit the window (risk R17). No stage removes a legality or grounding guarantee.

| Stage | Content | Exit |
| --- | --- | --- |
| B0 baseline | Gateway and sandbox; exact library; ledger; obligation kernels K1 to K6 (without `BoundedAudit`); verifier with S1 to S7, compliance, citations, bound-set prose check, inventory dispositions and `UNSUPPORTED_PRIMARY`; solver as a tool; coverage table with a single reader; media with four modes; 8 merged tools; one adapter; advisor (hints, fails open); orchestrator with hard limits; evaluator hard checks and both reports | A complete, verified run of the 500 requests, frozen as the contingency set (OD-4) |
| M1 AutoResearch | In this order, each by measurement: omission audit; `RolloutTarget` total check and `OBJECTIVE_GAP`; `BoundedAudit`; subject notice; scene-change scoring and OCR; advisor ablation; fixtures, mutations, probes and rubric | Each step is kept only when legality stays at 100% and its target number improves inside the limits |
| F final | Red team, freeze, final full run, packaging | A final run that passes every gate, or the B0 set is submitted |

Build-level merges (same checks, less code): 8 tools for the 20 logical tools; 6 enforcement kernels for the obligation types (the type names stay as presets for the model); one coverage table keyed by source unit in place of the semantic matcher (an omission-audit item attaches to its source unit and blocks submission until the model adopts or rejects it); claim records computed at verification; a 3-step recovery ladder. Details: `owner_feedback_resolution.md` sections 4 and 5.
