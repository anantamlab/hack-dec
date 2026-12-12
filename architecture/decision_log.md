# Decision log: Phase 2 (updated after the owner review, v3.1)

Author: Fable 5.2 (`claude-fable-5-2`). Date: 2026-12-12.
Evidence tags: **[measured]** = read-only script on the dataset; **[doc]** = official challenge document; **[review]** = `independent_review.md`; **[estimate]** = not measured.

## 1. Architecture decisions

| # | Decision | Alternatives considered | Reason | Trade-off |
| --- | --- | --- | --- | --- |
| AD-01 | Single primary agent with typed tools and a legality gate (candidate B) | A: compile-and-solve pipeline. C: specialist blackboard | Only B meets the rulebook (one deciding model, solver as tool, construct-then-verify). Decisive facts cross evidence types (creative to allocation in 61 cases [measured]) and must stay in one context | More model calls than A [estimate] |
| AD-02 | Per-request sandbox that holds visible rows only | Filter inside each tool | Leak-proof by construction; allows a free read-only query tool. 64 scored cases hold future rows [measured] | Sandbox build per case (small data) |
| AD-03 | Limit rows classified by dates only (`in_force`, `superseded`, `announced_not_effective`) | Classify by reason text | Dates are structured; text families vary. 70 allocations change if versions are mixed [measured] | Announced rows are visible as context, which is intended |
| AD-04 | Exact rational arithmetic for every comparison and floor | Floats with a tolerance | 26 cells sit on the limit; one projection is 28.998 [measured] | None of note |
| AD-05 | Text clauses become typed atomic obligations proposed by the model, grounded and enforced by code | Fixed parser; regular expressions; no enforcement | Rulebook: extract semantic constraints into typed representations; no regex routing. 41 bespoke requests [measured] | An obligation that is never proposed is not enforced (AD-06) |
| AD-06 | Blind second reading by the same model plus reconciliation plus coverage map | Coverage map only (v1) | [review] finding 1; `case_429` holds a second binding audit only in text [measured] | One more model call per case |
| AD-07 | Hard rules need an explicit source. P-EVID and the positive-capacity formula are not hard | v1 had both as hard rules | [review] finding 2; rulebook forbids deterministic heuristics in place of model reasoning. The capacity sample cannot test the formula [measured] | 21 cases depend on model judgment [measured]; mitigated by the typed `FundingBasis` notice |
| AD-08 | "Secondary confirmed and passing" stays hard | Advisory | The secondary limit is an explicit client limit in the request fields [doc]; a pending value cannot establish compliance; worked plan `case_01` states it | A plan cannot fund on a pending secondary even with a strong prior (extended by AD-23) |
| AD-09 | Solver is a tool; the model states the objective; "optimal" only when proved; result stamped with the register version | Solver decides; no solver | Rulebook; [review] finding 5; greedy fails on blocks and reservations [measured] | The model can keep a legal plan below the optimum (advisory) (now an answered notice, AD-27) |
| AD-10 | CP-SAT for the solver | `scipy.optimize.milp`, PuLP, custom search | Integer-native, exact for whole dollars and blocks, deterministic with one worker | A 30 MB dependency |
| AD-11 | Numbers in the output are filled by code from ledger entries; the model writes text and references | Model writes numbers | Numerical correctness; 270 of 270 values reproducible by code [measured] | Larger internal plan schema |
| AD-12 | Citations are bound to typed claim records | Resolve-only check (v1) | [review] finding 3 | More fields for the model to fill |
| AD-13 | `MetricPopulation` with input accounting | Pool by cell without accounting | [review] finding 4; 14 multi-delivery arms, 10 multi-delivery cells, 20 deliveries with two secondary metrics [measured] | More verbose derived entries |
| AD-14 | Media: displayed-frame semantics, played-window sampling, scene-change candidates, native crops; OCR as an aid | 1 frame per second; OCR as verifier | [review] Q6 and the refuted frame claim; `case_71` scene change inside a 4 s window [measured]; OCR errors [measured] | More image tokens on decisive claims only |
| AD-15 | Audio transcript optional behind a gate | Always on; never | 0 requests mention audio [measured]; the statement lists audio as a creative tag [doc] | A useful audio cue can be missed (risk R10) |
| AD-16 | ScaleDown gives hints only: Classify facets and one Toolcall suggestion; no prefetch, no budget tier by default | v1: prefetch and budget tier; ScaleDown as router | Rulebook (full autonomy; no deterministic routing); [review] Q4 and finding 8 | Benefit may be small; measured by ablation |
| AD-17 | No code-made row. A failed case blocks `output.csv` | v1 degraded row | [review] finding 7; principle 4 | A persistent failure needs a retry or a replacement model (OD-3, OD-4) |
| AD-18 | Own thin `LLMClient` over the official `openai` and `anthropic` SDKs | LiteLLM, LangChain, agent frameworks | Small traceable loop; fewer dependencies; any OpenAI-compatible endpoint works | Adapters to maintain (two) |
| AD-19 | Model response cache keyed by evidence digest, messages, versions, settings and media hashes | Request-hash key | [review] finding 6 | Fewer cache hits after any change, which is correct |
| AD-20 | Evaluator has independent hand-written fixtures and does not reuse the agent's obligation register | Reuse the register | [review] finding 7: a shared register cannot detect a missing clause | Fixture writing effort |
| AD-21 | Dossier prefetch of the whole resolved case | Retrieval only by tool calls | Scored cases are small (median 3 deliveries) [measured]; fewer turns (H-7) | Dossier tokens on every case; measured in N12 |
| AD-22 | Tie-break runs only after every filter, including creative compliance | H-3 order applied first | 31 identical-metric cases are decided by a creative requirement; `case_61` headroom points to the wrong ad [measured] | The compliance verdict is a model judgment |
| AD-23 | S7 has two proofs: settlement (default) or a request-authorized `BoundedAudit` whose worst case passes the same limit | Settlement only (v2) | [review 2] finding 1; case_642 and case_643 ask for a worst-case authorization on a pending report with denominator 100 [measured]; the statement does not say that settlement is the only proof [doc] | Depends on a correct reading of the audit clause (risk R13, R16); owner decision OD-8 |
| AD-24 | Positive duties are enforced: `RolloutTarget` and source-inventory dispositions | Ceiling checks plus a headroom advisory (v2) | [review 2] findings 2 and 5; case_91 orders the rollout "up to their applicable caps" before the test [measured]; the statement requires use of completed comparisons [doc] | The covered cells are the model's reading |
| AD-25 | No cache of media observations; pixels keyed by content hash and transform; verdicts never reused | Observation cache by delivery window (v2) | [review 2] finding 3; five window unions each occur on two media files [measured] | More vision calls; correct by construction |
| AD-26 | Claim records are made by code from typed draft fields, per output path, with snapshot role | Model-written claim ids (v2) | [review 2] finding 4; v2 had no tool that created a claim record | The draft schema is larger |
| AD-27 | One versioned `ObjectiveSpec`; gap reported only for the identical spec and a proved optimum; `OBJECTIVE_GAP` is an answered notice | Objective gap as an advisory (v2) | [review 2] finding 6 and Q8 (H-5 needs the objective, not only legality) | One more answer when the model keeps a plan below the optimum |
| AD-28 | Grounding checks subject-value pairs, units, date anchors and fee identity | One span per parameter only (v2) | [review 2] finding 7; case_36 holds two contribution values in one text [measured] | More disputes to resolve |
| AD-29 | Creative evidence by modality; displayed-interval intersection; `inconclusive` verdict; `dense` mode for absence claims | A media observation for every creative verdict (v2) | [review 2] finding 8; 46 requests ask for a copy line [measured] | Dense mode costs image tokens when used |
| AD-30 | One shared, persisted case budget; reserved submit and repair turns; dependency-based recheck instead of `STALE_DRAFT`; omission-audit failure policy | Separate allowances; any ledger append makes the draft stale (v2) | [review 2] finding 9 | None known |
| AD-31 | `probe` runs one complete exchange per adapter; one provider-neutral type set | Separate capability checks (v2) | [review 2] finding 10 | Probe costs a few model calls per configured model |
| AD-32 | `query_evidence` is typed single-view row selection; free `SELECT` is off by default | Free `SELECT` (v2) | [review 2] finding 11 (joins can multiply spend) | A bespoke need can require the switch; only after a documented miss |
| AD-33 | The second reading is an omission audit with its own task; same model; measured against a single-reader baseline in N17; switch kept | Second full obligation reading on every case without measurement (v2); a different model or ScaleDown Extract as reader | [review 2] Q1 and Q3; no evidence yet that another reader is better [not measured] | Shared blind spots remain (risk R2) |
| AD-34 | Whole dollars and "no allocation without a delivery" are labelled policy, not published rules; S1 loses the delivery clause (now `UNSUPPORTED_PRIMARY`) | Hard rules with a "worked plans" source (v2) | [review 2] claims table and Q8; principle 6; all budgets and caps are integers [measured] | None on the data |
| AD-35 | Batching is part of the design: parallel reads, one call for obligations, one call for disputes, test preview in `check_plan`; budgets count model turns | Serial tool steps (v2) | [review 2] Q6: 14 serial turns for a hard case, 19 with repairs [reviewer estimate] | Needs parallel tool calls in the adapter (checked by `probe`) |
| AD-36 | Evaluator adds independent raw-SQL reconstruction, model-visible payload audit, mutation tests, split by campaign and near-duplicate family | Fixtures and probes only (v2) | [review 2] Q7 | More evaluator work in N14 |

