# Independent reviews of the selected architecture

This file preserves two genuine reviews. Part A (sections 1 to 3): Astra 6.2 on architecture v1. Part B (sections 4 to 6): Astra 6.3 on architecture v2, added at the owner's request. Nothing in sections 2, 3, 5 and 6 was written, edited or summarised by the author of the architecture.

## 1. Provenance

| Item | Value |
| --- | --- |
| Reviewer model | `gpt-6.2-astra` (Astra 6.2), provider instance `codex`, option `reasoningEffort=high` (the provider default for this model is `low`; the session effort `high` was mirrored) |
| Requested by | Fable 5.2 (`claude-fable-5-2`), through the T3 Code `delegate_task` tool, role `review`, mode `async`, isolation `shared` |
| Date | 2026-12-12 (request sent about 19:20 +05:30; result received about 19:32 +05:30) |
| Delegated task id | `node:delegated-task:command%3Amcp%3A5904dcfd-8673-4ad1-928a-d194a028c552%3Adelegate-task%3A9780c2ca-ac4b-4e28-a7a9-c73da57358a4` |
| Child thread id | `thread:delegated-task:command%3Amcp%3A5904dcfd-8673-4ad1-928a-d194a028c552%3Adelegate-task%3A9780c2ca-ac4b-4e28-a7a9-c73da57358a4` |
| Material sent | Only `architecture/review_packet.md` (task summary, the complete rulebook verbatim, dataset findings, selected architecture v1, unresolved assumptions). The reviewer was told not to read any other file under `architecture/` or `analysis/`. It was allowed to read the official challenge documents and to query `dataset/` read-only |
| Raw response file | `architecture/independent_review_astra_raw.md`, written by the reviewer itself. Section 3 below is a byte copy of that file (made with `cat`) |
| Reviewer file changes | Only the raw response file. `git status --short dataset` is empty after the review |
| Trace | The child thread is a Codex session. Its rollout file belongs in `agent-trace/codex/` at export time (see `agent_trace_instructions.md`) |

Not sent to the reviewer: `candidate_architectures.md`, the two rejected candidates, `tooling_report.md`, the Phase 1 deliverables, the investigation scripts.

## 2. Prompt sent to the reviewer (verbatim)

```text
You are an independent reviewer. Give a genuine, critical, technically precise review. Do not be agreeable for its own sake; an unsupported "looks good" has no value here.

## What to review
Read the file `architecture/review_packet.md` in the current repository checkout. It is self-contained and holds:
1. a summary of the challenge task (HackerRank Orchestrate December 2026, "Are the Campaigns Working?"),
2. the owner's complete foundational rulebook (verbatim),
3. the relevant dataset findings,
4. the selected architecture v1 ("Ledgered Autonomous Planner"),
5. the unresolved assumptions.

## Scope rules (important)
- Base the review on `architecture/review_packet.md`. Do NOT read any other file under `architecture/` or any file under `analysis/`. They hold the author's own reasoning and would anchor you.
- You MAY read the official challenge documents (`problem_statement.md`, `README.md`, `AGENTS.md`, `SUBMISSION.md`, `dataset/output_json.md`) and you MAY run read-only queries on `dataset/` (SQLite files opened read-only, CSV files, briefs, sample output) to verify or refute claims in the packet. Say which claims you verified, which you refuted, and which you did not check.
- Do NOT modify, create or delete any file, with one exception: write your complete review to the new file `architecture/independent_review_astra_raw.md`. Do not touch `dataset/`, `code/`, `log.txt`, or git state. Do not implement anything. Do not produce predictions for scored cases.

## What to critique
Critique the selected architecture independently for:
1. Unsupported assumptions, architectural weaknesses, and missing capabilities.
2. Evidence leakage, retrieval completeness, and attribution correctness.
3. Complex constraints, numerical correctness, and deterministic boundaries (is each responsibility on the right side of the model / code boundary?).
4. Restrictions on legitimate LLM reasoning and decision-making autonomy (where does the design over-constrain the model, or let code decide what the rulebook gives to the model?), and the opposite: where does it let the model decide something that the rulebook gives to deterministic code?
5. Tool suitability, multimodal reliability, failure recovery, and efficiency.
6. Concrete architectural improvements.

Also answer these specific questions:
- Q1. Is the semantic-constraint mechanism (model proposes typed constraints with a verbatim quote; code checks grounding, dates and types; accepted constraints are enforced; the model may withdraw with a reason; a clause-coverage map checks that every request sentence and in-force limit text is accounted for) sufficient to prevent silent omission or mis-extraction of binding clauses? If not, what exactly would you change?
- Q2. Is the hard rule "funding requires a confirmed primary outcome above zero" (P-EVID) a legitimate deterministic legality rule, or an illegitimate restriction of model judgment? What would you do?
- Q3. Are the advisory (non-rejecting) checks the right set? Should any advisory be a hard violation, or any hard check be an advisory?
- Q4. Is the ScaleDown integration (advisory facets, one suggested tool call, speculative prefetch, budget tier; never a gate) a sound way to satisfy "Integrate ScaleDown AI for intent classification and tool selection" without violating "one primary LLM with full autonomy" and "no regex-driven or deterministic routing"? Is there a better integration?
- Q5. What are the top failure modes you expect on the six clause families that have no worked sample (minimum evidence, reference extract, shared cap, block projection, audited floor, draft creative question), and does the architecture catch them?
- Q6. Multimodal: is window-aware frame sampling plus OCR plus one primary vision-capable model enough? What sampling, verification or redundancy would you add, and at what cost?
- Q7. The final fallback ladder ends in a code-made degraded row. Is that acceptable? What is a better last resort?
- Q8. Anything in the packet's dataset findings or resolved human decisions (H-1 to H-7) that you believe is wrong or over-claimed, with evidence.

## Output format
Write the review in Markdown with these sections:
1. `Verdict` (3 to 6 sentences).
2. `Claims checked` (table: claim, verified / refuted / not checked, how).
3. `Findings` (numbered; each with: severity `critical` / `major` / `minor`; the problem; evidence or reasoning; a concrete recommendation). Order by severity.
4. `Answers to Q1 to Q8`.
5. `Recommended changes, prioritised` (a short list of the changes you consider necessary before implementation, then the optional ones).
6. `What I did not review or could not verify`.

Save the complete review to `architecture/independent_review_astra_raw.md` and also return the same complete text as your final message. State your model identifier at the top of the review if you know it.
```

