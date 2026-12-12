Reviewer: `opencode/gpt-6.3-astra` · [Independent review](/C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26/architecture/independent_review_astra63_raw.md)

## Verdict

Revise v2 before implementation. Keep the single planner, cutoff gateway, exact calculations and advisory solver. S7 confuses settlement with proof of compliance, and the verifier can accept a plan that omits a required rollout or comparison. The media cache can also attach observations to the wrong asset. Fix these contracts before spending turns on a second reading of every sentence.

## Claims checked

Line references use the [packet](/C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26/architecture/review_packet_v2.md), [statement](/C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26/problem_statement.md), [JSON guide](/C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26/dataset/output_json.md) and [submission rules](/C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26/SUBMISSION.md). I used [dataset](/C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26/dataset/) CSVs, briefs and read-only, immutable SQLite connections.

| Claim | Result | How |
|---|---|---|
| 500 requests, 30 campaigns, $120–215; objectives 418/52/30 and operators 490/10 | verified | Grouped request fields. |
| Median/max deliveries 3/6 and ads 2/4 | verified | Joined scored scopes to deliveries; counted distinct ads per case. |
| 54 future outcome-table rows, 11 future secondary rows; 184 later-effective limits, 68 already announced | verified | Compared publication and effective dates separately with each case cutoff. |
| 80 eligible scored scopes with NULL cap, 20 with zero; no eligible sample NULL | verified | Grouped scopes by case set and cap. |
| Capacity 0 coincides with $0 in 17 rows; one 12 beside $55. All 30 allowances are $220–420 | verified | Grouped limits and read “Up to USD … of the total” in briefs. |
| 10 multi-delivery cells, 20 deliveries with multiple secondary metrics, 14 multi-delivery arms | verified | Grouped full tables by cell, delivery and `(comparison_id, arm_id)`. Only two distinct arm labels across 98 comparisons. |
| All 59 funded sample cells have eligible scopes, whole dollars, positive confirmed outcomes and confirmed passing secondaries | verified | Matched all 37 worked plans to metric objects and latest visible qualifying and secondary rows. Each funded cell had one delivery. |
| Worked test balance equals unallocated rollout budget | verified | Both priced proposals, samples 636/637. Both have a request `decision_deadline`; neither emits `fits_deadline`. |
| Whole dollars and universal settlement are explicit published requirements | refuted | Statement 75–88 and guide 5–25 specify USD and evidence of a pass. Neither mandates these two policies. |
| S7 covers all requested secondary checks | refuted | Requests 642/643 specify worst-case authorization. Visible reports `secondary-report_2494` and `_2497` have NULL numerator and fixed denominator 100. |
| Window bounds identify the media for observation reuse | refuted | Merged intervals per delivery and joined ads. Five distinct unions each map to two media paths, including 0–4,260 ms. I did not compare file bytes. |
| Greedy 37/37, validity of all 752 citations, sensitivity counts including 61 and 41, archetype labels, live API behavior | not checked | Counted 752 references only. Did not reproduce the simulations, full semantic labeling or provider tests. |

## Findings

1. **critical — S7 blocks a client-defined proof (packet 320, 358).** Requests 642/643 give adjudicated counts, unresolved cases, a fixed denominator and maximum increments. They require bounds and tolerance today. Both also have another Spanish delivery with a different denominator. Language alone cannot identify the audit. A Wilson interval does not bound the unresolved events. **Change:** bind a `BoundedAudit` to the exact report, request spans and cohort. Code validates the cohort identity and totals. For an upper limit `L%`, compare `100 × (known + maximum additional)` with `L × denominator`. Compute both endpoints and integer tolerance, distinguishing already over limit from zero slack. Keep the observed value null and pending. Report the authorization proof separately. Require settlement by default, or a verified request-authorized proof under the same limit. Never substitute a forecast or later report.

2. **critical — The gate checks ceilings but misses positive duties (280–307, 338, 425).** Request 91 says to fund approved mature placements up to applicable caps before assessing a separate test. `Deliverable` can require a proposal but cannot ensure rollout priority. An empty plan can manufacture apparent test affordability. A generic headroom advisory also misses jointly binding caps and indivisible blocks. **Change:** support a scoped rollout target, priority and feasible-shortfall condition when the text warrants them. Code checks the submitted vector against the verified target or a demonstrated constraint conflict. The model selects among valid vectors. Separate “only if” from “if”: a necessary condition alone does not compel a test. Flag an unrepresentable binding clause for resolution instead of mapping it to context.