## 2. Human decisions H-1 to H-7 (final)

| # | Direction | Evidence check | Final policy | Flag |
| --- | --- | --- | --- | --- |
| H-1 | NULL scope cap = no explicit scope ceiling | Supported: explicit 0 exists (20 scopes); 18 limit-free NULL scopes sit in plain requests with passing cells [measured]; the reviewer agrees | Rule S4 | **Inference**: no worked sample; 61 allocations depend on it |
| H-2 | Derive `remaining_capacity` semantics | Not dollars (`case_01`: $55 allocated, value 12) [measured]. The formula cannot be tested [review] | 0 blocks (S6). Positive value: sensitivity output and advisory only | **Open in meaning**; no effect on observed rows |
| H-3 | Tie-break by evidence strength, headroom, uncertainty, stable order | **Conflict with the data if applied first** [measured] | Applied only among options equal after all filters (AD-22) | Flagged contradiction, resolved by ordering |
| H-4 | Enforce the allowance when explicitly binding | Never mentioned in requests or worked plans; minimum allowance 220 is above the maximum scored budget 215 [measured] | `available_for_test_usd = budget - rollout`; `TestBudgetCeiling` only from an explicit quote | None |
| H-5 | Accept any legal supported allocation that achieves the objective | Consistent with ties and cap-bound remainders | Verifier checks legality; a gap against a proved optimum under the same `ObjectiveSpec` is an answered notice (AD-27) | Scorer behaviour unknown |
| H-6 | Allow 2025 deliveries when rules permit | 43 cases have only old deliveries; no recency wording [measured] | Usable; age stated; comparability checked | None |
| H-7 | Accuracy first, then cost | Owner direction | AD-21, caches, budgets, measurement gate N17 | Cost is an estimate until N17 |

