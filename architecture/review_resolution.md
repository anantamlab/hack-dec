# Review resolution: analysis of the Astra 6.2 and Astra 6.3 feedback

Part A (sections 1 to 6): Astra 6.2 on v1, which gave v2. Part B (sections 7 to 12): Astra 6.3 on v2, which gave v3 (the current `final_architecture.md`). In Part A, "Final" means v2.

# Part A: Astra 6.2 (v1 to v2)

Author: Fable 5.2 (`claude-fable-5-2`). Date: 2026-12-12.
Input: `independent_review.md` (genuine response of `gpt-6.2-astra`). Reviewed object: `review_packet.md` (architecture v1).
Method: each material claim was checked against the dataset or against the v1 text before a decision. Verification script: `architecture/investigation/inv_08_review_claims.py` (read-only).

Decision words: **Accept** (taken as proposed), **Modify** (taken in a changed form, with the reason), **Reject** (not taken, with the reason).

## 1. Verification of the reviewer's factual claims

| Reviewer claim | My check | Result |
| --- | --- | --- |
| `case_429` needs two separate audits; the records use separate metrics and review windows | `inv_08`: the request field holds `first_attempt_assigned_test_link_share >= 94`; the request text adds "Require zero live-mode misroutes in the separate live-mode routing review"; the rows hold a second metric `live_mode_misrouting_rate` with `window_days = 3` against 7. All 10 audited-floor cases hold more than one visible secondary metric | **Confirmed [measured]** |
| A quote can hold two dates and two amounts; token anchoring does not prove the pairing | Request text of `case_36`: "$22 per qualifying unit for ad_09 and $25 for ad_11"; shared-cap text holds two dated amounts | **Confirmed** by inspection |
| The positive-capacity sample cannot test the capacity formula (8 outcomes on $72; $55 gives 6, far below 12); all 17 zero rows also have a zero cap | `inv_03`: same numbers | **Confirmed [measured]** |
| A frame cannot be supplied at any exact millisecond; frames sit at 0, 33.333, 66.667 ms | `inv_08`: first frame times 0.0, 33.333, 66.667, 100.0, 133.333 ms; 30 fps. My smoke test used only multiples of 100 ms, which are frame-aligned, and it returned the first frame at or after the time, not the displayed frame | **Confirmed. My v1 claim was wrong** |
| All 30 briefs say "Up to USD N of the total"; allowance 220 to 420; every scored budget is at most 215 | `inv_08`: 30 of 30; minimum 220; maximum scored budget 215 | **Confirmed [measured]**. New fact: the allowance cannot bind below a scored request budget |
| 59 funded sample cells: positive confirmed outcome and passing confirmed secondary | Same as Phase 1 | Confirmed |
| 14 comparison arms span several deliveries; 10 cells have several deliveries | Same as Phase 1 | Confirmed |
| 43 cases have only old deliveries | `inv_04` | Confirmed |

Additional measurement made for Q2 (`inv_08`): the rule P-EVID alone (not the secondary limit) stops a cell in 41 scored cases: 20 minimum-evidence cases (covered by the explicit clause), 20 conditional-follow-up cases (10 pending, 10 measured zero) and 1 bespoke case. So removing P-EVID as a hard rule leaves 21 cases where only the model's judgment and an advisory stand between a pending or zero-outcome cell and funding.

## 2. Findings

