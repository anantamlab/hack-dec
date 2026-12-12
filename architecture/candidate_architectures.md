# Phase 2: candidate architectures, comparison and selection

Author: Fable 5.2 (`claude-fable-5-2`). Date: 2026-12-12.
Scope: design only. No production agent, no scored prediction, no change under `dataset/`.
Inputs: `problem_statement.md`, `README.md`, `AGENTS.md`, `SUBMISSION.md`, `dataset/output_json.md`, the foundational rulebook (Phase 2 prompt, sections 3 and 4), all Phase 1 deliverables in `analysis/`, and the Phase 2 investigation scripts in `architecture/investigation/`.

Labels used in this file:
- **[measured]**: a number produced by a script on the dataset in Phase 1 or Phase 2.
- **[estimate]**: an architectural expectation. It has not been measured. It must be measured in Phase 3.

## 1. Investigations resolved before design

Scripts: `architecture/investigation/inv_01` to `inv_07` (read-only; run with `PYTHONPATH=. python -P -X utf8 <script>` from that folder, or with `code/.venv` for `inv_07`).

| Topic | Finding [measured] | Consequence for architecture |
| --- | --- | --- |
| Shared cap (18 cases, `inv_01`) | The request text lists dated cap versions. No version is dated after `as_of`. The cap in force is below the sum of the per-ad limits in force in 9 cases (for example `case_82`: 110 against 72 + 53) and equal to it in 9. Scope caps and the budget also apply. | The shared cap is one more conjunctive constraint over a named set of ads. It needs a typed group-cap constraint with dated-version resolution. C3 is resolved: all limits apply together. |
| Indivisible blocks (10 cases, `inv_02`) | The recipe is in the request text. Block prices are the signed `ad_limits` rows. `case_54`: block projections are `floor(150/1453.08 x 108) = 11` and `floor(71/1453.08 x 156) = 7`. The ad with the worse projection per dollar gives the larger whole-block count. | A greedy rule by cost per outcome picks the wrong block. The plan needs exact arithmetic and a choose-at-most-one integer model. |
| Net contribution (16 cases, `inv_02`) | Reservation cases: contribution per order is in the signed `ad_limits.reason` row; the incentive is in the request field; a "next-cycle" row is dated after `as_of`. `case_59`: `21 x (9.20 - 0.55) - 135 = 46.65` against `28 x (6.30 - 0.55) - 135 = 26.00`, so the ad with fewer outcomes wins. Product-block cases: contribution per ad is in the request text with an effective date. One projection is `28.998`, so floating point near an integer is a real risk. | Unit economics are a typed, per-ad, dated parameter set extracted from text. Calculators must use exact rational arithmetic. |
| NULL scope cap, H-1 (`inv_03`) | 80 eligible scopes have a NULL cap. 62 have an ad limit in force. The other 18 are in plain "Which creative earns the next $N" requests (14) and simple next-dollar requests (4), with passing cells. Cap 0 exists as a separate explicit value (20 scopes). | NULL means "no scope-level ceiling recorded". Budget and ad limits still apply. |
| `remaining_capacity`, H-2 (`inv_03`) | 18 rows. 17 are `0` together with `max_spend_usd = 0`. One sample row (`case_01`) has `12` beside `max_spend_usd = 55`, and the worked plan allocates $55 there. | The value is not a dollar amount. It is a fulfilment count. `0` blocks. A positive value bounds projected outcomes. |
| Ties, H-3 (`inv_04`, `inv_06`) | 31 cases hold eligible passing cells with identical spend and outcome count. 20 are placement-review requests with an explicit creative requirement; 11 are bespoke requests that ask to reconcile a placement note with the creative. In `case_61` the ad with the better secondary headroom is not the ad that the creative requirement names. | These ties are decided by creative compliance, which is a filter. The numeric tie-break of H-3 applies only after every filter. |
| Testing allowance, H-4 (`inv_03`) | The word "allowance" occurs in 0 scored requests, 0 sample requests and 0 worked plans. Worked plans compute `available_for_test_usd = budget - rollout` (`case_636`: 60; `case_637`: 30; allowance 260). | The allowance is context. It binds only when a request says so. |
| 2025 deliveries, H-6 (`inv_04`) | 47 cases have deliveries older than 180 days (181 to 344 days). In 43 of them every delivery is old. No request has wording about recency. | Excluding old deliveries removes all evidence in 43 cases. Old deliveries are usable; the plan states their age. |
| Minimum evidence (`inv_06`) | 40 cases. No eligible confirmed cell is below N. In 20 cases the "unproven option" is a cell with a pending outcome. | The clause is a guard on pending cells. A typed minimum-count constraint covers it. |
| Multimodal (`inv_05`, `inv_07`) | `case_71`: two ads share one MP4 and differ only in the played window (0.4 to 4.4 s against 31.7 to 35.8 s). The signed handoff text requires one kind of footage. Frames from the two windows show different scenes, and the scene changes inside a 4 s window. Request wording: timestamp or window 118, image detail 74, copy line 46, caption or overlay 7, audio 0. OCR output on a creative had spelling errors. | Window-aware frame sampling is mandatory. The model must see frames. OCR is an aid, never a verifier. Audio transcription is optional. |