## 3. Owner decisions (questions as asked in v3; the owner's answers are in section 7)

| # | Decision needed | Options | Recommendation | Needed by |
| --- | --- | --- | --- | --- |
| OD-1 | Primary model and access route | Any model with tool calling, strict output and image input. Keys present by name: `OPENROUTER_API_KEY`, `NVIDIA_API_KEY`, Vertex project variables. No Anthropic, OpenAI or ScaleDown key | A top-tier Claude model through the available OpenRouter key or a direct Anthropic key; confirm by the N17 measurement | G0 |
| OD-2 | ScaleDown API key | Provide `SCALEDOWN_API_KEY`; or run with the advisor off until it exists | Provide the key; the documentation states a free tier | N10 |
| OD-3 | Replacement model for the recovery ladder | None; a second configured model | Configure one, used only after two failed attempts of the primary | G2 |
| OD-4 | Last resort at the submission deadline if a case still fails | Withhold (default); owner-approved exception | Keep the default. Decide only if it happens | N19 |
| OD-5 | Advisor default after the ablation | On; off | Decide from N17 numbers | G3 |
| OD-6 | Treatment of risk R5 (`UNSUPPORTED_PRIMARY` as an answered notice, not a hard rule) | Keep (review-aligned); or make it a hard rule by owner policy | Keep; revisit after N17 if the model funds pending cells | G0 |
| OD-7 | A commit `5f01532` ("Add analysis, architecture and log") exists on `main` and tracks `anantamlab/main`. It was not made in this session. It includes `log.txt` and a `__pycache__` file. `AGENTS.md` says to keep the log out of version control | Leave; untrack `log.txt` and the cache file in a new commit | Owner to decide. Nothing was changed in this session | Before packaging |
| OD-8 | S7 second proof: fund a cell whose secondary is pending when the request authorizes a worst-case bound and the bound passes (AD-23) | Allow (v3 default); settlement only | Allow. The request states the rule and code checks the arithmetic. Affects 3 scored requests with bounding wording [measured count, not a routing rule] | G0 |