3. **critical — Cached observations lack source identity (384, 395, 433).** Equal windows occur on distinct paths. Even identical footage can have different handoffs. A correct final response key cannot repair a wrong upstream observation. Advisor arguments can also contain IDs absent from a request-text key. **Change:** cache pixels by content and actual frame transform. Cache descriptions only against exact visual inputs, prompt and model; bind them anew to authorized delivery, asset, window and current requirement. Never reuse compliance across contexts. Key advisor replies by the full submitted payload and revalidate IDs. Test cold, warm and reversed case order.

4. **major — The evidence chain has missing links (218–256, 327–329, 494–524).** `K5` has no creation path in the tool list or draft. Neither do definition decisions or compliance verdicts have a clear submission interface. `D` accepts only E/D parents, yet calculations depend on versioned obligations and draft allocations. A real, surfaced, superseded report can match every listed identity field. **Change:** derive claim IDs from typed draft fields and output paths. Record source field, snapshot role, population, active obligation versions and allocation digest. Invalidate dependent calculations after changes. Permit historical versions only for explicitly historical claims. Track what actually reached each model after truncation, separately from what the gateway fetched.

5. **major — Retrieval completeness depends on voluntary disclosure (201–212, 304–308, 328).** Requiring both arms *if submitted* does not detect an omitted completed comparison. Statement 30–32 requires use of completed comparisons and checks both languages. Matching event names also cannot establish peer audience comparability; different labels alone need not imply different goals. **Change:** derive a visible inventory of comparisons, arm deliveries, decision cells, definitions and named references. Require a disposition for each, including exclusions. Check scope, audience dimensions, recorded windows and language evidence. Let the model justify semantic equivalence or confounding. Do not infer causal credit from the design label alone.

6. **major — “Exact optimum” lacks a defined objective (254, 276, 336, 348).** Minimizing blended cost per outcome can favor spending very little on one cheap option. Maximizing outcomes within budget can favor additional spend. A proof for one says nothing about the other. A projected count can also differ from a historical count. **Change:** bind the request objective, decision unit, permitted denominator, forecast recipe, spend priority and rounding order to one versioned specification. Let the model explain ambiguous choices. Code checks explicit terms, uses decimal-source ratios, floors at the specified level and independently scores the returned vector. Compare with exhaustive enumeration on small fixtures. Report a gap only for the identical specification and a proven optimum.

7. **major — Grounding and status rules are incomplete (226–233, 302, 352, 588).** A valid quote can swap the two ad prices in request 36. Test terms can say “January 28”, “two days” and “day zero”. A parser default year or a duplicate fee from repeated handoffs changes feasibility. Incompatible-only populations and pending plus partial inputs lack clear precedence. **Change:** check subject–value pairs within clauses, retain original offsets and validate units, date anchors and fee identity. Define `ceil(required per arm / daily per arm)` for parallel arms with equal terms. Check recipient supply separately. Distinguish unknown timing from proven lateness. Keep measured counts, coverage flags and derived metric status separate. Zero outcomes can be confirmed while cost per outcome is unavailable.

8. **major — The creative gate can reject valid text or admit weak vision (291–292, 375–383).** Copy-only proof needs an exact field span, not a video observation. A sampled frame cannot prove a cue was absent throughout a window. A frame may start before the window yet remain visible inside it. **Change:** admit modality-specific evidence. Require the displayed interval to intersect the played interval and cite a time inside that intersection. Check neighboring frames and crop receipts for decisive visual claims. Increase sampling for brief overlays or negative claims. Allow an inconclusive verdict. Keep audio optional, but disallow unsupported claims about speech or unchanged sound.

9. **major — Recovery can consume the submission reserve (401–425, 435–468).** The blind reader has no failure policy. A last `check_plan` cannot submit. SDK and outer retries, fresh attempts and resume lack one shared spend ceiling. Any ledger append can trigger `STALE_DRAFT`, including an unrelated read. **Change:** persist remaining calls, tokens, money and deadline across attempts. Use one retry counter, checkpoint after material changes, and recheck only changed dependencies. Reserve a submit turn and bounded repairs. On reader failure retry once, then use a preapproved primary source audit with the same substantive checks. Record reduced review coverage.

