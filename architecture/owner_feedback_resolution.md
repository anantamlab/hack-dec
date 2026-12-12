# Owner feedback on architecture v3: assessment and resolution (v3.1)

Author: Fable 5.2 (`claude-fable-5-2`). Date: 2026-12-12. Status: **assessment and plan. Nothing is implemented.**
Input: the owner's review of `final_architecture.md` (v3), nine concerns, decisions OD-1 to OD-8, H-1 and H-2, and a deadline of about 22 hours for the whole project.
Tags: **[measured]** = `investigation/inv_10_owner_feedback.py` or an earlier read-only script. **[doc]** = official challenge document. **[arithmetic]** = computed from stated numbers. **[estimate]** = not measured.

Classes used in this file:
- **Confirmed defect**: v3 text that permits a wrong result or contradicts itself. Evidence is given.
- **Potential risk**: no wrong result on the data, but the design does not exclude one.
- **Engineering preference**: a choice of wording, scope or order with no correctness effect.

## 1. Summary

| # | Concern | Class | Severity | Cost of the fix | Decision |
| --- | --- | --- | --- | --- | --- |
| C1 | Creative compliance | **Confirmed defect** | High | Removes code (one notice less) | `inconclusive` blocks funding. Hard rule |
| C2 | Unrepresented constraints | Potential risk | Medium | Small | Generic linear allocation constraint; mandatory self-check; rate reported |
| C3 | Rationale grounding | **Confirmed defect** (v3 contradicts its principle 5) | Medium | Small | Prose numbers checked against the plan's bound set (hard); subject check later |
| C4 | Allocation precision | Potential risk. No effect on the data [measured] | Low | Trivial | Verifier accepts cents. Whole dollars stay the solver default only |
| C5 | Recovery budget | **Confirmed defect** (specification) | Low | Trivial | One number: reserved turns = 1 + correction rounds |
| C6 | Rollout obligations | **Confirmed defect** (specification) | High if built as written | Trivial | Compare the total, not the vector |
| C7 | Holdout integrity | Engineering preference. v3 already states the limit | Low | None | Rename to validation set; independent evidence from fixtures and probes |
| C8 | Engineering complexity | **Confirmed defect** (plan) | Critical | Reduces work | Staged build: baseline profile first; v3 stays the target |
| C9 | Execution efficiency | **Confirmed defect** (limits) and potential risk (cost) | High | Small | Hard limits per case from the start; measured gate on the 37 samples |

Five of nine concerns hold as defects. Two are potential risks. One is a preference. Concern C7 is correct and was already stated in v3. No concern requires a change of the selected architecture (one primary agent, typed tools, ledger, legality gate). The owner's assumptions that I do not accept in full are stated in section 3.

## 2. Assessment of each concern

### C1. Creative compliance: confirmed defect

- v3: a funded cell under a `PlacementRequirement` with verdict `inconclusive` gives the answered notice `UNVERIFIED_COMPLIANCE`. An answer is the model's decision. Therefore the model can answer and keep the funding.
- Evidence: all 20 scored requests of the placement archetype use mandatory wording ("Placement approval requires the shipped creative to use ...") [measured]. A requirement that is mandatory and not established is unsupported spending [doc: "Leave unsupported spending unallocated"].
- Inconsistency inside v3: S7 rejects a pending secondary (not established), but an unestablished placement requirement can be funded.
- Resolution: the notice is removed. A funded cell under a verified `PlacementRequirement` needs verdict `compliant` with evidence of the correct modality. `non_compliant` and `inconclusive` are hard violations. The model keeps the judgment: it can inspect more (`dense` mode, native crop) and record a new verdict.
- Trade-off: a vision miss can cause a wrong abstention. That error leaves budget unallocated. The opposite error funds an ad that breaks a client rule. The first is the safer error.
- General rule added as principle 9: a mandatory condition on funding must be established. `inconclusive`, `unknown` and `pending` never fund a cell.

### C2. Unrepresented constraints: potential risk