## 4. Rejected alternatives (summary)

| Alternative | Why rejected |
| --- | --- |
| Deterministic planner decides, model only writes (candidate A) | Breaks the rulebook; cannot express bespoke clauses; creative compliance decides allocations |
| Several specialist agents (candidate C) | Several deciders; summaries lose provenance; 3 to 5 times the tokens [estimate] on small cases |
| Code-writing agent with a Python sandbox | Weak provenance; large attack surface; replaced by a read-only query tool on the sandbox |
| Greedy allocation in code | Wrong on blocks and reservations [measured]; also a code decision |
| ScaleDown as router or tool gate | Deterministic routing; breaks model autonomy |
| ScaleDown Compress or Summarize on evidence | Evidence must reach the model unchanged |
| OCR as verifier of creative claims | Measured OCR errors |
| Degraded row on failure | Code-made financial decision [review] |
| Vector retrieval | Evidence is found by key; cases are small |

## 5. Corrections recorded in this phase

| Item | Was | Is |
| --- | --- | --- |
| Frame access | "Exact millisecond" (v1, tooling report) | Displayed frame with real presentation time; 33.333 ms spacing [measured] |
| Cache key | "Request hash" | Full digest (AD-19) |
| Capacity formula | Hard rule | Sensitivity output |
| P-EVID | Hard rule | Answered notice with typed funding basis |
| Budget tier from ScaleDown | Present | Removed |
| Media observation cache | Keyed by delivery window (v2) | Removed; pixels by content hash; verdicts never reused [review 2] |
| S7 | Settlement only (v2) | Settlement, or a request-authorized bounded audit [review 2] |
| Whole dollars; delivery required to fund | Hard rules citing worked plans (v2) | Labelled policy; delivery clause moved to `UNSUPPORTED_PRIMARY` |
| Peer attestation | Rejected when windows or events differ (v2) | Rejected when window days differ; justification required when only event names differ |
| Same-date snapshot tie | Higher `report_id` wins (v2) | `contested`; the model records its choice; 0 rows in the data [measured] |
| `fits_deadline` | "Only with a deadline" (v2, ambiguous) | Only with a result deadline from the text or the test terms; not from `decision_deadline` alone [measured] |
| Claim records | Ids written by the model, no creation tool (v2) | Made by code from typed draft fields |
| Unverified placement compliance | Answered notice `UNVERIFIED_COMPLIANCE` (v3) | Hard violation; only `compliant` funds (v3.1) |
| Prose numbers | Advisory against the whole ledger (v3); this contradicted principle 5 | Hard check against the plan's bound set (v3.1) |
| Whole dollars | Listed under "always hard" with the sentence "removes no legal plan" (v3) | Solver search unit only; a plan with cents is legal; the search loses no optimum on the data (v3.1) |
| Correction budget | 3 rounds but 3 reserved turns (v3) | 2 rounds; reserved turns = 1 + rounds (v3.1) |
| Rollout target | "Largest vector" must be reached (v3) | The maximum total `T*` must be reached; every vector with that total passes (v3.1) |
| Validation data | "Held-out" part of the 37 worked plans (v3) | Regression set with a development part and a validation part; no holdout claim (v3.1) |
| Run limits | 600 s, 6 workers, cost cap 0, 12 + 6 + 3 turns (v3); stress bound 14 hours | 240 s, 10 workers, non-zero caps, 8 + 3 turns (v3.1); stress bound 3.3 hours |
| DAG sizes | Days per node (v3) | Hours, staged build (`implementation_dag.md` section 7) |

