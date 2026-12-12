# Independent audit of baseline B0 (Phase 4)

Subject: `runs/b0-full-muse-01/output.csv` of the main checkout (sha256 `e69edcca...660d`), tag `baseline-b0`, evaluator tag `harness-v1`.
The audit changes nothing under `code/`, `dataset/` or `runs/`. It writes only under `analysis/audit_b0/`.

## Paths (read-only)

- Main checkout: `C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26` (call it `M`)
- Submitted rows: `M/runs/b0-full-muse-01/output.csv`
- Agent traces: `M/runs/b0-full-muse-01/traces/<case_id>.jsonl`
- Dataset: `M/dataset/` (requests, briefs, sqlite files, `media/`, `output_json.md`, the 37 worked plans in `sample_output.csv`)
- Python with sqlite3, pillow and PyAV: `M/code/.venv/Scripts/python.exe`
- Schema notes (may be wrong; check against the data): `M/analysis/schema_map.md`, `M/analysis/metric_catalog.md`, `M/analysis/constraint_catalog.md`

## Independence rules

1. Do not read `M/code/evaluation/`, `M/code/orchestrate/`, any `evaluation.*` or `usage*` file, or `contingency_b0.json`. Do not read evaluator verdicts.
2. For each case, write your expected decision (step A) before you open the submitted row, the trace or any agent text (step B).
3. Read the agent trace only after step B, and only to find the root cause of a defect you already found.
4. Build every expectation from the request row, the brief, the sqlite rows, the `as_of` cutoff and the media. Cite the row ids you used.

## Decision rules to reconstruct (from the problem statement and data)

- Evidence visible at `as_of` only (publication or effective dates after `as_of` are invisible; use the latest visible snapshot of each series; the limit version in force at `as_of`).
- Fund only eligible client scopes and client ads; never peers. Respect budget, scope spend limits, ad limits, shared caps, block prices, at-most-K clauses, minimum confirmed-outcome clauses, audited floors, net-value positivity and any other request-text clause.
- Primary metric per the `objective` and `success_event`; secondary limit `secondary_metric secondary_operator secondary_limit_pct` with its underlying counts and review window; pending or partial evidence is not a confirmed pass unless the request authorizes a bounded check.
- Leave money unallocated when no further legal, supported funding exists. `unallocated_budget_usd` = budget minus rollout allocations.
- Comparisons: a completed A/B gives element-level credit only when it isolates the element; report both arms and both metrics. A proposed test needs arms, what changes, what is fixed, a decision rule, and cost and timing when the request gives prices or dates.
- Deliverables: everything the question explicitly asks (named ad, projection, test cost and fit, brief for a new creative, timestamps or window bounds, claims allowed or not).

## Objective and regret

Write the objective as a formula. Write the feasible allocation space (cells, per-cell caps, coupled caps, blocks, integrality). Compute the optimum when it is determinable (greedy is optimal for a linear objective with independent per-cell caps; use enumeration or an exact LP/ILP otherwise). Regret = optimal objective value minus submitted objective value, in the objective's own unit and as a percent. A trade-off is justified only when a stated clause or a real evidence gap supports it.

## Classification (one per finding)

- `decision_error`: the allocation is illegal, misses a binding obligation, is suboptimal without justification (regret > 0 beyond rounding), funds an unsupported cell, or a mandatory deliverable that answers the question is missing or wrong.
- `minor_defect`: wrong number, citation or wording that does not change the allocation or the asked answer.
- `justified`: deviates from a naive optimum for a reason the evidence supports.
- `ambiguous`: the request or the data permits more than one reading; give both readings and the decision under each.

Per case `overall` is one of `correct`, `minor_defect`, `decision_error`, `ambiguous` (worst finding wins, `ambiguous` only when it decides the outcome).

## Output per case (`analysis/audit_b0/<your-dir>/<case_id>.json`)

```json
{
  "case_id": "case_N", "reviewer": "<id>",
  "expected": {
    "objective_formula": "...", "binding_constraints": ["..."],
    "feasible_space": "...", "optimal_allocations": [{"ad_id": "", "scope_id": "", "amount_usd": 0}],
    "optimal_value": 0, "optimality": "proved|heuristic|ambiguous",
    "expected_unallocated_usd": 0, "required_deliverables": ["..."], "key_evidence": ["row ids"]
  },
  "submitted": {"allocations": [], "unallocated_usd": 0, "objective_value": 0},
  "checks": {
    "allocation_legality": "pass|fail|ambiguous",
    "objective": {"status": "optimal|suboptimal|ambiguous", "regret": 0, "regret_pct": 0, "justified": false},
    "unallocated": "legitimate|missed_opportunity|overspent|n/a",
    "metric_accuracy": "pass|fail|n/a", "creative_interpretation": "pass|fail|n/a",
    "comparison_validity": "pass|fail|n/a", "evidence_attribution": "pass|fail|n/a",
    "deliverables": "pass|fail|n/a"
  },
  "findings": [{"class": "decision_error|minor_defect|justified|ambiguous", "dimension": "...", "detail": "...", "evidence": ["row ids"]}],
  "overall": "correct|minor_defect|decision_error|ambiguous",
  "confidence": "high|medium|low",
  "root_cause": "after trace read, for defects only: general mechanism, not a case-specific rule"
}
```
