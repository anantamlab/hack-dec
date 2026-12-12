**Model** `gpt-6.2-astra` · [Saved review](C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26/architecture/independent_review_astra_raw.md)

## 1. Verdict

Keep the per-request evidence ledger, the cutoff before retrieval, and the model-owned plan with deterministic verification. Revise the design before implementation. Its verifier can accept a plan that omits an explicit limit and reject a supported plan under an inferred funding rule. Its evaluator can repeat both errors. The first priority is to connect each binding clause, derived value, and material claim to evidence that establishes its meaning.

## 2. Claims checked

| Claim | Result | How |
|---|---|---|
| There are 500 scored requests, 37 worked plans, 221 ads, 2,155 deliveries, and 98 comparisons. | Verified | Counted CSV records, database rows, and distinct comparison IDs. All delivery-to-ad, delivery-to-scope, and report-to-delivery keys checked resolved. |
| The scored objectives split 418/52/30. The secondary operators split 490/10. | Verified | Grouped scored request fields. Budgets range from $120 to $215. |
| Cutoff filtering matters for performance and limits. | Verified | Counted 54 future outcome rows and 11 future secondary rows for scored client deliveries. Of 184 future-effective limit rows, 116 also had future publication dates. |
| All 59 funded sample cells had positive confirmed outcomes and passing confirmed secondary metrics. | Verified | Joined allocations to eligible scopes and worked metrics. Checked the latest visible qualifying outcome counts against the request event. |
| All 752 worked citations resolve and are timely. | Verified with a qualification | All IDs resolved. No checked publication or delivery date exceeded the cutoff. Scopes and catalog ads have no publication field to test. |
| All 37 allocations follow the stated greedy rule. The reported sensitivity counts quantify the effect of common errors. | Not checked | I checked funded support. I did not reproduce the allocation policy or its counterfactuals. |
| The 57 named reference extracts split into 40 ineligible same-case deliveries and 17 peer deliveries. | Verified | Resolved each named delivery to its scope. Also found ten scored cells with multiple deliveries and 14 scored comparison arms with multiple deliveries. |
| Forty requests specify minimum evidence. Draft questions can coexist with rollout instructions. | Verified | Forty scored questions contain the unproven-option threshold. All 34 with the phrase “draft creative question” say the test awaits approval. |
| A positive capacity establishes a projected-outcome ceiling. | Not checked as a business rule | The sole positive record has capacity 12 and a $55 spend limit. The worked allocation is $55. It cannot distinguish the proposed rule from an informational count. |
| The decoder can supply a recorded frame at any exact requested millisecond. | Refuted as a general claim | One supplied MP4 starts with frames at 0, 33.333, and 66.667 ms. A seek to 20 ms can identify the displayed frame. Its recorded start time is 0 ms. |
| ScaleDown behavior, estimated turn counts, and scorer acceptance of alternative optima are established. | Not checked | The packet identifies these as assumptions. I did not call a provider, run an agent, or access the scorer. |

## 3. Findings

1. **Critical — A complete coverage map can conceal an omitted binding clause.** The routing audit requires both a first-attempt floor and zero live-mode misroutes. The records use separate metrics and review windows. A model can register the floor, label the other sentence as context, and pass verification. A quote can also contain two dates and two amounts. Finding each token does not establish the correct pair. Require source spans for each obligation, its operands, scope, conditions, and effective version. Before submission, give the same primary model a fresh reading of the original sources to identify omissions. Code should check the resulting agreements and unresolved disputes. See Q1.

2. **Critical — The hard gate asserts two business rules that the evidence cannot establish.** P-EVID makes a positive historical outcome a universal funding requirement. The capacity rule assumes a unit, a forecast, and a rounding direction. The positive-capacity sample had eight qualifying outcomes on $72 of spend. At $55, the proposed formula gives six whole outcomes, well below 12. All 17 zero-capacity records also have a zero-dollar cap. Neither observation tests an independent capacity boundary. Enforce explicit support and fulfillment requirements. Give the model the observed count, missing evidence, and a capacity sensitivity calculation when units are uncertain.

3. **Major — A visible citation can support the wrong claim.** A surfaced row can describe another arm, event, window, or ad. SQL aggregates can also hide which inputs were used. Bind each material claim to its role, scope, ad, delivery set, event or metric, cutoff, and ledger inputs. Expand calculated values into their source IDs for export. Bind media observations to the catalog record and the delivery evidence for the played window. Require compatible provenance for factual claims. Let the model judge relevance and causal interpretation. For a completed test, require both arms, both metric results and statuses, and supporting counts where the contract requests them. Recorded arm IDs alone establish none of these.

4. **Major — Pooling and status rules need a defined input population.** Fourteen scored comparison arms span deliveries. Joining raw snapshots or two secondary metrics can multiply spend. Dropping an unsettled delivery can turn a partial result into a confirmed pass. Resolve each series first. Join spend once per delivery. Track expected, included, missing, pending, and incompatible inputs for each metric. Use the matching event, stage, definition, and review window. Let the model interpret free-text compatibility and partial-export notices. Code should propagate the accepted interpretation and calculate the result. Preserve a measured zero numerator, an undefined rate, and a pending count as distinct facts.