## 2. Requirements the candidates are judged against

1. Challenge contract: one plan per request, eight columns, evidence at `as_of`, eligibility, budget, secondary limit, citations, comparisons, creative details.
2. Rulebook: one primary LLM with full autonomy; typed tools; evidence ledger; temporal filter before the agent; multimodal; solver as a tool; construct-then-verify; deterministic boundaries; ScaleDown for intent and tool selection; native structured output; caching, concurrency, retries, checkpoints.
3. Dataset findings: 68 observed edge cases, 18 synthetic scenarios, 12 ambiguities, 21 archetypes (41 bespoke requests), six clause families with no worked sample.
4. Human decisions H-1 to H-7 (section 6).

## 3. Candidate A: Compile-and-Solve pipeline

Idea: the language model is a parser and a writer. Deterministic code decides.

```
request -> [LLM: clause parser] -> typed spec -> [Gateway] -> [Metric engine]
        -> [MILP planner: decides allocation] -> [LLM: creative + comparison notes]
        -> [LLM: rationale writer] -> [Serializer]
```

| Component | Responsibility | Interface |
| --- | --- | --- |
| Clause parser (LLM, 1 call) | Request text and limit text to a fixed constraint schema | `parse(request, limit_rows) -> ConstraintSpec` |
| Evidence gateway | Temporal filter, snapshot and limit resolution | `load(case_id) -> CaseEvidence` |
| Metric engine | All metrics, exact arithmetic | `metrics(CaseEvidence) -> CellTable` |
| Planner (MILP) | Chooses the allocation | `plan(CellTable, ConstraintSpec) -> Allocation` |
| Creative and comparison annotator (LLM + vision, 1 or 2 calls) | Describes media, reviews A/B tests, proposes tests | `annotate(...) -> Notes` |
| Writer (LLM, 1 call) | Rationale and evidence details | `write(...) -> PlanText` |

Execution flow: fixed, 3 to 4 model calls, no loop.
Failure handling: a parse failure falls back to the structured fields only; the planner always returns a legal plan.

Strengths: lowest cost and latency [estimate]; legal by construction; reproducible.
Weaknesses:
- It breaks the rulebook. The solver is the decision maker, not a tool. The model has no investigation loop and no decision autonomy.
- The fixed schema cannot express the 41 bespoke requests or a new clause family. A parse omission silently changes the plan and nothing can notice it.
- Creative compliance decides the allocation in at least 31 tie cases and 30 video-slot cases. A pipeline must hard-wire the hand-off from the vision step to the planner, which is a case-specific rule.
- Fixed stages cannot react to what the evidence shows (for example a contaminated A/B test that changes what to fund).

## 4. Candidate B: Ledgered Autonomous Planner (single agent, typed tools, legality gate)

Idea: one primary model owns reading, investigation and the decision. Deterministic code owns evidence access, arithmetic and legality. The model constructs a plan; code verifies it; the model corrects it.

```
request -> [Gateway: per-case evidence sandbox, as_of filtered] -> dossier
        -> [ScaleDown advisor: intent facets + tool hints (advisory)]
        -> [Primary LLM loop with typed tools: evidence, media, calculators,
            constraint register, solver, test planner, plan check]
        -> submit_plan -> [Legality verifier] -> accept | reject with violations
        -> [Assembler + serializer] -> output row, trace, usage
```