10. **major — The unified model interface lacks an acceptance contract (160, 423, 449–456).** Separate capability probes can pass while a combined image, tool and structured answer fails. **Change:** use one provider-neutral interface for evidence blocks, typed calls, proposals, refusals, truncation and usage. Test each adapter on the same complete exchange. The model chooses the investigation, interprets clauses, judges relevance and makes the final decision. Code validates arguments, computes results and enforces verified constraints. A solver runs as an agent-callable tool. Its preference cannot veto a legal plan.

11. **minor — Arbitrary `SELECT` promises more than needed (211, 256).** A read-only aggregate can multiply spend through joins. A list of contributing IDs does not reveal multiplicity. **Change:** start with bounded row selection, typed grouping and ledger calculations. Add broader queries only after a documented retrieval miss. Keep exploratory aggregates out of decision facts until reconstructed.

## Answers to Q1 to Q9

### Q1. Which mechanisms earn their cost?

| Mechanism | Decision and cost of simplifying |
|---|---|
| Atomic obligations and spans | Keep hard clauses. Batch registration. Use field pointers for structured inputs and clause spans for simple terms. Keep parameter spans for mixed subjects, dates, conditions and units. Coarser spans risk swapped values. |
| Blind reading and reconciliation | Pilot a second omission audit against a single-reader baseline. Batch differences into one response. Removing it can miss a silent omission; keeping it can create false disputes and timeouts. |
| Coverage map | Merge with the source inventory and obligation links. Drop repeated prose for context. Risk: a compound sentence loses its second duty. Test split clauses explicitly. |
| Claim records and populations | Keep both, generated by code where possible. Compress singleton populations to pointers. Removing membership loses missing deliveries and permits wrong-arm attribution. |
| Notices and advisories | Keep a blocking evidence answer for weak funding. Make staleness an automatic recheck. Group optional warnings without mandatory replies. Risk: the model may overlook headroom; measure avoidable shortfalls. |

### Q2. Primary versus secondary

Keep the primary **answered notice**, with enforceable evidence requirements. Statement 7 and 44 require support and qualifying outcomes for funding a change. A typed assertion alone is insufficient. Require relevant qualifying evidence or a permitted, reproducible forecast, its assumptions and a reversal condition. Reject a basis consisting only of clicks, a funnel count or a pending value treated as zero. Explicit minimums remain hard. All 59 funded examples support caution, but **all 270 sample primary objects are confirmed**. They do not test the pending-primary exception. Keep secondary compliance hard with finding 1's distinction.

### Q3. Independence and reconciliation

A fresh context removes anchoring on the first answer, not shared blind spots. First change the task: ask the reader to find prohibitions, exceptions, missing outputs and facts that would reverse authorization. Compare same-model, different-model and ScaleDown Extract candidates on identical held-out clauses. Measure additional true catches, joint misses, false disputes, accepted-plan errors and cost. Extract has no demonstrated advantage here. Keep the primary as adjudicator.

Overlap can merge opposite conditions or two dated versions. It can split equivalent paraphrases or one rule expressed across fields. Match normalized subject sets, predicate polarity, operator, units, effective interval, condition and consequence. Allow one-to-many matches. Use spans as evidence, not identity.

### Q4. Deadline policy

Withhold an incomplete **submission**. Submission rules 35–42 forbid filling missing results and require exact coverage. The owner should authorize a replacement model, budget and cutoff before launch. Finish a full valid run early and retain its CSV, traces and reports together. Retry failed cases within the same run through the API. A model may submit a supported no-spend decision only when the request permits it. If a later run fails, the owner can submit the earlier complete bundle. With no complete run, report failure and keep partial output diagnostic only.

### Q5. Where can the row still be wrong?

| Failure | Check before release |
|---|---|
| Correct number, wrong cell, arm, audit or historical period | Match the exact metric role and current population to the output path. Key arms by comparison plus arm. Recompute membership from visible assignments. |
| Correct numbers, inverted “cheaper”, “passed” or “isolated” | Render factual clauses from typed comparisons and result slots. Check direction and pass flags in code. Review causal language against design and actual creative differences. |
| Missing rejected option, pooled delivery IDs or evidence detail | Reconcile decision-relevant inventory with reported cells, both arms and cited sources. Guide 17 and 69–71 extend beyond funded cells. |
| Wrong key, null, list or test fields | Validate the assembled external row after CSV round-trip. Require `case_id` despite its omission from §14.4's table, nested `scope.scope_id`, metric fields, string lists and status-specific keys. Permit null base ad for new ideas. |
| Stale price, invented deadline or numeric prose | Recompute on final allocations. Bind a result deadline separately from the decision date. Use checked value slots in findings, references, details and rationale. Preserve literal copy and identifiers. |