5. **Major — The solver can certify the wrong objective.** Minimizing a historical cost-per-outcome ratio does not specify how much budget to deploy. An optimum under an omitted shared cap is infeasible under the request. Have the model choose the objective, decision unit, forecast basis, and any secondary preferences from the request. Code should expose the exact objective expression, constraints, feasible allocation, and solver status. Report an optimum only when proved. Use exact decimal inputs, integer dollars, and explicit floor operations. Treat historical outcomes, projected outcomes, and contribution after incentives as separate quantities. The model selects the final legal plan.

6. **Major — The cutoff must apply beyond report queries.** The gateway is a sound starting point. Apply it to delivery dates, peer joins, comparison membership, segment reports, prefetched results, and restored tool responses. The scoped database must permit reads only from approved case views. Mark undated catalog and brief facts as such. Make dossier entries count as surfaced evidence. A request hash alone cannot identify a cached model response. Include the evidence digest, cutoff, ordered conversation, tool and prompt versions, model settings, and media inputs. Otherwise a revised report or a different investigation can replay a stale decision.

7. **Major — Failure recovery and evaluation can hide decision errors.** The degraded row makes a financial decision in code. A draft that passed an earlier check can also violate a later constraint. Revalidate the exact model-authored row against the final evidence and constraint versions. Keep incomplete cases resumable. The evaluator's solver shares the registered constraints, so it cannot detect a clause absent from that register. Add independently specified expected obligations and results for small synthetic fixtures. Include wrong-source attribution, a future correction, a compound clause, a missing audit, and a stale checkpoint. Retain worked examples for regression. Evaluate semantic claims separately from mechanical checks.

8. **Minor — The proposed cost controls have no measured accuracy baseline.** A ScaleDown hint can change the investigation through its step limit. A contact sheet can hide small overlay text. A fallback adapter can also lose image or structured-output support. Measure valid-plan rate, clause recall, media-claim accuracy, calls, retries, image usage, total cost, and latency on worked and synthetic cases. Verify each adapter with a real image, a tool call, and a structured final response. Bill failed attempts and advisor calls to the run that produced the output.

## 4. Answers to Q1 to Q8

**Q1. Clause extraction is insufficient.** Cover atomic obligations across the request, applicable brief passages, current limit text, and definitions used in the decision. Keep parent spans so splitting a sentence preserves “only if,” exceptions, and cross-references. Record actor, covered options, metric, operator, units, value, effective dates, and consequence. Link each parameter to its supporting span or ledger value. An identifier existing somewhere in the case is insufficient. Link deliverables to actual output fields. On a second reading, have the same model reconstruct obligations before seeing its first map, then reconcile disagreements. This adds one text pass and reduces omission risk. It cannot prove semantic completeness. Keep revisions append-only. Permit withdrawal with evidence of supersession, duplication, or corrected interpretation. Recheck all dependent claims and allocations.

**Q2. Remove P-EVID from structural legality.** The 59 funded examples establish a pattern. The official task asks for evidence-supported spending, and requests can specify their own evidentiary thresholds. Code should compute the count, status, and any undefined cost per outcome. It should reject a false numeric claim, a failed required secondary check, or a breached explicit threshold. The model should explain the evidence for funding or abstaining whenever primary support is weak. Test this distinction with a synthetic case where the request explicitly permits a forecast.

**Q3. Promote checks only when the contradiction is decidable.** Reject a claim about a delivered scene if its cited interval lies outside that delivery's played window. An edit proposal can cite a later scene in the original asset if it labels that use. Reject a benchmark that claims matching windows when recorded windows differ. Keep the source available for creative ideas. Reject incorrect structured numbers, wrong arm membership, and feasibility fields inconsistent with the final allocation. Keep unmatched prose numbers advisory because a proposed price or decision threshold may be new. Keep solver gaps, unused headroom, and interval crossings advisory unless an explicit instruction makes the condition binding. Demote P-EVID and unsupported capacity formulas. Keep budget, explicit eligibility and caps, verified semantic limits, and exact secondary comparisons hard.

**Q4. Keep ScaleDown advisory and give the primary model control of tool execution.** Classification facets and a proposed tool with arguments satisfy the intended division of work if the service supports them. Show the suggestion to the primary model, which can accept it, change it, or choose another tool. Speculative prefetch is reasonable only for a cheap scoped read that cannot alter state, expose extra evidence, or consume the model's investigation allowance. Do not let a low-complexity classification prevent a needed inspection. Use a common starting allowance with a bounded model-requested extension. Verify both endpoints, response schemas, failure behavior, and costs with a small integration test. Evaluate whether suggestions improve retrieval enough to justify two calls per request.

**Q5. The six families need distinct acceptance checks.**