| # | Reviewer finding (severity) | Assessment | Decision | Change in the final architecture |
| --- | --- | --- | --- | --- |
| F1 | Critical: a complete coverage map can hide an omitted binding clause; token anchoring does not prove pairing | Correct. The coverage map checks that a sentence has a label, not that the label is right. `case_429` shows a second binding audit that exists only in text | **Modify** | (a) Constraints become **atomic obligations** with a span for every parameter (subject, metric, operator, value, unit, date, condition, consequence) and a parent span that keeps "only if" and exceptions. (b) A **blind second reading** by the same primary model, in a separate context, on the source texts only. (c) Code reconciles the two readings and gives every disagreement to the agent, which must resolve it. Changed from the proposal: the blind reading runs in parallel at the start, not just before submission. The independence is the same and no latency is added |
| F2 | Critical: the hard gate asserts two inferred business rules (P-EVID and the positive-capacity formula) | Correct for capacity: one row, not binding, proves nothing about floor or unit. Correct in principle for P-EVID: it is a pattern in 59 cells, not a quoted rule, and the rulebook forbids deterministic heuristics in place of model reasoning. Counter-weight: 21 cases now rely on judgment | **Modify** | Capacity: `0` stays a hard block (explicit, and always beside a $0 cap). A positive value is not enforced; code gives a capacity sensitivity (floored and unfloored projected outcomes against the value) and an advisory. P-EVID leaves the hard set. It becomes `UNSUPPORTED_PRIMARY`: a blocking-until-answered notice. The model must remove the allocation or attach a typed `FundingBasis` with cited ledger evidence. The decision stays with the model; the trace and the evaluator record it. An explicit threshold in a request stays hard |
| F3 | Major: a visible citation can support the wrong claim | Correct. v1 checked that a citation resolves, not what it supports | **Accept** | Internal **claim records** bind each material claim to role, scope, ad, delivery set, event or metric, and ledger inputs. Derived values expand to their source ids on export. Media observations bind to the catalog ad and to the delivery whose window was inspected. Completed tests must carry both arms, both metrics, statuses and counts, filled by code |
| F4 | Major: pooling and status need a defined input population | Correct. A join of deliveries to two secondary metrics can double spend; dropping an unsettled delivery can turn a partial result into a pass | **Accept** | `MetricPopulation` contract: resolve each series first; spend joins once per delivery; every metric lists expected, included, missing, pending and incompatible inputs; a pooled value is `confirmed` only when every expected input is settled and compatible. Compatibility of free-text definitions is the model's judgment, registered and then propagated by code |
| F5 | Major: the solver can certify the wrong objective | Correct in mechanism. A ratio objective does not say how much to deploy, and an optimum under an incomplete register is not an optimum for the request | **Modify** | The model states the objective expression, decision unit and forecast basis in the solver call. The solver returns the exact expression, the constraint-register version, the status, and "optimal" only when proved. An objective-gap advisory is valid only for the same register version. Kept from v1: a documented default objective per request `objective` field is offered (maximise projected outcomes at the historical rate, and so on), because 37 of 37 worked plans follow it; the model may override it |
| F6 | Major: the cutoff must cover every path; cache keys must identify the evidence | Correct. v1 named report tables only and said "request hash" | **Accept** | The gateway applies the cutoff to delivery dates, peer joins, comparison rows, segment rows, prefetch results and restored tool results. The query tool can read approved case views only. Undated facts (ads, scopes, briefs) are marked `undated`. Dossier rows count as surfaced. The LLM cache key is the digest of: sandbox digest, `as_of`, ordered messages, tool and prompt versions, model settings, media content hashes |
| F7 | Major: failure recovery and evaluation can hide decision errors | Correct on all three points: the degraded row is a code-made financial decision; an early draft can be stale; an evaluator that reuses the register cannot see a missing clause | **Accept**, one point modified | No degraded row. A case without a legal model-authored plan is `failed` and is retried; `output.csv` is written only when all cases are complete. The last accepted plan is reused only after re-verification against the final ledger and register versions. The evaluator gets independently specified synthetic fixtures (expected obligations and results written by hand, not by the register). Modified: a `--partial` switch writes `output.partial.csv` for debugging only; a last-resort rule at the deadline is an owner decision (open decision OD-4), not a default |
| F8 | Minor: cost controls have no measured baseline; a hint can change the investigation through the step limit | Correct | **Accept** | No budget tier from ScaleDown. One common starting allowance and a bounded extension that the model requests. A measurement plan (valid-plan rate, clause recall, media-claim accuracy, calls, retries, image use, cost, latency) is a gate in the DAG. Every adapter must pass a capability probe (image, tool call, structured output). Failed attempts and advisor calls are billed to the run |

## 3. Answers Q1 to Q8