- v3: `binding_unrepresented` records the check that the model applied and flags the case. Code enforces nothing. This is a true statement of the limit (risk R14), not a wrong result. Frequency on the 500 requests is unknown until the baseline run.
- Three low-cost protections:
  1. **Linear allocation constraint.** One generic obligation: a sum of cell allocations with coefficients, an operator (`<=`, `>=`, `=`) and a grounded bound. It states group caps, exclusions, minimum spend, shares and ratios. Most numeric clauses that v3 could not type become enforceable. It also replaces three v3 types (section 4, CR-2).
  2. **Mandatory self-check.** A `binding_unrepresented` unit needs a `J` judgment with verdict `satisfied`, the check in words, and evidence refs. A missing judgment, `violated`, or `unknown` on a clause that restricts funding is a hard violation (principle 9).
  3. **Measured rate.** The run report gives the count per run. A rate above about 3% of cases in the baseline run adds a type during AutoResearch.
- Residual: a non-numeric binding clause is checked only by the model and by the evaluator's rubric.

### C3. Rationale grounding: confirmed defect

- v3 principle 5: "Every number in the output comes from a ledger entry". v3 section 6.4: a prose number that matches no ledger value is only an advisory, and the match is against the whole ledger. The two statements disagree. A number of another ad, another population or a superseded snapshot passes.
- Scope of the damage: the structured fields are safe. Code fills them from `D` entries that are bound to scope, ad, delivery set and snapshot role. The gap is in `rationale`, `finding`, `decision_rule`, `reason` and `detail`.
- Resolution, in two steps:
  1. **Bound-set check (baseline, hard).** Each amount, percentage and decimal number in the prose fields must equal the display value of a member of the plan's bound set: the allocations, `unallocated`, the request fields, and the `E` and `D` entries that the typed fields of this draft reference. Ids, dates and small counts written as words are exempt. A miss is rejected with the number and the nearest bound values.
  2. **Subject check (AutoResearch, answered notice).** When a sentence names exactly one ad, scope or arm and holds a bound number, one bound entry with that value must have that subject. The model corrects or confirms.
- Not taken: prose rendered by code. The model owns the text (review 2, kept).
- Residual: the meaning of a sentence around a correct number (direction, cause). The typed slots (`meets_limit`, `better_on_primary`, `secondary_pass`) carry the checked facts. The evaluator's rubric measures the rest.

### C4. Allocation precision: potential risk, no effect on the data

- The owner is correct: integer worked allocations do not prove that cents are forbidden. v3 already labels whole dollars as policy, but lists the rule under "always hard" (S3), and its sentence "the policy removes no legal plan in the data" is wrong as written. It removes legal plans with cents. It removes no optimum.
- Evidence [measured]: 0 of 537 budgets, 0 of 792 ad limits, 0 of 646 scope caps and 0 of 59 worked allocations carry cents. 27 limit texts hold cent amounts; all are contribution values per order (unit economics), none is a price of a fundable unit.
- With integer budgets, caps and prices, a linear objective has an integer optimum. Cents cannot improve the objective value on this data.
- Resolution: S3 is hard only for: positive amount, at most 2 decimals, sum at most the budget. `policy.allocation_unit_usd = 1` is the solver's search unit. The solver switches to cents when a cap, a price or a budget of the case carries cents. A plan with cents is legal.

### C5. Recovery budget: confirmed defect in the specification

- v3: "at most 3 correction rounds" (section 6.4, `max_correction_rounds = 3`) and "one submit turn and two repair turns are reserved" (`reserved_turns = 3`). Three corrections need one submit and three repairs: four turns. The third round exists only when investigation leaves a turn. The text does not say so.
- Resolution: one source of truth. `max_correction_rounds = 2`. Reserved turns are derived: `1 + max_correction_rounds`. Notice answers go inside the repair submission. More rounds come only from recovery step 1 (resume with the outstanding violations), which gets a new reserved allowance from the same shared case budget.

### C6. Rollout obligations: confirmed defect in the specification