## 3. Response from the reviewer (verbatim copy of `independent_review_astra_raw.md`)

---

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

---

End of the verbatim response of Astra 6.2. The author's analysis of this review is in `review_resolution.md`, Part A.

# Part B: second independent review (Astra 6.3)

## 4. Provenance

| Item | Value |
| --- | --- |
| Reviewer model | `opencode/gpt-6.3-astra` (Astra 6.3), provider instance `opencode`, option `variant=high` |
| Requested by | The owner, mid-turn ("take an opinion from 6.3 astra as well"). Sent by Fable 5.2 (`claude-fable-5-2`) through the T3 Code `delegate_task` tool, role `review`, mode `async`, isolation `shared` |
| Date | 2026-12-12 (request sent 19:43 +05:30; raw response file written 19:47 +05:30) |
| Delegated task id | `node:delegated-task:command%3Amcp%3A5904dcfd-8673-4ad1-928a-d194a028c552%3Adelegate-task%3A2c5145c1-3ea5-4d7c-825a-2272b926d068` |
| Child thread id | `thread:delegated-task:command%3Amcp%3A5904dcfd-8673-4ad1-928a-d194a028c552%3Adelegate-task%3A2c5145c1-3ea5-4d7c-825a-2272b926d068` |
| Material sent | Only `architecture/review_packet_v2.md` (sha256 prefix `8a4d5b41004d0f1a`): task summary, the complete rulebook verbatim, dataset findings including the post-v1 measurements, the complete architecture v2, unresolved assumptions. The reviewer was allowed to read the official challenge documents and to query `dataset/` read-only |
| Independence | The reviewer did not receive the Astra 6.2 review, the resolution file, the rejected candidates or the Phase 1 deliverables. The prompt and the packet state that v2 was revised after an earlier review; they do not contain that review. The prompt forbids reading other files under `architecture/` and `analysis/`. The reviewer states that it complied; this session cannot prove it, because the checkout was shared |
| Raw response file | `architecture/independent_review_astra63_raw.md` (sha256 prefix `55e449c9b3bfd005`), written by the reviewer itself. Section 6 below is a byte copy of that file (made with `cat`) |
| Reviewer file changes | Only the raw response file. `git status --short dataset` is empty after the review. Git HEAD did not change |
| Trace | The child thread is an OpenCode session. Its session file belongs in the agent trace export (see `agent_trace_instructions.md`) |

## 5. Prompt sent to the reviewer (verbatim)