| Q | Reviewer recommendation | Decision | Notes |
| --- | --- | --- | --- |
| Q1 | Atomic obligations with parameter-level spans, parent spans, deliverables linked to output fields, append-only revisions, withdrawal only with evidence of supersession, duplication or corrected interpretation, re-check of dependants | **Accept** (with the timing change of F1) | Withdrawal now needs one of three typed reasons with evidence, and triggers re-verification |
| Q2 | Remove P-EVID from structural legality; code computes; the model explains | **Modify** | See F2. A synthetic fixture where the request permits a forecast is added |
| Q3 | Promote only decidable contradictions: delivered-scene claims outside the played window; a benchmark that claims matching windows when they differ; wrong structured numbers; wrong arm membership; inconsistent feasibility fields. Keep prose numbers, solver gaps, headroom and interval crossings advisory | **Accept** | Needs typed claims: a creative reference carries `reference_kind` (`delivered_scene` or `original_asset`), and a peer benchmark use carries a comparability attestation that code checks for window and event |
| Q4 | Keep ScaleDown advisory; show the suggestion to the primary model; speculative prefetch only for cheap scoped reads; no investigation limit from a classification; integration test; measure the value | **Accept** | Prefetch is off by default. The hint is shown; the model decides. The advisor has an on/off switch and an ablation in Phase 3 |
| Q5 | Distinct acceptance checks for the six unseen clause families | **Accept** | The table becomes the specification of the synthetic fixtures (DAG node N14) |
| Q6 | First and last displayed frames of each played interval, scene-change candidates, neighbouring frames and a native-resolution crop for decisive claims, carousel panels one by one, OCR to locate text and pixels to verify it, audio when a claim depends on it | **Modify** | All visual points accepted. Audio: the transcript tool stays optional behind a measured gate. Without it the policy forbids audio claims. Reason: no request mentions audio [measured] and the model download and run time are not free |
| Q7 | No code-made row; keep the last model candidate and the last accepted plan separately; re-verify; explicit replacement model; withhold an incomplete submission | **Accept** | See F7 |
| Q8 | H-1 keep; H-2 no floor rule from one row; H-3 compliance first; H-4 allowance can never bind below a scored budget, track it separately, verify capacity and days for priced tests; H-5 a solver gap is not a scoring failure; H-6 age is no expiry rule; H-7 measure | **Accept** | H-4 gains the measured fact. `plan_test` also checks recipients available against required |

## 4. What I did not take, and why

| Proposal | Decision | Reason |
| --- | --- | --- |
| Second reading placed just before submission | Modified to a parallel blind pre-read | Same independence (it never sees the first map). No added latency. The reconciliation happens before the first `check_plan` |
| P-EVID fully removed, with explanation in prose only | Modified to a typed `FundingBasis` requirement | 21 scored cases would otherwise depend on an unstructured sentence. A typed basis keeps the decision with the model and makes it auditable |
| Audio inspection as a standing capability | Modified to optional | No request needs it [measured]; the policy "no audio claim without an audio observation" removes the risk |
| "Minimising a historical ratio does not specify deployment", read as "no default objective" | Modified | The mechanism is accepted. A default objective stays available because all 37 worked plans follow it. The model chooses |
| Nothing was rejected outright | | Every finding was verified as factually correct or sound in reasoning |

## 5. Corrections to my own earlier statements

1. `tooling_report.md` and the packet said that PyAV "decodes frames at the exact requested milliseconds". Wrong as a general statement. Frames are discrete (33.333 ms apart at 30 fps). The tool returns the **displayed** frame (latest presentation time at or before the request) and reports its real presentation time. `tooling_report.md` is corrected.
2. The packet said the model response cache is keyed "by request hash". Imprecise. The key is defined in F6.
3. The packet treated the positive `remaining_capacity` formula as a structural rule. It is now a sensitivity output only.

## 6. Net effect on the architecture

| Area | v1 | Final |
| --- | --- | --- |
| Hard structural rules | 8 (including P-EVID and the capacity formula) | 7 explicit rules; P-EVID and positive capacity become answered notices |
| Clause extraction | One reading + coverage map | Atomic obligations with parameter spans + blind second reading + reconciliation + coverage |
| Citations | Resolve and visible | Resolve, visible, and bound to a typed claim |
| Metrics | Pooled by cell | `MetricPopulation` with input accounting |
| Solver | Advisory optimum | Model-stated objective, proved-optimal flag, register version stamp |
| ScaleDown | Hints, prefetch, budget tier | Hints only; prefetch off by default; no tier |
| Media | Boundaries + 1 frame per second | Displayed-frame semantics, scene-change candidates, neighbours, native crops, per-panel carousels |
| Last resort | Degraded row | Failed case, retry, submission withheld until complete |
| Evaluator | Reuses verifier + oracle | Adds independently specified fixtures for the six unseen families |

# Part B: Astra 6.3 (v2 to v3)