- v3: "Code computes the largest vector ... The submitted vector must reach it". A largest vector exists only when the caps are independent.
- Evidence [measured]: 396 of 500 scored cases have two or more legal passing cells whose caps sum above the budget. In each of them many vectors reach the same maximum total. 14 scored requests hold rollout-duty wording (count only; not a routing rule). A vector comparison would reject legal plans. This breaks H-5.
- Resolution: the check is on a number. Code computes `T*`, the maximum total on the covered cells under every hard rule and every other obligation (exact, with blocks). A plan passes when it is feasible and its total on those cells equals `T*`, or equals the stated amount. The split between equal vectors is the model's choice. The objective decides it (`OBJECTIVE_GAP`). Fixture: two vectors with equal total both pass.

### C7. Holdout integrity: engineering preference; the owner's statement is correct

- v3 section 15 already says: "Phase 1 and Phase 2 analysed all 37 plans, so the held-out part is not pristine". Phase 1 also read the text of the 500 scored requests (taxonomy). No part of the data is untouched.
- Resolution: the word "held-out" is removed. The 37 worked plans are a regression set with a development part and a validation part (split by campaign and near-duplicate family, fixed before any prompt is written). The validation part runs only at gates. Its result is reported as "validation, previously analysed".
- Evidence of generalization comes from sources that the analysis could not fit: hand-written fixtures with expected results written before the prompts, mutation tests, leakage and metamorphic probes, and label-free health numbers of the scored run (acceptance rate, notice rate, `binding_unrepresented` rate, unallocated share).
- The scored requests have no labels. The overfit risk is to the 37 worked plans. The rule "no case-specific rule, no tuning on scored requests" stays.

### C8. Engineering complexity: confirmed defect in the plan