| Component | Responsibility | Interface |
| --- | --- | --- |
| Evidence gateway | Only reader of `dataset/`. Builds an immutable per-case sandbox that contains visible rows only | `build(case_id) -> CaseSandbox` |
| Evidence ledger | Every surfaced row, derived value, media observation and constraint, with provenance | `record(...)`, `resolve(source_id)` |
| Deterministic library | Metrics, projections, statistics, dates, test costs, exact arithmetic | pure functions |
| Tools | Typed, validated access to the above; media inspection; solver; read-only query | JSON-schema tools |
| Constraint register | The model proposes typed semantic constraints with a quote; code checks grounding and dates; accepted constraints are enforced | `register_constraint(...)` |
| Primary agent | Interpretation, investigation strategy, relevance, trade-offs, final decision | tool-calling loop |
| Legality verifier | Hard checks on the submitted plan; precise violations; advisories | `verify(plan) -> Verdict` |
| ScaleDown advisor | Intent facets and suggested tools; prefetch; never a gate | `advise(request) -> Hints` |
| Assembler and serializer | Fills numbers from the ledger, computes `unallocated`, writes the CSV | `assemble(plan) -> row` |

Execution flow: prefetch dossier, loop (bounded steps), submit, verify, correct (bounded), assemble.
Failure handling: typed tool errors go back to the model; bounded retries; budget ladder; checkpoint per case; resume.

Strengths: follows the rulebook; legal by verification; the model can handle bespoke clauses; every number has provenance; leakage is impossible by construction because future rows are not in the sandbox.
Weaknesses: more model turns than A [estimate]; a constraint that the model fails to extract is not enforced (mitigated by a clause-coverage check); behaviour depends on model quality; the loop needs budgets.

## 5. Candidate C: Specialist blackboard (orchestrator and worker agents)

Idea: a planner model splits the request into tasks. Specialist agents work in parallel and write findings to a shared blackboard. A composer writes the plan and a critic reviews it.

```
request -> [Orchestrator LLM] -> tasks
   |-> [Evidence analyst]  \
   |-> [Comparison analyst] > blackboard (typed findings) -> [Allocator agent + solver]
   |-> [Creative analyst (vision)] /                        -> [Composer] -> [Critic LLM] -> [Verifier]
```

| Component | Responsibility |
| --- | --- |
| Orchestrator | Task decomposition, routing, budget per specialist |
| Evidence analyst | Metrics and limits narrative |
| Comparison analyst | A/B validity and test design |
| Creative analyst | Media inspection with a vision model |
| Allocator | Allocation with the solver |
| Composer and critic | Final plan and a second-opinion review |
| Gateway, ledger, verifier | Same deterministic parts as B |

Execution flow: fan-out, join on the blackboard, compose, critique, verify.
Failure handling: a failed specialist is retried or dropped; the composer works with partial findings.

Strengths: parallel specialists; narrow prompts; a different model per task is possible.
Weaknesses:
- It breaks "one primary LLM with full autonomy". The decision is spread over five or six model contexts.
- The decisive facts cross boundaries: the creative finding decides the allocation; the A/B finding decides the creative advice; the allocation decides test affordability. Each hand-off is a summary, and a summary loses provenance and nuance.
- Scored cases are small (median 3 deliveries, 2 ads) [measured]. Parallel specialists give little gain and multiply fixed prompt cost: 3 to 5 times the tokens of B [estimate].
- More components that can disagree; harder to trace one decision; harder to keep deterministic.

A code-writing agent (model writes Python or SQL in a sandbox) was considered as a variant and not kept as a candidate: it gives the weakest provenance and the largest attack surface. Its one real benefit, free-form queries for bespoke requests, is kept in B as a read-only query tool over the already filtered sandbox.

## 6. Human decisions H-1 to H-7: verification and resulting policy