Input: `independent_review.md` Part B (genuine response of `opencode/gpt-6.3-astra`). Reviewed object: `review_packet_v2.md` (architecture v2). The reviewer did not see the Astra 6.2 review.
Method: each material claim was checked against the dataset, the official documents or the v2 text before a decision. Verification script: `architecture/investigation/inv_09_review63_claims.py` (read-only). The statement and submission lines were read directly.

## 7. Verification of the reviewer's factual claims

| Claim | My check | Result |
| --- | --- | --- |
| case_642 and case_643 ask for a worst-case authorization; reports `secondary-report_2494` and `_2497` have a NULL numerator and denominator 100 | Request text read; rows read. Both reports are visible (`reported_on` 2026-10-23, `as_of` 2026-10-24), `settles_on` 2026-10-26 | **Confirmed** [measured]. Under v2 S7 the Spanish cell is blocked in both cases. The request rule gives 2 of 100 = 2% (pass, zero slack) for case_642 and 3 of 100 = 3% (fail) for case_643 |
| Size of that family | 12 scored cases have a latest visible NULL-numerator secondary row on an eligible scope; 3 of them have bounding wording in the request (2 bespoke, 1 audited-floor) | [measured]. Counted with words only to size the issue. This is not a routing rule |
| Five window unions each map to two media paths, including 0 to 4,260 ms | Merged intervals per delivery: 46 distinct unions, 5 on two paths. By exact segment sets: 2. File hashes differ for the two that I hashed | **Confirmed** [measured]. Also 16 of 28 video files have more than one window |
| v2 caches observations by delivery window | v2 section 9: "observations cached by `(delivery window, model version)`" | **Confirmed.** A genuine defect in my text |
| case_91 orders the rollout before the test | Request text: "fund the approved rollout placements ... up to their applicable caps. Assess a separate test slot ... using the balance after those rollout allocations" | **Confirmed** [measured] |
| v2 has no check for that duty | v2 had `Deliverable` and a headroom advisory only | **Confirmed** |
| `K5` has no creation path | v2 tool list has no tool that creates a `K` entry; the draft only cites one | **Confirmed** |
| A superseded report can pass the citation check | v2 required "visible, surfaced" only | **Confirmed** |
| case_36 has two contribution values in one text | From `inv_02`: $22 for `ad_09`, $25 for `ad_11` | **Confirmed** [measured earlier] |
| All 270 sample primary objects are confirmed | Counted: 270 confirmed. Secondary: 206 confirmed, 64 pending with `null` and `meets_limit` null | **Confirmed** [measured]. The samples do not test a pending primary |
| Samples case_636 and case_637 have a `decision_deadline` and emit no `fits_deadline` | Read both rows | **Confirmed** [measured] |
| Whole dollars and universal settlement are not published requirements | Statement lines 75 to 88 and guide lines 5 to 25 read. All 59 sample allocations, all budgets and all caps are integers | **Confirmed** as a statement about the documents. The data never needs a fraction [measured] |
| Statement requires use of completed comparisons and a check of both languages | Statement lines 28 to 32 read | **Confirmed** [doc] |
| Submission rules forbid filling missing results | `SUBMISSION.md` line 35 read | **Confirmed** [doc] |
| 98 comparisons, two arm labels, 14 arms with more than one delivery | Counted | **Confirmed** [measured] |
| Same-date conflicting rows | 0 in outcome reports, secondary reports and ad limits | The risk is theoretical on this data [measured]. The change is cheap, so I took it |
| 500 cases at 600 s with 6 workers take about 14 hours | 500 × 600 ÷ 6 = 50,000 s = 13.9 h | **Confirmed** as arithmetic. It is a bound, not a forecast |
| Turn count 14, or 19 with repairs | Not measurable before implementation | **Reviewer estimate.** Used as a design input, not as a finding |
| First seven rows of the reviewer's claims table (request counts, future rows, NULL caps, capacity rows, multi-delivery cells) | They repeat Phase 1 and Phase 2 findings and agree with them | Not re-run |

## 8. Findings