- v3 counts: 20 tools, 17 obligation types, 4 notice types, 6 ledger kinds, 3 completeness mechanisms, 5 media modes, 8 evaluator parts, a 4-step recovery ladder.
- `implementation_dag.md` sizes: 5 nodes "more than one day", 10 nodes "about one day", 7 nodes "under half a day". That is about 15 to 20 working days in sequence [arithmetic on the DAG's own sizes]. The window is 22 hours including two full runs, red teaming and packaging.
- Conclusion: v3 cannot be built complete in the window. A staged build can. The baseline profile (section 5) keeps every legality and grounding guarantee and is sized for about 7 hours with parallel tracks (`implementation_dag.md` section 7) [estimate]. The rest matures by measured steps.
- The simplifications in section 4 remove code, not guarantees.

### C9. Execution efficiency: confirmed defect in the limits; cost is a potential risk

- Latency: the v3 stress bound is 500 × 600 s ÷ 6 = 14 hours [arithmetic]. That alone exceeds the time left for a run. The plan needs two full runs (baseline and final).
- Calls: v3 permits 12 + 6 + 3 = 21 primary turns per attempt, plus the audit and the advisor, and three attempts in the ladder: about 80 model calls in the worst case [arithmetic]. The cost cap default is `0` ("set after measurement"). A run can start without a limit.
- Resolution:
  1. Hard limits from the first run: 8 turns + 3 reserved, no extension; 240 s per case; a token cap per case; concurrency 10 (rate-limit aware). Worst bound: 500 × 240 s ÷ 10 = 3.3 hours [arithmetic]. Target: 2 hours or less.
  2. Fewer turns by design: the dossier holds the whole resolved case (median 3 deliveries [measured]). A simple case needs 3 turns: read and act in parallel; solve and dry run; submit [estimate].
  3. The omission audit reads source texts only, in parallel with turn 1. It adds one small call and no serial latency. It is off in the baseline and enters by ablation.
  4. Media: contact sheets at 768 px; native crops only for decisive claims; an image budget per case that the model sees.
  5. Measured gate: the 37 samples run first. Turns, p50, p95, tokens and cost per case set the limits of the full run. No full run starts before that report.
- Order-of-magnitude cost [estimate, to be replaced by the measurement]: about 50,000 input tokens (most of them cached prefix) and 5,000 output tokens per case; 25 million input and 2.5 million output tokens per full run. The price depends on OD-1.

## 3. Where I do not follow the feedback in full

| Point | My position | Reason |
| --- | --- | --- |
| C4 as a defect | Not a defect on this data | No cap, budget or price carries cents [measured]. The fix is still made because it is trivial and removes an unsourced hard rule |
| C7 as a new finding | Already stated in v3 | Section 15 and DAG node N16. The wording and the use of the set are improved |
| C3, rendering prose by code | Rejected | The model owns the text. A hard bound-set check gives the grounding without code authorship |
| C1, wider reading: any creative doubt blocks | Not taken | Only a verified, mandatory requirement blocks. A creative preference stays the model's trade-off |
| OD-4 with AD-17 | Both kept | A failed case never gets a code-made row. At the deadline the contingency is the earlier complete baseline set, model-authored and re-verified |

## 4. Complexity reductions (no loss of accuracy, autonomy, grounding or legality)

| # | v3 | v3.1 build | What is kept |
| --- | --- | --- | --- |
| CR-1 | 20 tools | 8 tools: `get_evidence` (one typed reader for detail and history), `inspect_media`, `calc`, `register_obligations` (create, amend, withdraw by `supersedes`), `record_judgment`, `solve_allocation` (takes the `ObjectiveSpec`), `plan_test`, `submit_plan` (`dry_run` flag) | Every evidence path, every typed result, every ledger entry. The dossier already holds the resolved case |
| CR-2 | 17 obligation types, each with its own enforcement | 6 enforcement kernels. The 17 names stay as presets for the model. K1 linear allocation constraint (`GroupCap`, `CellExclusion`, `RolloutTarget`, shares, minimum spend). K2 discrete choice (`IndivisibleBlock`, `AtMostOne`, `MaxBlocks`). K3 funding condition on a ledger value (`MinConfirmedOutcomes`, `AdditionalMetricLimit`, `PositiveNetValueRequired`, `BoundedAudit`). K4 compliance verdict (`PlacementRequirement`). K5 output requirement (`Deliverable`, `OutputCondition`, `ReferenceDisposition`). K6 registered parameters for `calc` (`UnitEconomics`, `ProjectionRecipe`, `TestTerms`, `TestBudgetCeiling`) | The same checks. K1 also covers clauses that v3 could not type (C2) |
| CR-3 | Omission audit + semantic reconciliation in code + coverage map | One coverage table keyed by source unit (numbered request sentence, in-force limit text, definition). An audit item attaches to its source unit. An uncovered unit or an unanswered audit item blocks submission. The model adopts or rejects each item in the draft | The blind reading and the block on open items. Removed: the matcher on normalised predicates, the largest source of false disputes and the highest-risk code |
| CR-4 | `K` claim records stored | Computed at verification from the typed draft fields | The binding check per output path |
| CR-5 | 4 notices | 3 in the baseline (`UNSUPPORTED_PRIMARY`, `OBJECTIVE_GAP`, `EVENT_LABEL_DIFFERS`); the subject notice of C3 enters later | `UNVERIFIED_COMPLIANCE` became a hard rule (C1) |
| CR-6 | 4-step recovery ladder | 3 steps: resume with violations; replacement model (OD-3); `failed` and listed | No code-made row. Shared case budget |
| CR-7 | 5 media modes + OCR + scene-change scoring | Baseline: `played_window`, `times`, `crop`, `dense`. OCR and scene-change scoring enter by measurement | Displayed-frame semantics, window binding, native crop before a decisive claim. The delivered windows are short (for example 4.26 s [measured]); `dense` covers them |
| CR-8 | 8 evaluator parts before the first run | Baseline: hard checks, worked-plan comparison, verdict and usage writers. Then: fixtures, mutations, probes, rubric, raw-SQL reconstruction | One verdict per scored case and the usage report exist with the first full run |

Not reduced, because each is essential: sandbox with the cutoff, exact arithmetic, S1 to S7, numbers filled by code, citations bound to claims, checkpoints and resume, usage metering, no code-made row.

## 5. Essential for the baseline, and what matures during AutoResearch

| Component | Baseline (B0) | AutoResearch (measured, in this order) |
| --- | --- | --- |
| Gateway, sandbox, cutoff, snapshot and limit resolution | Full | |
| Exact metrics, `MetricPopulation`, projections, net value, test planner | Full | Wilson interval advisory |
| Ledger `E`, `D`, `M`, `J`, `O` | Full | |
| Obligation kernels K1, K2, K3 (without `BoundedAudit`), K4, K5, K6 | Full | 3. `BoundedAudit` (OD-8; 3 scored requests) |
| Verifier S1 to S7, kernels, compliance (C1), citations, bound-set prose check (C3), inventory dispositions, output contract, `UNSUPPORTED_PRIMARY` (OD-6) | Full | 2. `RolloutTarget` total check (C6) and `OBJECTIVE_GAP`; 4. subject check (C3) |
| Solver (CP-SAT over K1 and K2, exact re-score) | Tool for the model | Proved-optimum notice |
| Completeness | Coverage table, single reader | 1. Blind omission audit (ablation: catches, false items, cost) |
| Media | Four modes, contact sheets, crops | 5. Scene-change scoring, OCR aid |
| LLM interface | Unified types; the adapter for the owner's model (OD-1); usage meter; response cache; `probe` | Second adapter and replacement model (OD-3) |
| ScaleDown advisor (OD-2, OD-5) | On by default when the key exists; hints only; fails open | 6. Ablation on and off |
| Orchestrator | Pool, checkpoints, resume, hard limits, traces | Recovery rehearsal |
| Evaluator | Hard checks, worked-plan comparison, `evaluation.md`, `usage_report.md` | 7. Fixtures for the six unseen families, mutations, probes, rubric |

Acceptance rule for each AutoResearch step: legality stays at 100% on the regression set and the fixtures; the target number of that step improves; cost and p95 stay inside the limits. A step that fails is switched off and recorded. Nothing is tuned on a scored request.

## 6. Is it implementable in the window?

- v3 complete: **no** (C8).
- v3.1 baseline plus a measured subset of the remaining components: **yes, with three conditions.**
  1. The primary model and its key exist no later than 4 hours after the start (OD-1). The build starts on a recorded mock exchange before that.
  2. The baseline full run starts no later than 9 hours after the start.
  3. The freeze holds: after hour 17.5 only recorded bug fixes.
- The time plan, the tracks, the gates and the cut lines are in `implementation_dag.md` section 7.

## 7. Owner decisions recorded

| # | Decision | Effect on the design |
| --- | --- | --- |
| OD-1 | Model and provider stay configurable through the unified interface; the model name comes later | No change. `probe` must pass on the named model before the 37-sample run |
| OD-2 | ScaleDown credentials in environment variables | No change (`advisor.api_key_env`) |
| OD-3 | A configurable replacement model with the same capability requirements | `[replacement]` gets the same fields as `[primary]` and must pass `probe` |
| OD-4 | A complete verified baseline early, kept as the submission contingency | Stage B0 and its frozen set (DAG section 7) |
| OD-5 | Advisor on by default; its contribution measured by ablation | No change; AutoResearch step 6 |
| OD-6 | Weak primary evidence funds only through relevant qualifying evidence or a permitted, grounded forecast | Confirms the `FundingBasis` rule of section 6.4. No change |
| OD-7 | Keep the complete transcript; inspect the unexpected commit; no destructive Git operation | Inspection result in `decision_log.md` section 7. Nothing rewritten |
| OD-8 | Approved. Pending observation and mathematical proof stay separate | Confirms section 6.6: the observed value stays `null` and `pending`; the proof is in separate fields |
| H-1 | Approved as a configurable inference | No change (`policy.null_scope_cap`) |
| H-2 | Positive `remaining_capacity` is not a monetary cap without evidence | Confirms S6 and the sensitivity output. No change |

## 8. Remaining risks after v3.1

| # | Risk | State |
| --- | --- | --- |
| R17 | The window: any slip of the baseline removes AutoResearch time first, then the final run | Cut lines in DAG section 7; the baseline set is the contingency |
| R18 | A correct number in a wrong sentence (C3 residual) | Typed slots carry the checked facts; rubric measures the rest |
| R14 | A non-numeric binding clause is not enforced by code (C2 residual) | Mandatory self-check; rate reported |
| R3 | A vision error on a decisive creative check; with C1 the error direction is abstention | Dense mode and crop before a verdict |
| R4 | Unknown scorer | Unchanged |
| R7 | Cost and latency are estimates until the 37-sample measurement | Gate before each full run |