| # | Direction given | Verification | Policy in the design | Residual risk |
| --- | --- | --- | --- | --- |
| H-1 | NULL scope cap is no explicit scope ceiling unless evidence says otherwise | Supported [measured]: cap 0 is the explicit block value; the 18 limit-free NULL scopes sit in plain requests with passing cells; the worked plans treat a missing ad limit as "no limit" (`case_01`, 110 into a cell without an ad limit) | NULL scope cap adds no constraint. Budget, ad limits, shared caps and every other rule still apply | No worked sample has an eligible NULL-cap scope. The reading is an inference. 61 allocations depend on it |
| H-2 | Derive `remaining_capacity` semantics from evidence | Not dollars [measured]: `case_01` allocates $55 where the value is 12. The file table calls the store "ad-specific spend or fulfillment limits"; the 17 zero rows speak of slots that "cannot be transferred" | Unit is fulfilment count. `0` blocks the cell. A positive value requires `floor(allocation x outcomes / spend) <= remaining_capacity` | One positive row only. "Count bound" and "informational" give the same result on every observed row |
| H-3 | Tie-break by evidence strength, secondary headroom, uncertainty, then stable order | Partly contradicted as a first step [measured]: in the 31 identical-metric cases a creative requirement decides, and in `case_61` secondary headroom points to the non-compliant ad | Order: all filters including creative compliance first. Then H-3 as a fallback: larger confirmed base, wider secondary margin (interval-aware), no pending parts, then lower `scope_id`, `ad_id` | The model must do the creative check. The verifier cannot see images |
| H-4 | Enforce the testing allowance when explicitly binding | Never explicitly binding in the observed data [measured] | `available_for_test_usd = budget - rollout` always. A `test_budget_ceiling` constraint exists and is registered only from an explicit quote | None observed |
| H-5 | Accept any legal, supported allocation that achieves the objective | Consistent with C10 and with ties | The verifier checks legality, never one vector. An objective gap against the solver optimum is an advisory that the model must answer | The official scorer may prefer one vector. The solver optimum is always shown to the model |
| H-6 | Allow 2025 deliveries when scope, window, comparability and time rules permit | Supported [measured]: 43 cases have only old deliveries | Usable. Age is in the dossier. Comparability flags (window, event definition) are computed | None observed |
| H-7 | Accuracy and reliability first; then minimum latency, tokens, cost | Owner decision | One agent loop; dossier prefetch; prompt caching; media cache; step and token budgets by tier | Cost per request is an estimate until Phase 3 measures it |

Contradictions and open points to flag:
1. **H-3 against the data**: numeric tie-breaks must not run before creative compliance (above).
2. **H-2**: the count-bound reading cannot be proven from one row.
3. **H-1**: no worked sample confirms it.
4. **Confirmed-primary rule**: all 59 funded cells in the worked plans have a confirmed primary and a confirmed passing secondary. The design treats "confirmed passing secondary" as hard and "confirmed primary with count above zero" as a default policy. The challenge text does not state the second rule in those words.
5. **ScaleDown**: the public documentation names Classify, Toolcall, Extract, Summarize and Compress. "Intent classification" is not a named product; it is built with Classify. No API key is in the environment.
6. **Audio**: no request asks about audio [measured]. The problem statement lists audio as a creative tag. Transcription stays optional.

## 7. Comparison

Scores are 1 (weak) to 5 (strong). All scores are **[estimate]**; nothing here was measured on an implementation.

| Criterion | A: Compile-and-Solve | B: Ledgered Autonomous Planner | C: Specialist blackboard |
| --- | :-: | :-: | :-: |
| Reasoning autonomy (rulebook) | 1 | 5 | 3 |
| Accuracy on the 438 simple cases | 5 | 4 to 5 | 4 |
| Accuracy on bespoke and unseen clause families | 2 | 4 | 3 |
| Evidence completeness and provenance | 4 | 5 | 3 |
| Legality | 5 (by construction) | 5 (by verification) | 4 |
| Leakage safety | 5 | 5 | 5 |
| Multimodal decisions that change funding | 2 | 5 | 3 |
| Reliability and recovery | 5 | 4 | 3 |
| Efficiency (tokens, latency) | 5 | 3 to 4 | 1 to 2 |
| Scalability to 500 requests | 5 | 4 | 3 |
| Implementation complexity (5 = simple) | 4 | 3 | 1 |
| Rulebook compliance | fails (solver decides; no loop) | passes | fails (several deciders) |

## 8. Selection

**Selected: Candidate B, the Ledgered Autonomous Planner.**

Reasons:
1. It is the only candidate that satisfies the rulebook: one primary model decides; solvers are tools; construct-then-verify; no decision tree.
2. It keeps the measured strength of deterministic code where the data showed sensitivity: eligibility (306 allocation changes), limits (108, 70), secondary limit (73), cutoff (33) [measured]. These are enforced by the gateway and the verifier, not by the model.
3. The decisive links between evidence types stay inside one context: creative compliance to allocation (31 + 30 cases), A/B validity to creative credit (96 cases), rollout to test affordability (14 + cases) [measured counts].
4. It handles the 41 bespoke requests and the six unseen clause families through typed constraints proposed by the model, with a clause-coverage check, without a fixed schema per archetype.
5. Scored cases are small, so one context holds the whole case. The cost gap to A is acceptable under H-7 and is bounded by budgets [estimate].

Ideas taken from the other candidates: from A, the exact solver and "numbers come from code"; from C, nothing structural, only the option to run media prefetch in parallel with the first model turn.

The selected architecture is specified in `review_packet.md` (v1, sent to the first reviewer), `review_packet_v2.md` (v2, sent to the second reviewer) and, after both reviews, in `final_architecture.md` (v3).