| # | Severity | Decision | What changes in v3 | Justification |
| --- | --- | --- | --- | --- |
| 1 | Critical | **Accept** | S7 has two proofs: settlement (default) or a verified `BoundedAudit`. Code checks report identity, denominator and totals, and computes both endpoints and the tolerance in integer arithmetic. The observed value stays `null` and `pending`; the proof is in separate fields. A forecast or a later report is never a proof | Verified on two scored requests. The rule comes from the request text, so it has an explicit source. The model reads the clause; code enforces it. Owner decision OD-8 |
| 2 | Critical | **Accept** | `RolloutTarget` obligation; code computes the largest permitted vector on the covered cells and rejects a plan below it without a constraint conflict. `OutputCondition.polarity` separates "if" from "only if". A binding clause that no type can state is `binding_unrepresented`, never `context` | Verified on case_91. This is enforcement of a verified clause, not a code decision: the model says which cells the duty covers |
| 3 | Critical | **Accept** | No observation cache. Pixels are keyed by content hash and transform. A description is reused only through the model response cache (exact inputs). Verdicts are never reused. The advisor cache is keyed by the full payload and ids are validated again. Tests run cold, warm and reversed | Verified. Note: the v2 model response key already held media content hashes, so the defect was limited to the separate observation cache. It was still wrong |
| 4 | Major | **Accept** | Claim records are made by code from typed draft fields, one per output path. `D` entries record source field, snapshot role, obligation versions, spec version and allocation digest. A superseded row is allowed only under a `historical` claim. `record_judgment` is the single path for verdicts and definition decisions. "Surfaced" means "received by the model" | All four gaps were real in the v2 text |
| 5 | Major | **Accept** | Source inventory from code; a disposition for each visible completed comparison and each named reference. Peer attestation: window-days difference stays a hard contradiction; an event-name difference becomes an answered notice (`EVENT_LABEL_DIFFERS`) | The statement requires use of completed comparisons. A different event label is not proof of a different goal; a different recorded window is a fact that code can check |
| 6 | Major | **Accept** | `ObjectiveSpec`: one versioned record (objective, decision unit, denominator, forecast recipe, spend priority, rounding order). Code scores the solver result again with exact rationals. Fixtures compare with exhaustive enumeration. A gap is reported only for the identical spec | v2 had the parts (typed objective, proved-optimal flag) but no single versioned object. The two objectives named by the reviewer do differ |
| 7 | Major | **Accept** | `pair_span` and `AMBIGUOUS_PAIRING`; unit checks; date anchors with no default year; fee identity; `ceil(required per arm / daily per arm)`; recipient supply as a separate check; unknown timing gives `null`; count status separate from metric status with a fixed precedence | A valid quote could swap two values under the v2 check. The status precedence in v2 did not cover incompatible-only populations |
| 8 | Major | **Accept** | Evidence by modality (a copy claim needs a field span, not a frame); displayed-interval intersection; `inconclusive` verdict with `UNVERIFIED_COMPLIANCE`; `dense` mode for absence claims and short overlays; no claim about speech or unchanged sound without the transcript tool | 46 requests ask for a copy line [measured]. v2 demanded a media observation for every creative verdict |
| 9 | Major | **Accept** | One shared, persisted case budget (calls, tokens, money, deadline) for every path; one retry counter; three reserved turns; checkpoints after material changes; dependency-based recheck replaces `STALE_DRAFT`; omission-audit failure policy with `review_coverage = reduced` | v2 let `check_plan` use the last turn and let any ledger append make a draft stale |
| 10 | Major | **Accept** | One provider-neutral type set; `probe` runs one complete exchange per adapter | Separate capability checks can pass while the combined exchange fails |
| 11 | Minor | **Accept** | `query_evidence` is typed single-view row selection. Grouping goes through `calc`. Free `SELECT` is behind `tools.sql_query`, off by default, and its aggregates cannot support a claim | A join can multiply spend. The dossier already holds the resolved case |

## 9. Answers Q1 to Q9