```text
You are an independent reviewer giving a second opinion. Give a genuine, critical, technically precise review. Do not be agreeable for its own sake; an unsupported "looks good" has no value here. If the design is sound in an area, say so in one line and spend your effort where it is weak.

## What to review
Read the file `architecture/review_packet_v2.md` in the current repository checkout. It is self-contained and holds:
1. a summary of the challenge task (HackerRank Orchestrate December 2026, "Are the Campaigns Working?"),
2. the owner's complete foundational rulebook (verbatim),
3. the relevant dataset findings,
4. the selected architecture v2 ("Ledgered Autonomous Planner"), complete,
5. the assumptions the author is least sure about.

Architecture v2 already went through one earlier independent review. You are not given that review, so that your opinion is not anchored on it. Judge v2 on its own merits.

## Scope rules (important)
- Base the review on `architecture/review_packet_v2.md`. Do NOT read any other file under `architecture/` or any file under `analysis/`. They hold the author's reasoning and the earlier review and would anchor you.
- You MAY read the official challenge documents (`problem_statement.md`, `README.md`, `AGENTS.md`, `SUBMISSION.md`, `dataset/output_json.md`) and you MAY run read-only queries on `dataset/` (SQLite files opened read-only, CSV files, briefs, sample output, media metadata) to verify or refute claims in the packet. Say which claims you verified, which you refuted, and which you did not check.
- Do NOT modify, create or delete any file, with one exception: write your complete review to the new file `architecture/independent_review_astra63_raw.md`. Do not touch `dataset/`, `code/`, `log.txt`, or git state (no add, commit, push, stash or checkout). Do not implement anything. Do not produce predictions for scored cases.

## What to critique
Critique the selected architecture independently for:
1. Unsupported assumptions, architectural weaknesses, and missing capabilities.
2. Evidence leakage, retrieval completeness, and attribution correctness.
3. Complex constraints, numerical correctness, and deterministic boundaries (is each responsibility on the right side of the model / code boundary?).
4. Restrictions on legitimate LLM reasoning and decision-making autonomy, and the opposite: places where the model decides something that the rulebook gives to deterministic code.
5. Tool suitability, multimodal reliability, failure recovery, and efficiency.
6. Concrete architectural improvements.

Also answer these specific questions:
- Q1. Over-engineering: v2 adds atomic obligations with parameter-level spans, a blind second reading, reconciliation, a coverage map, claim records, metric populations, answered notices and advisories. For 500 small cases (median 3 deliveries, 2 ads) and a model with a bounded step allowance, which of these mechanisms earn their cost and which should be simplified, merged or removed? Be specific about what you would cut and what accuracy risk the cut creates.
- Q2. Is the split "secondary confirmed and passing = hard rule" versus "primary confirmed and above zero = answered notice with a typed FundingBasis" correct? Would you make the primary rule hard, keep it as is, or make it a plain advisory? Use the challenge documents and the worked plans as evidence.
- Q3. The blind second reading uses the same primary model in a separate context. Is that independent enough? Would a different model, a different prompt framing, or the ScaleDown Extract product be a better second reader? What does reconciliation by "type, subject and span overlap" get wrong?
- Q4. Withholding `output.csv` when any case lacks an accepted model-authored plan: is this the right last resort for a timed competition? Propose the policy you would use and say who decides.
- Q5. The model writes text and references; code fills every number. Where can this contract still produce a wrong or misleading output row (for example a correct number attached to the wrong claim, a finding sentence that contradicts the filled numbers, a missing required key of the published output contract)? What check closes each gap?
- Q6. Step and cost budget: is "12 steps plus one extension of 6, at most 3 correction rounds" realistic for a request that needs a completed-comparison review, a played-window video check, a priced test proposal and an allocation? Estimate the number of model turns and name the main levers to reduce them without losing accuracy.
- Q7. Evaluator independence: the evaluator reuses the gateway and the pure metric library but has hand-written fixtures. What classes of agent error would this evaluator still miss on the 500 scored requests, where no gold exists?
- Q8. Anything in the dataset findings, the resolved owner decisions (H-1 to H-7), the structural rules S1 to S7 or the constraint precedence that you believe is wrong, over-claimed or internally inconsistent, with evidence.
- Q9. If you could change only three things before implementation starts, what are they?

## Output format
Write the review in Markdown with these sections:
1. `Verdict` (3 to 6 sentences).
2. `Claims checked` (table: claim, verified / refuted / not checked, how).
3. `Findings` (numbered; each with: severity `critical` / `major` / `minor`; the problem; evidence or reasoning; a concrete recommendation). Order by severity.
4. `Answers to Q1 to Q9`.
5. `Recommended changes, prioritised` (necessary before implementation first, then optional).
6. `What I did not review or could not verify`.

Save the complete review to `architecture/independent_review_astra63_raw.md` and also return the same complete text as your final message. State your model identifier at the top of the review if you know it.
```

## 6. Response from the reviewer (verbatim copy of `independent_review_astra63_raw.md`)

---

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

---

End of the verbatim response of Astra 6.3. The author's analysis of this review is in `review_resolution.md`, Part B.