## 6. Process record

Design, Compare, Select, Independent Review, Verify, Refine were done in that order. Files: `candidate_architectures.md`, `tooling_report.md`, `review_packet.md` (as sent), `independent_review.md` and `independent_review_astra_raw.md` (genuine response), `review_resolution.md`, `final_architecture.md`, `implementation_dag.md`, this file, and `investigation/inv_01` to `inv_08`. A second independent review was added at the owner's request: `review_packet_v2.md` (as sent), `independent_review_astra63_raw.md` (genuine response of Astra 6.3), verification in `investigation/inv_09`, resolution in `review_resolution.md` Part B, and v3 of `final_architecture.md`. The second reviewer did not see the first review.
Not done, by instruction: no production agent, no scored prediction, no case-specific rule, no change under `dataset/`.
Owner review (2026-12-12): the owner approved the direction of v3, gave nine concerns and decided OD-1 to OD-8, H-1 and H-2. Assessment and resolution: `owner_feedback_resolution.md`. Measurement: `investigation/inv_10_owner_feedback.py`. No third independent review was requested: two exist, and the owner asked for deliberation in proportion to the remaining time.

## 7. Owner decisions received on 2026-12-12

| # | Owner decision | Status | Still needed |
| --- | --- | --- | --- |
| OD-1 | The primary model and provider stay configurable through the unified interface. The model is named separately | Decided | Model name and key, no later than hour 4 of the plan |
| OD-2 | ScaleDown credentials through environment variables | Decided | The key in `SCALEDOWN_API_KEY` |
| OD-3 | A configurable replacement model with the same capability requirements | Decided | Optional: name of the replacement model |
| OD-4 | A complete, verified baseline early, kept as the submission contingency | Decided (AD-46) | |
| OD-5 | Advisor on by default; contribution measured by ablation | Decided | |
| OD-6 | Weak primary evidence funds only through relevant qualifying evidence or an explicitly permitted, grounded forecast | Decided. Equal to the `FundingBasis` rule of v3 | |
| OD-7 | Keep the complete transcript. Inspect the unexpected commit. No destructive Git operation, no history rewrite | Done (section 9) | Two housekeeping choices in section 9 |
| OD-8 | Approved: a request-authorized worst-case bound can establish secondary compliance when code verifies it. Pending observation and mathematical proof stay separate | Decided (AD-23) | |
| H-1 | Approved as a configurable inference: NULL cap = no explicit scope ceiling | Decided (`policy.null_scope_cap`) | |
| H-2 | Positive `remaining_capacity` is not a monetary cap without supporting evidence | Decided. Equal to S6 and the sensitivity output of v3 | |

## 8. Architecture decisions after the owner review (v3.1)

