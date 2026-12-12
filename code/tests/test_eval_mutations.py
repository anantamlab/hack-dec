"""Track E: every seeded one-change mutation of a worked plan fails with its named check;
metamorphic alternatives pass the hard checks."""
from __future__ import annotations

import csv
from pathlib import Path

import pytest

from evaluation.data import DatasetView
from evaluation.harness import CaseFacts, allocation_match, cell_key, evaluate_case, parse_json_cell, read_output, to_frac
from evaluation.mutations import ALTERNATIVES, MUTATORS, generate

DS = Path(__file__).resolve().parents[2] / "dataset"
WORKED_ONLY = set(MUTATORS) - {"announced_limit_used"}  # no worked plan has an announced limit (fixture covers it)


@pytest.fixture(scope="module")
def setup():
    view = DatasetView(DS)
    with open(DS / "sample_marketing_requests.csv", encoding="utf-8", newline="") as f:
        reqs = list(csv.DictReader(f))
    _, rows, _ = read_output(DS / "sample_output.csv")
    return view, reqs, {r["case_id"]: r for r in rows}


@pytest.fixture(scope="module")
def mutations(setup):
    view, reqs, rows = setup
    return generate(view, reqs, rows, per_mutator=3)


def test_every_worked_mutator_has_a_site(mutations):
    assert WORKED_ONLY <= {m.name for m in mutations}


def test_each_mutation_fails_with_its_code(setup, mutations):
    view, reqs, _ = setup
    by = {r["case_id"]: r for r in reqs}
    misses = []
    for m in mutations:
        ev = evaluate_case(view, by[m.case_id], m.row, oracle=False)
        got = [v.code for v in ev.mechanical_failures]
        if m.expected_code not in got:
            misses.append((m.name, m.case_id, got))
    assert misses == []


@pytest.mark.parametrize("name", sorted(ALTERNATIVES))
def test_alternatives_pass_hard_checks(setup, name):
    view, reqs, rows = setup
    n = 0
    for req in reqs:
        facts = CaseFacts(view, req)
        alt = ALTERNATIVES[name](facts, dict(rows[req["case_id"]]))
        if alt is None:
            continue
        ev = evaluate_case(view, req, alt)
        assert ev.mechanical_failures == [], (req["case_id"], [v.code for v in ev.mechanical_failures])
        n += 1
        if name == "equal_objective_swap":
            plan = {cell_key(a): to_frac(a["allocation_usd"]) for a in parse_json_cell(alt["allocations_json"])}
            ref = {cell_key(a): to_frac(a["allocation_usd"])
                   for a in parse_json_cell(rows[req["case_id"]]["allocations_json"])}
            assert allocation_match(facts, plan, ref) == "equivalent"
    if name == "cents":
        assert n >= 30
