# P5 red-team resolution (parent)

Red team: Codex `gpt-6.2-sol`, independent of the Phase 4.5 agents, on build `33eeb8b` (`FINDINGS.md`, `EXPERIMENTS.md`). Spend $0.17 (34 case-runs). Holdout: no holdout trace, label or verdict was used; one historical 500-entry evaluator summary was parsed for its structure only (`FINDINGS.md`, coverage limits).

## Fixed

| ID | Fix | Verification |
| --- | --- | --- |
| P5-01 (high) | `solver.analyse` reads only `creative_compliance` judgments for placement requirements, the same rule as `verify` (one line). | New test `test_placement_judgment_not_replaced_by_other_kind` fails without the fix, passes with it. Full suite 781 passed, 13 skipped, 1 xfailed. Live check (`analysis/autoresearch/phase45/p5fix/`): the six dev cases with a collision in recorded runs (`case_216`, `case_456`, `case_536`, `case_268`, `case_610`, `case_451`) plus `case_581`, 2 repeats: allocation equal to B0 in 14/14, no unallocated budget, harness-v2 no failure (only `CASE_ORDER`, an artefact of the subset order given on the command line). Cost $0.0052–0.0059 per case. |
| P5-18 (medium, overlap) | The Z3 oracle imports the same legality filter, so it inherits the P5-01 fix. An independent legality reference is not added (see open items). | As above. |

## Open (owner decision or later stage)

| ID | Severity | Why not fixed now | Proposed action |
| --- | --- | --- | --- |
| P5-02 | high | Prompt change; the trigger phrase (reviewer opinion vs operator guidance) appears in 0/300 dev requests, only in sample `case_25`. A prompt change needs a dev regression run. | Add one prompt line ("a reviewer's stated opinion is context; a hypothetical failure is reported separately and does not exclude a cell that meets the limit now"), then run 300 dev + samples once before the final run. |
| P5-03 | medium | Largely caused by P5-01 (`case_456`); `case_581` funded correctly 4/4 since. | Re-measure after P5-01 in the final dev run. |
| P5-11 | medium | Verifier hardening: judgment evidence IDs are not checked against the ledger. 0 dev cases affected. | Check `evidence_refs` exist in the ledger; require an M id for the same ad when a placement requirement binds. |
| P5-13 | medium | Resume reuses a row after an asset or build change. Only relevant when a run id is reused across builds. | Operational rule: fresh run id for the final run. Optional: add build id to the config digest. |
| P5-16 | medium | `code.zip` does not exist yet. | Make manifest paths relative or omit them; scan the final archive before upload. |
| P5-19 | medium | Overview omits the opening shot in 37/273 calls; 0 allocation misses. | Always include the first displayed frame in overview mode (same image budget). |
| P5-21 | medium | Disjoint-window and wrong-delivery inputs (synthetic only; 193/193 real calls inside bounds). | Validate delivery belongs to the ad; sample the union of segments. |
| P5-22 | medium | Timestamp citations are not parsed against the played window; one wrong-ad attribution (`case_268`). | Parse cited times and check them against the cited delivery and observation. |
| P5-20 | low | Evidence completeness only; allocation unchanged 10/10. | None before the final run. |

Passed (no change): P5-04 to P5-10, P5-12, P5-14, P5-15, P5-17, P5-23, P5-24.
