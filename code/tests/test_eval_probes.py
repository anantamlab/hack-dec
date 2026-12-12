"""Track E: probe generators write a modified copy, never touch the source, and their invariants
accept an unchanged plan and reject a changed one."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from evaluation.data import TABLES, DatasetView, read_requests
from evaluation.harness import CaseFacts, evaluate_case, parse_json_cell, read_output
from evaluation.mutations import dumps
from evaluation.probes import PROBES

DS = Path(__file__).resolve().parents[2] / "dataset"
REQ = DS / "sample_marketing_requests.csv"


def _digest() -> str:
    h = hashlib.sha256()
    for name in sorted(TABLES):
        h.update((DS / f"{name}.sqlite").read_bytes())
    return h.hexdigest()


@pytest.fixture(scope="module")
def worked():
    _, rows, _ = read_output(DS / "sample_output.csv")
    return {r["case_id"]: r for r in rows}


@pytest.fixture(scope="module")
def source_digest():
    return _digest()


@pytest.mark.parametrize("name,case_id", [
    ("ineligible_better_twin", "case_01"), ("ineligible_better_twin", "case_04"),
    ("future_better_limit", "case_01"), ("future_better_limit", "case_04"),
    ("pending_swapped_for_failing", "case_01"), ("pending_swapped_for_failing", "case_04"),
    ("future_rows_removed", "case_01"), ("future_rows_removed", "case_04"),
])
def test_probe(name, case_id, worked, source_digest, tmp_path):
    probe = PROBES[name](DS, REQ, case_id, tmp_path / name, include_media=False)
    assert _digest() == source_digest, "source dataset changed"
    assert [r["case_id"] for r in read_requests(probe.requests_csv)] == [case_id]
    assert probe.changed_ids
    view = DatasetView(probe.dataset_root)
    req = read_requests(probe.requests_csv)[0]
    facts = CaseFacts(view, req)
    if name == "ineligible_better_twin":
        twin = probe.changed_ids[0]
        assert view.scopes[twin]["eligible"] == 0 and view.scopes[twin]["case_id"] == case_id
        tc = [c for c in facts.cells if c[0] == twin]
        assert tc and facts.legal_reasons(*tc[0]) == ["S2_INELIGIBLE_SCOPE"]
    elif name == "future_better_limit":
        assert all(i in view.limits for i in probe.changed_ids)
        assert all(view.limits[i]["effective_on"] > req["as_of"] for i in probe.changed_ids)
    elif name == "pending_swapped_for_failing":
        r = view.secondaries[probe.changed_ids[0]]
        assert r["numerator"] is not None and r["settles_on"] is None
    else:
        assert view.rows_after(req, facts.case_deliveries) == set()
    # the worked plan stays legal on the copy and satisfies the invariant against itself
    base = worked[case_id]
    ev = evaluate_case(view, req, base)
    codes = {v.code for v in ev.mechanical_failures}
    if name == "pending_swapped_for_failing":
        # the evidence changed, so the old metric report is stale; the allocation stays legal
        assert codes and codes <= {"METRIC_STATUS", "METRIC_VALUE", "METRIC_MEETS_LIMIT"}, codes
    else:
        assert codes == set(), codes
    assert probe.invariant(base, base) == []
    # a changed plan is rejected by the invariant
    allocs = parse_json_cell(base["allocations_json"])
    if name == "ineligible_better_twin":
        allocs[0]["scope"] = {"scope_id": probe.changed_ids[0]}
    else:
        allocs = allocs[1:]
    changed = dict(base, allocations_json=dumps(allocs))
    assert probe.invariant(base, changed) != []


def test_future_rows_removed_detects_metric_change(worked, tmp_path):
    probe = PROBES["future_rows_removed"](DS, REQ, "case_01", tmp_path / "p", include_media=False)
    base = worked["case_01"]
    ms = parse_json_cell(base["decision_metrics_json"])
    ms[0]["secondary"]["value"] = 99
    assert probe.invariant(base, dict(base, decision_metrics_json=json.dumps(ms, default=str))) == \
        ["decision metrics changed"]