| Q | Reviewer's answer (short) | Decision |
| --- | --- | --- |
| Q1 Cost of mechanisms | Keep hard clauses and populations; batch; field pointers; merge the coverage map with the inventory; pilot the second reading; staleness as automatic recheck | **Accept**, with one **modification**: the omission audit stays on by default during development and is measured against a single-reader baseline in N17. The switch decides after the numbers. Reason: an omission is the costliest error class (risk R2) and the audit runs in parallel |
| Q2 Primary and secondary | Keep the answered notice, with enforceable evidence requirements | **Accept.** A `FundingBasis` needs confirmed qualifying outcomes relevant to the cell, or a request-permitted forecast with assumptions and a reversal condition. Code rejects a basis of clicks or funnel counts only. Sources: statement lines 7 and 44 [doc] |
| Q3 Independence | A fresh context removes anchoring, not shared blind spots; change the reader's task; compare reader variants; better matching | **Accept** the task change and the matching rules. **Modify** the comparison: same-model audit against a single reader is measured in N17. A different-model reader is measured only if a second model is configured (OD-3). ScaleDown Extract is measured only if a key exists (OD-2). No benchmark was run in this phase, by instruction |
| Q4 Deadline | Withhold an incomplete submission; finish a complete run early and keep it | **Accept.** Added to section 12 and to N19 |
| Q5 Wrong rows | Wrong cell or arm; inverted direction words; missing rejected option; wrong keys; stale price or invented deadline | **Accept** the checks. **Modify** one point: code does not render prose from slots. The model writes the text; typed direction and pass slots are checked against the `D` entries. Reason: text authorship is the model's task in the rulebook. `case_id` is added to the output table; `ad_variant_id` may be `null` for a new idea; `fits_deadline` needs a result deadline |
| Q6 Steps and cost | 14 serial turns, 19 with repairs; batch; aim for 6 to 9 | **Accept.** Budgets now count model turns; three turns are reserved; batching is part of the tool design; the numbers are measured in N17 |
| Q7 Evaluator | Shared code can validate itself; independent reconstruction; mutations; split by campaign; not a pristine holdout | **Accept** |
| Q8 Other decisions | H-1 is a default, not proof; H-2 not identified; S1 delivery clause and S3 whole dollars are policies; versions before intersection; contested status; a cap cannot resize a block; future test date is a planning input; exhaustion is not a decision | **Accept.** H-5 is strengthened: `OBJECTIVE_GAP` is an answered notice |
| Q9 Three changes | Proofs, duties and objective together; claim binding to serialization; batched loop under a shared budget | **Accept.** They are AD-23, AD-24, AD-26, AD-27, AD-30 and AD-35 |

## 10. What I did not take, and why

| Item | Reason |
| --- | --- |
| Prose rendered by code from typed slots (Q5) | The model owns the text. Code checks the typed slots and flags prose numbers that match no ledger value |
| Second reading only as a pilot (Q1) | Kept on by default until N17 measures it. The reviewer's concern (cost, false disputes) is answered by the measurement and the switch |
| Reader comparison with a different model and with ScaleDown Extract now (Q3) | No benchmarking in this phase. It runs in N17 when the second model or the key exists |
| Nothing else was rejected | Every finding was verified as correct against the data or the v2 text |

## 11. Corrections to my own earlier statements (v2)

1. S3 cited "worked plans; output guide" as the source of the whole-dollar rule. That broke my own principle 6. It is now a labelled policy.
2. S7 said that settlement is the only proof. The request text of two scored cases states another rule. S7 now has two proofs.
3. The media section cached observations by delivery window. Wrong: equal windows exist on different assets.
4. The draft cited claim ids (`K5`) that no tool could create.
5. `fits_deadline` "only with a deadline" was ambiguous. The worked plans show that `decision_deadline` alone does not trigger the field.
6. v2 section 6.2 pointed to "section 16" for the limits of completeness. The correct section is 17.

## 12. Net effect on the architecture (v2 to v3)

| Area | v2 | v3 |
| --- | --- | --- |
| Secondary limit (S7) | Settlement only | Settlement, or a request-authorized bounded audit |
| Verifier scope | Ceilings and deliverables | Also positive duties: rollout target, inventory dispositions |
| Objective | Typed expression, advisory gap | Versioned `ObjectiveSpec`; exact re-score; `OBJECTIVE_GAP` answered notice |
| Claims | Model-written ids | Code-made per output path, with snapshot role and versions |
| Grounding | Verbatim spans per parameter | Also subject-value pairs, units, date anchors, fee identity |
| Second reading | Full obligation list | Omission audit with its own task; better matching; failure policy; measured |
| Creative evidence | Media observation always | By modality; interval intersection; inconclusive verdict; dense mode |
| Media cache | Observations by window | Pixels by content hash; no verdict reuse |
| Budgets | 12 + 6 steps; separate retries | Model turns; reserved turns; one shared persisted budget |
| Query tool | Free `SELECT` | Typed single-view selection; free `SELECT` behind a switch |
| Structural rules | 7 hard rules | 7 rules; whole dollars and the delivery clause labelled policy |
| Evaluator | Fixtures, oracle, probes | Also raw-SQL reconstruction, payload audit, mutation tests, split by campaign |
| Component count | Unchanged | Unchanged. One architecture, one primary model, same layers L0 to L9 |
