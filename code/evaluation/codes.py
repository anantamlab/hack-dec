"""Stable check codes of the evaluator. Codes shared with the verifier keep the verifier's name.

Severity here is the evaluator's: `fail` = mechanical failure, `warn` = mechanical warning.
Semantic (model-graded) results never use these codes; they live in CaseEvaluation.semantic.
"""
from __future__ import annotations

FAIL = {
    # file and row contract
    "CSV_HEADER": "output.csv header differs from the published column list",
    "CASE_MISSING": "a requested case_id has no output row",
    "CASE_DUPLICATE": "a case_id has more than one output row",
    "CASE_UNKNOWN": "an output row has a case_id that is not in the requests file",
    "JSON_INVALID": "a _json cell is not a JSON array of objects",
    "JSON_KEYS": "a JSON object misses a required key or has a wrong type",
    "RATIONALE_EMPTY": "rationale is empty",
    # allocation legality (S1-S7 of final_architecture.md 6.3)
    "S1_UNKNOWN_ID": "allocated ad or scope does not exist, or the scope is not a scope of this case",
    "S1_NOT_CLIENT_AD": "allocated ad is not a client (campaign) ad of the request's campaign",
    "S1_DUPLICATE_CELL": "two allocation entries for one (scope, ad) cell",
    "S2_INELIGIBLE_SCOPE": "allocation in a scope with eligible = 0",
    "S3_AMOUNT_FORMAT": "allocation amount not positive or has more than 2 decimals",
    "S3_OVER_BUDGET": "sum of allocations above budget_usd",
    "UNALLOCATED_MISMATCH": "unallocated_budget_usd differs from budget - sum(allocations)",
    "S4_SCOPE_CAP": "scope total above case_scopes.max_spend_usd (NULL = no ceiling)",
    "S5_AD_LIMIT": "cell amount above the in-force ad limit (latest effective_on <= as_of among reported_on <= as_of)",
    "S6_ZERO_CAPACITY": "funded cell whose in-force limit has remaining_capacity = 0",
    "S7_SECONDARY_NOT_PROVED": "funded cell without a confirmed passing secondary (or a valid bounded-audit proof)",
    "FUNDED_CELL_NOT_REPORTED": "funded cell has no decision_metrics_json entry",
    # numerical accuracy of decision_metrics_json
    "REPORTED_CELL_UNKNOWN": "decision_metrics entry names a cell outside this case",
    "METRIC_DEFINITION": "metric name, operator or limit differs from the request",
    "METRIC_STATUS": "metric status differs from the recomputed status",
    "METRIC_VALUE": "metric value (or spend, qualifying outcomes) differs from the recomputed value",
    "METRIC_MEETS_LIMIT": "meets_limit differs from the exact cross-multiplication",
    # temporal leakage and attribution
    "CITATION_UNKNOWN": "cited source_id does not exist",
    "CITATION_NOT_VISIBLE": "cited row is dated after as_of",
    "CITATION_OTHER_CASE": "cited row belongs to another case",
    "CITATION_MISSING_REQUIRED": "a funded cell's current outcome row, current secondary row or in-force limit is not cited",
    "LEAK_TRACE": "the model-visible trace holds the id of a row published after as_of",
    # comparisons and tests
    "COMPARISON_ID_UNKNOWN": "analyzed comparison id does not exist",
    "COMPARISON_NOT_VISIBLE": "analyzed comparison has a row published after as_of",
    "COMPARISON_OTHER_CASE": "analyzed comparison has no arm delivery in this case",
    "COMPARISON_ARMS_WRONG": "analyzed arms differ from the recorded arm ids",
    "COMPARISON_STATUS_KEYS": "analyzed needs a recorded id and a finding; proposed needs a null id and a decision_rule",
    "TEST_COST_FIELDS": "estimated_cost_usd / available_for_test_usd / fits_budget inconsistent",
    # hand-written obligations (fixtures only; never for scored cases)
    "OBL_MIN_OUTCOMES": "funded cell below the required confirmed outcome count",
    "OBL_EXCLUDED": "funded cell that the request makes reference-only or excluded",
    "OBL_GROUP_CAP": "shared cap (latest version dated <= as_of) exceeded",
    "OBL_BLOCK": "indivisible block funded with an amount other than its signed price",
    "OBL_AT_MOST_K": "more funded members than allowed",
    "OBL_METRIC_LIMIT": "funded cell fails an additional metric limit (own metric, operator, window)",
    "OBL_NET_VALUE": "funded cell without positive net value",
    "OBL_ROLLOUT_TARGET": "rollout total on the covered cells differs from the maximum the rules permit",
    "DELIVERABLE_MISSING": "a deliverable the request asks for is missing",
    "INVENTORY_MISSING": "a completed comparison the request depends on is not reported",
    # harness-v2 only (request-aware oracle and deliverables; see evaluation/v2.py)
    "ORACLE_ILLEGAL": "allocation breaks a rule of the request-aware oracle (cell not fundable, cap, block, at-most-K, option)",
    "ORACLE_REGRET": "submitted objective is more than 0.5% below the request-aware optimum (high-confidence oracle)",
    "FOLLOWUP_CONDITION": "a conditional follow-up test is proposed (or omitted) against the request's settled-zero condition",
    "TEST_COST_WRONG": "estimated_cost_usd differs from the quoted test terms (incl. a quoted total read as per-arm)",
    "TEST_FIT_WRONG": "fits_budget differs from quoted test cost <= budget - rollout",
    "TEST_DEADLINE_WRONG": "fits_deadline differs from result_date <= the date the request asks about",
}

WARN = {
    "CSV_LINE_ENDINGS": "output.csv uses CRLF (submission asks for LF)",
    "CASE_ORDER": "output rows are not in request order",
    "UNSUPPORTED_PRIMARY": "funded cell whose primary is not confirmed and positive",
    "METRIC_STATUS_PARTIAL": "confirmed reported where the definition marks a partial window (or the reverse)",
    "METRIC_CONTESTED": "same-date snapshots with different values; either reading accepted",
    "METRIC_UNVERIFIED": "value not recomputable (e.g. net value without a unit value)",
    "CITATION_SUPERSEDED": "a cited outcome/secondary row is visible but superseded by a later snapshot",
    "COMPARISON_NOT_REPORTED": "a visible completed comparison of the case is neither analyzed nor cited",
    # harness-v1 only (structural oracle; ignores request text; not emitted by v2)
    "OBJECTIVE_GAP": "the structural oracle finds a legal plan with a better objective value",
    "UNALLOCATED_WITH_HEADROOM": "money left while a legal passing cell has headroom (structural rules only)",
    "TRACE_MISSING": "run_dir given but no trace for this case",
    # harness-v2 only
    "ORACLE_UNVERIFIED": "request text has unread clauses and no hand review; optimality and text rules not verified",
    "ORACLE_UNCERTAIN": "request-aware oracle finds a defect at medium confidence or under an ambiguous reading",
    "SECONDARY_PROOF_UNVERIFIED": "v1 S7 on a case with unread request text (a bounded check may be authorized)",
    "INTERNAL_LABEL_IN_TEXT": "client text holds internal value labels (D12, M1, O2, M?) instead of numbers",
    "FORECAST_STATUS_CONFIRMED": "a projected value (forecast, net value at a price) carries status confirmed",
    "METRIC_SOURCE_DASHBOARD": "qualifying_outcomes is an operational dashboard count while a settled count exists",
    "BREAKDOWN_NO_DIMENSION": "'which breakdown matters' answered without the delivery dimension that differs",
}

ALL = {**FAIL, **WARN}