| # | Decision | Alternatives considered | Reason | Trade-off |
| --- | --- | --- | --- | --- |
| AD-37 | A mandatory placement requirement is established only by the verdict `compliant`; `inconclusive` blocks funding. Principle 9 | Answered notice (v3) | 20 of 20 scored placement requests use mandatory wording [measured]; S7 already treats an unestablished limit as a hard stop; "Leave unsupported spending unallocated" [doc] | A vision miss causes abstention, the safer error |
| AD-38 | `LinearAllocationConstraint` for numeric clauses; `binding_unrepresented` needs a `satisfied` judgment; its rate is reported | Flag only (v3); a new type per clause form | One generic kernel covers caps, exclusions, shares, minimum spend and ratios, and replaces three enforcement paths | A non-numeric clause is still checked only by the model and the rubric (risk R14) |
| AD-39 | Prose numbers: hard check against the plan's bound set; subject notice after measurement | Advisory against the whole ledger (v3); prose rendered by code | v3 contradicted principle 5; a number of another ad or snapshot passed; the model keeps the text | Sentence meaning is not checked by code (risk R18) |
| AD-40 | The verifier accepts amounts with cents; whole dollars are the solver search unit | Whole dollars as a hard rule (v3) | No published source; 0 budgets, caps, limits or unit prices with cents [measured], so the unit loses no optimum on the data | None |
| AD-41 | `max_correction_rounds = 2`; reserved turns = 1 + rounds (derived) | 3 rounds with 3 reserved turns (v3); 4 reserved turns | One number; more rounds only through the resume step, from the shared budget | A third correction in one attempt is not available |
| AD-42 | `RolloutTarget` compares the total on the covered cells with the exact maximum `T*`; every vector with that total passes | Compare with one largest vector (v3) | 396 of 500 scored cases have several vectors with the same maximum total [measured]; H-5 | The split is decided by the objective, not by this rule |
| AD-43 | The 37 worked plans are a regression set (development part, validation part); no holdout claim; generalization evidence from fixtures, mutations, probes and label-free run numbers | A "held-out" split (v3) | All 37 plans and the text of the 500 requests were analysed in Phase 1 and Phase 2 | No pristine labelled data exists |
| AD-44 | Staged build: baseline profile B0, then measured AutoResearch steps, then freeze and final run. Build merges: 8 tools, 6 enforcement kernels, one coverage table keyed by source unit, claim records computed at verification, 3-step recovery ladder | Build all of v3 before the first run | The DAG sizes sum to about 15 to 20 working days [arithmetic]; the window is 22 hours | Components that fail their measurement stay off in the submission |
| AD-45 | Hard limits per case from the first run (8 + 3 turns, 240 s, token and money caps above zero, 10 workers); no full run before the 37-sample measurement | Limits set after measurement, cost cap 0 (v3) | v3 stress bound 14 hours and about 80 calls per case in the worst case [arithmetic] | A hard case can reach the limit and go to the recovery ladder |
| AD-46 | The baseline full run is frozen as the contingency set (CSV, traces, reports, configuration digest, Git tag) and is never overwritten. A failed case still gets no code-made row | Withhold everything when one case fails at the deadline | OD-4; AD-17 stays | The contingency set has baseline quality |

## 9. Inspection of the unexpected commit and of the repository state (OD-7)

Read-only inspection on 2026-12-12. Nothing was rewritten, reset, rebased or force-pushed.

| Item | Finding |
| --- | --- |
| Commit `5f01532` "Add analysis, architecture and log" | A normal local commit in the submission checkout at 19:08:33 +05:30 (reflog: `commit`). Author and committer are the owner's Git identity. Parent: `44cc3a7`, the head of the organisers' repository. It was not made by the Phase 2 design session |
| Content of `5f01532` | Phase 1 deliverables under `analysis/`, the first two files of `architecture/investigation/`, `log.txt`, and 3 Python bytecode files (`__pycache__/*.pyc`) |
| Dataset and rulebook | `git diff 44cc3a7 anantamlab/main -- dataset AGENTS.md README.md SUBMISSION.md problem_statement.md agent_trace_instructions.md` is empty. The dataset and the challenge documents are unchanged |
| Credentials | A pattern scan of every tracked text file outside `dataset/` finds no key, token, password or e-mail address |
| Personal data | The local Windows user name appears inside file paths in `log.txt` and in the three review files. The project repository is private. To be redacted in the staged submission copies if the owner wants it |
| Later history | `d598786` is the owner's merge of pull request 1. `ca68447` changed the Phase 1 entry of `log.txt` in place on GitHub. `a7586f1` appended the Phase 2 prompts and replies to `log.txt` on `main` at the owner's request |
| Two transcript copies | The copy on GitHub (`anantamlab/main`) holds the verbatim prompts and replies; one earlier entry was edited in place. The local `log.txt` beside `AGENTS.md` is append-only and holds the correction as a new entry. Both are kept. The local file is the transcript for the submission |
| Local checkout | The submission checkout is on `main` at `5f01532`, 5 commits behind `anantamlab/main`. Its untracked architecture files are byte-identical to the files on `anantamlab/main`. Only `log.txt` differs |

Open housekeeping choices for the owner (no action taken):
1. `AGENTS.md` says: "Keep the log, staged traces, and generated submission files out of version control." `log.txt` is tracked in the project repository. Options: keep it (private repository, owner's choice so far), or stop tracking it with a new commit (`git rm --cached log.txt`; the history stays).
2. Three `.pyc` files are tracked. Recommended: stop tracking them with a new commit. They must not go into `code.zip`.