| Family | Likely failure | What v1 catches and what to add |
|---|---|---|
| Minimum evidence | Apply the threshold to every option, count a funnel stage, or treat a pending count as zero. | The register checks a supplied threshold. Require the covered option, qualifying event, settled status, and applicable count. Test values below, equal to, and above the threshold. |
| Reference extract | Omit an ineligible reference, fund it, or import peer results despite a different audience. | Eligibility guards rollout. Require a disposition for the named delivery and evidence for goal, audience, and window comparability before using its performance. |
| Shared cap | Select the older amount, omit one member, or enforce the group amount separately on each ad. | The solver enforces a correct registration. Bind membership, effective version, currency, scope, and aggregate basis. Test the exact boundary and one dollar above it across two members. |
| Block projection | Use pooled spend, choose a superseded quote, round early, or optimize unit cost when the request asks for whole outcomes. | Block size and count checks cover purchase legality. Bind the signed price and qualifying count to the specified delivery. Check the floor, objective, and settled historical secondary independently. |
| Audited floor | Use eventual success for a first attempt, reverse the inequality, or let the first audit mask missing misroute evidence. | An additional metric limit can represent part of the rule. Require separate named audits with their own denominators, windows, status, and pass results. Equality passes an inclusive floor. |
| Draft creative question | Treat a pending test as approval, an observed result, or a reason to reserve rollout dollars. | Proposed status and a null comparison ID check the output shape. Track approval, timing, held-fixed elements, and the switch rule. Verify test cost separately from today's allocations. |

**Q6. One primary vision model is appropriate. One uniform sample per second is insufficient for brief visual events.** Start with the first and last displayed frames inside each played interval and scene-change candidates. Preserve source presentation times and playback bounds. Handle frame intervals that overlap a window boundary. On a decisive visual claim, inspect neighboring frames and a native-resolution crop. Inspect relevant carousel panels individually. Use OCR to locate text, then verify it against the pixels. Inspect audio when a claim depends on speech or sound. If inspection fails, report the unsupported detail as unresolved. Scene detection adds local decoding. Targeted crops and a second look add image tokens only for material claims. Cache frames by asset and presentation time, and observations by delivery window and model version.

**Q7. A code-made degraded row is unacceptable as a scored decision.** Preserve the most recent model-submitted candidate and the last accepted model-authored plan separately. Reuse an accepted plan only after final verification against current inputs. Otherwise resume the same primary model with its evidence, outstanding violations, and a reserved correction allowance. An explicitly configured replacement can take ownership of a fresh attempt with the same contract and recorded identity. If no legal model decision exists, record a failed case, retry that case, and withhold the complete submission. The model can still submit a supported zero-allocation plan.

**Q8. Keep the owner's directions and narrow the claims made for them.**

| Direction | Assessment |
|---|---|
| H-1 | Keep NULL as no explicit scope ceiling. Eighty eligible scored scopes have NULL caps and twenty have explicit zero caps. Other applicable ceilings still bind. |
| H-2 | Keep fulfillment enforcement when evidence establishes the unit and rule. The one positive sample provides no evidence for choosing floor over an unfloored expectation. |
| H-3 | Evidence strength, headroom, and uncertainty are model-visible tie factors. Resolve placement compliance first. Stable ordering is appropriate only for otherwise equivalent choices. |
| H-4 | All 30 briefs say “Up to USD … of the total.” The allowance ranges from $220 to $420. Every scored request budget is at most $215. Track allowance applicability and any known balance separately. Compute the reported available test budget from the final rollout. For priced tests, also verify per-arm capacity, delivery days, and review days when specified. |
| H-5 | Accept equivalent legal decisions that meet the request. The hidden scorer's treatment of equivalent plans is unknown. A solver gap alone cannot establish a scoring failure. |
| H-6 | Forty-three scored cases have only client deliveries older than 180 days. Age alone supplies no fixed expiry rule. Check scope, event definition, window, and cutoff. |
| H-7 | Keep accuracy first. The packet's four-to-eight-turn estimate and provider latency figures do not establish end-to-end cost or accuracy. Measure both before fixing budgets. |

## 5. Recommended changes, prioritised

**Before implementation**

1. Specify atomic obligations, source bindings, reconciliation, withdrawal, and final revalidation. Remove inferred hard funding rules.
2. Define metric populations, mixed statuses, exact projection formulas, calendar conventions, and citation roles. Use the same contracts for tools and serialization.
3. Specify the cutoff and cache keys for every retrieval path. Keep the model in control of tool selection and the final row.
4. Build independent synthetic checks for the six clause families. Include a boundary failure, a wrong-source claim, and a legal alternative in the review set.

**Optional after measurement**

1. Enable speculative prefetch where it improves latency without reducing retrieval accuracy.
2. Tune scene-change thresholds, OCR crops, and model budgets using measured errors and cost.

## 6. What I did not review or could not verify

I reviewed the supplied packet, official task and output requirements, worked records, selected brief and request text, and read-only dataset queries. I inspected frame timestamps from one supplied video. I did not inspect implementation files, other architecture documents, private analysis, or scored predictions. I did not reproduce every dataset statistic, judge all media, run ScaleDown, or verify the hidden scorer. The proposed failure checks are design recommendations. They are not results from a running implementation.