The model proposes allocation amounts. Code validates and records them as decisions before rendering. They are not historical facts. Accept legal decisions unchanged. For a violation, return the field, rule, evidence, expected bound and observed value. Let the model correct the draft. Never silently rewrite its claims or allocation.

### Q6. Steps and cost

Estimated serial primary turns: comparison 1, segment lookup 1, two surveys 2, decisive follow-ups 2, four obligation calls 4, reconciliation 1, solver 1, test 1, submission 1. That is **14**, before disputes, preview or repairs. One dispute, one preview and three repairs bring it to **19**. Add one blind call and two advisor calls if facets batch. Count extension requests and retries separately. Twelve is tight; eighteen is not a reliable ceiling for this path.

Batch independent reads, return windows with comparison evidence, batch obligations and disputes, and validate test feasibility during draft preview. Aim for 6–9 primary turns before repairs. Measure turns separately from tool invocations. At six workers, 500 cases using 600 seconds each take about 14 hours before evaluation. This is a stress scenario, not a forecast. Measure p50/p95, failed attempts, image tokens, cost per accepted case and full-run cost per request.

### Q7. Evaluator independence

Shared cutoff, join, snapshot or arithmetic errors can self-validate. Fixtures do not reveal an omitted scored clause, a wrong but plausible cohort, missed negative evidence, unnecessary abstention or a grader trusting a false observation. A stable plan can hide leaked inputs.

Independently reconstruct key IDs and totals from raw rows on a stratified audit. Compare model-visible payloads with future rows removed. Review raw frames and request text, not just observations. Mutate one arm, deadline, negation, report version or asset at a time. Require rejection of critical mutations and acceptance of legal alternatives. Split samples by campaign and near-duplicate family. Prior analysis of all 37 limits claims of a pristine holdout. Report per-case mechanical, semantic and unverified findings separately.

### Q8. Other decisions and precedence

H-1/S4 is a reasonable owner default, not proof. H-2/S6 remains unidentified because zero capacity coincides with zero spend permission. Do not convert 12 to dollars. H-3 belongs after compliance. H-4 is nonbinding numerically here if the entire stated allowance remains. H-5 requires objective achievement, not mere legality. H-6 permits comparable older evidence. H-7 needs measurements.

Keep S1/S2/S5 for supported client placements. Label S1's visible-delivery requirement and S3's whole-dollar unit as implementation policies. Apply S7 as above. Resolve versions within a family before intersecting independent caps. Equal-date conflicting facts need a contested status, not a higher-ID truth rule. A lower cap cannot resize a signed block. A verified future test date is a planning input, not future historical evidence.

Use case IDs only as evidence in this review. Never route by case, keyword or regex. If evidence is missing or contested, let the model investigate and construct alternatives. Keep unsupported quantities unknown. If no valid plan survives the correction budget, record a resumable failure. Do not convert exhaustion into a spending decision.

### Q9. Only three changes

1. Specify authorization proofs, required rollout priorities and objective semantics together.
2. Bind every emitted claim to current source, population, asset and decision versions through final serialization.
3. Batch the primary loop and prove completion under a shared budget with independent failure and omission tests.

## Recommended changes, prioritised

**Before implementation:** Freeze those three contracts. Write acceptance examples for a bounded pending audit, mandatory rollout before a priced test, swapped contribution terms and equal windows on different assets.

**Before the scored run:** Require zero observed critical errors on those fixtures, correct rejection of stale plans, complete CSV round-trip coverage and a timed recovery rehearsal. Compare the lean planner with added reading and advisor hints separately.

**Optional:** Expand query access, audio or reader diversity only where measured misses justify the cost.

## What I did not review or could not verify

I reviewed the packet and permitted evidence only. I did not inspect other design material, run an agent, judge pixels or audio, or verify provider capabilities and prices. The hidden scorer, semantic recall and deadline margin remain unknown.
