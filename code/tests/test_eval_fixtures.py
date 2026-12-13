"""Track E: synthetic fixtures for the unseen clause families.

Legal plans pass, illegal plans fail with their expected code, and the hand-computed numbers in
expected.json equal the evaluator's independent recomputation. The committed fixtures equal a fresh
build (reproducible generator)."""
from __future__ import annotations

import json
import sqlite3
from fractions import Fraction
from pathlib import Path

import pytest

from evaluation.data import DatasetView, read_requests
from evaluation.fixtures.build_fixtures import FIXTURES, build
from evaluation.harness import (
    CaseFacts, allocation_match, binding_group_cap, bounded_audit, cell_key, evaluate_case, evaluate_rows,
    max_total, parse_json_cell, projection_floor, solve_oracle, to_frac,
)
from evaluation.mutations import ALTERNATIVES, generate

ROOT = Path(__file__).resolve().parents[1] / "evaluation" / "fixtures"
UNSEEN = {"min_evidence", "reference_extract", "shared_cap", "audited_floor", "block_projection",
          "draft_creative_question"}
EXTRA = {"bounded_audit", "rollout_before_test", "swapped_contribution", "superseded_citation",
         "omitted_comparison"}


def load(name):
    fx = ROOT / name
    exp = json.loads((fx / "expected.json").read_text(encoding="utf-8"))
    view = DatasetView(fx)
    reqs = {r["case_id"]: r for r in read_requests(fx / "requests.csv")}
    return fx, exp, view, reqs


def _obl(exp, plan):
    return exp["obligations"].get(plan["case_id"]) if plan.get("use_obligations", True) else None


def test_fixture_set_is_complete():
    assert UNSEEN | EXTRA == set(FIXTURES)
    for name in FIXTURES:
        fx = ROOT / name
        for f in ("ab_tests", "ad_limits", "ads", "case_scopes", "delivery_report", "outcome_reports",
                  "secondary_reports", "video_segment_metrics"):
            assert (fx / f"{f}.sqlite").is_file(), (name, f)
        assert (fx / "requests.csv").is_file() and (fx / "campaign_briefs").is_dir()
        exp = json.loads((fx / "expected.json").read_text(encoding="utf-8"))
        assert exp["legal_plans"] and exp["illegal_plans"] and exp["expected_numbers"]


def _dump(fx: Path) -> dict:
    out = {"expected": json.loads((fx / "expected.json").read_text(encoding="utf-8")),
           "requests": read_requests(fx / "requests.csv")}
    for db in sorted(fx.glob("*.sqlite")):
        con = sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)
        out[db.name] = sorted(map(tuple, con.execute(f"select * from {db.stem}")), key=repr)
        con.close()
    return out


def test_generator_reproduces_committed_fixtures(tmp_path):
    build(tmp_path)
    for name in FIXTURES:
        assert _dump(tmp_path / name) == _dump(ROOT / name), name


@pytest.mark.parametrize("name", sorted(FIXTURES))
def test_legal_plans_pass(name):
    _, exp, view, reqs = load(name)
    for p in exp["legal_plans"]:
        ev = evaluate_case(view, reqs[p["case_id"]], p["row"], obligations=_obl(exp, p))
        assert ev.mechanical_failures == [], (p["name"], [(v.code, v.message) for v in ev.mechanical_failures])
        warn = {v.code for v in ev.mechanical_warnings}
        assert warn == set(p.get("expected_warnings", [])), (p["name"], warn)


@pytest.mark.parametrize("name", sorted(FIXTURES))
def test_illegal_plans_fail_with_code(name):
    _, exp, view, reqs = load(name)
    for p in exp["illegal_plans"]:
        ev = evaluate_case(view, reqs[p["case_id"]], p["row"], obligations=_obl(exp, p))
        assert p["expected_code"] in [v.code for v in ev.mechanical_failures], \
            (p["name"], [v.code for v in ev.mechanical_failures])


@pytest.mark.parametrize("version", [1, 2])
@pytest.mark.parametrize("name", sorted(FIXTURES))
def test_evaluate_rows_on_fixture_csv(name, version, tmp_path):
    """The file-level path works on fixture datasets (legal plans written as an output.csv).

    v1 applies the fixture obligations and passes every legal plan. v2 cannot read the fixture
    request sentences (no hand review): it must never fail a legal plan, only warn (unverified)."""
    import csv

    from orchestrate.contracts.plan import OUTPUT_COLUMNS

    fx, exp, view, _ = load(name)
    rows = {}
    for p in exp["legal_plans"]:
        if p.get("use_obligations", True):
            rows.setdefault(p["case_id"], p["row"])
    out = tmp_path / "output.csv"
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=OUTPUT_COLUMNS, lineterminator="\n")
        w.writeheader()
        for r in read_requests(fx / "requests.csv"):
            w.writerow(rows[r["case_id"]])
    res = evaluate_rows(fx, fx / "requests.csv", out, obligations=exp["obligations"], view=view,
                        harness_version=version)
    if version == 1:
        assert [r.verdict for r in res] == ["pass"] * len(res)
    else:
        assert all(r.verdict != "fail" for r in res), [(r.case_id, [v.code for v in r.mechanical_failures]) for r in res]
        allowed = {"ORACLE_UNVERIFIED", "SECONDARY_PROOF_UNVERIFIED"}
        assert {v.code for r in res for v in r.mechanical_warnings} <= allowed


def _cell(facts, key):
    ad, scope = key.split("@")
    return facts.cell(scope, ad)


def _facts(name, case_id=None):
    _, exp, view, reqs = load(name)
    cid = case_id or next(iter(reqs))
    return CaseFacts(view, reqs[cid], exp["obligations"].get(cid)), exp


def test_numbers_min_evidence():
    facts, exp = _facts("min_evidence")
    n = exp["expected_numbers"]
    for k, v in n["cost_per_outcome"].items():
        c = _cell(facts, k)
        assert c.spend / c.outcomes == v
    for k, v in n["confirmed_outcomes"].items():
        assert _cell(facts, k).outcomes == v
    assert solve_oracle(facts)["total"] == n["legal_total_usd"]


def test_numbers_reference_and_oracle():
    facts, exp = _facts("reference_extract")
    for k, v in exp["expected_numbers"]["cost_per_outcome"].items():
        c = _cell(facts, k)
        assert c.spend / c.outcomes == v
    best = solve_oracle(facts)
    legal = exp["legal_plans"][0]["row"]
    plan = {cell_key(a): to_frac(a["allocation_usd"]) for a in parse_json_cell(legal["allocations_json"])}
    assert best["allocations"] == plan


def test_numbers_shared_cap():
    facts, exp = _facts("shared_cap")
    n = exp["expected_numbers"]
    ob = exp["obligations"]["case_903"][0]
    assert binding_group_cap(ob, facts.as_of) == n["binding_shared_cap_usd"]
    best = solve_oracle(facts)
    assert best["total"] == n["max_total_usd"] and best["value"] == Fraction(n["projected_outcomes"]).limit_denominator()
    plans = [{cell_key(a): to_frac(a["allocation_usd"]) for a in parse_json_cell(p["row"]["allocations_json"])}
             for p in exp["legal_plans"]]
    assert allocation_match(facts, plans[1], plans[0]) == "equivalent"


def test_numbers_audited_floor():
    facts, exp = _facts("audited_floor")
    n = exp["expected_numbers"]
    for k, v in n["attendance_pct"].items():
        assert _cell(facts, k).secondary_rate == v
    ad, scope = next(iter(n["audited_14d_pct"])).split("@")
    for k, v in n["audited_14d_pct"].items():
        ad, scope = k.split("@")
        c = facts.view.cell(facts.request, scope, ad, metric="audited_completion_rate", window_days=14)
        assert c.secondary_rate == v


def test_numbers_block_projection():
    facts, exp = _facts("block_projection")
    n = exp["expected_numbers"]
    for k, v in n["projection"].items():
        c = _cell(facts, k)
        assert projection_floor(Fraction(n["block_price_usd"][k]), c.spend, c.outcomes) == v
    k = next(iter(n["projection"]))
    assert projection_floor(Fraction(n["block_price_usd"][k]), _cell(facts, k).spend, 228) == \
        n["projection_with_superseded_count"]
    for k, price in n["block_price_usd"].items():
        ad, scope = k.split("@")
        assert facts.ad_limit(scope, ad)[1] == price  # the signed quote is the limit in force


def test_numbers_draft_creative_question():
    _, exp, view, _ = load("draft_creative_question")
    n = exp["expected_numbers"]
    for seg, v in n["cta_clicks_per_100_playbacks"].items():
        s = view.segments[seg]
        assert Fraction(100 * s["cta_clicks"], s["playbacks_at_start"]) == Fraction(v).limit_denominator()
    for seg, v in n["segment_retention"].items():
        s = view.segments[seg]
        assert Fraction(s["playbacks_at_end"], s["playbacks_at_start"]) == Fraction(v).limit_denominator()


def test_numbers_bounded_audit():
    _, exp, view, reqs = load("bounded_audit")
    for cid, n in exp["expected_numbers"].items():
        ob = exp["obligations"][cid][0]
        r = bounded_audit(ob["known"], ob["unresolved"], ob["max_added"], ob["denominator"], "<=", Fraction(2))
        assert (r["best_case_pct"], r["worst_case_pct"], r["tolerated_additional"], r["passes"], r["zero_slack"]) == \
            (n["best_case_pct"], n["worst_case_pct"], n["tolerated_additional"], n["passes"], n["zero_slack"])
        row = view.secondaries[ob["report_id"]]
        assert row["numerator"] is None and row["denominator"] == ob["denominator"]


def test_numbers_rollout_before_test():
    facts, exp = _facts("rollout_before_test")
    n = exp["expected_numbers"]
    ob = exp["obligations"]["case_908"]
    covered = [tuple(c) for c in ob[0]["cells"]]
    assert max_total(facts, covered) == n["rollout_target_usd"]
    terms = ob[1]
    est = terms["arms"] * terms["media_per_arm"] + terms["setup_fee"]
    assert est == n["estimated_cost_usd"]
    assert facts.budget - n["rollout_target_usd"] == n["available_for_test_usd"]
    assert (est <= n["available_for_test_usd"]) == n["fits_budget"]


def test_numbers_swapped_contribution():
    facts, exp = _facts("swapped_contribution")
    for k, v in exp["expected_numbers"]["net_value_usd"].items():
        c = _cell(facts, k)
        assert facts.weight(c) * c.spend == v


def test_numbers_superseded_citation():
    facts, exp = _facts("superseded_citation")
    n = exp["expected_numbers"]
    c = facts.cell(*next(iter(facts.cells)))
    assert c.outcome_rows[0]["report_id"] == n["current_outcome_report"]
    assert facts.view.outcomes[n["future_outcome_report"]]["reported_on"] > facts.as_of


def test_numbers_omitted_comparison():
    facts, exp = _facts("omitted_comparison")
    n = exp["expected_numbers"]
    assert facts.view.visible_comparisons(facts.request, facts.case_deliveries) == n["visible_comparisons"]


def test_fixture_mutations_and_alternatives():
    """Mutations that need dated limits run on fixtures; equal-objective swap passes and is 'equivalent'."""
    _, exp, view, reqs = load("shared_cap")
    rows = {p["case_id"]: p["row"] for p in exp["legal_plans"][:1]}
    muts = [m for m in generate(view, reqs.values(), rows, exp["obligations"]) if m.name == "announced_limit_used"]
    assert muts
    for m in muts:
        ev = evaluate_case(view, reqs[m.case_id], m.row, obligations=exp["obligations"][m.case_id])
        assert "S5_AD_LIMIT" in [v.code for v in ev.mechanical_failures]
    req = reqs["case_903"]
    facts = CaseFacts(view, req, exp["obligations"]["case_903"])
    alt = ALTERNATIVES["equal_objective_swap"](facts, dict(rows["case_903"]))
    assert alt is not None
    ev = evaluate_case(view, req, alt, obligations=exp["obligations"]["case_903"])
    assert ev.mechanical_failures == []
    plan = {cell_key(a): to_frac(a["allocation_usd"]) for a in parse_json_cell(alt["allocations_json"])}
    ref = {cell_key(a): to_frac(a["allocation_usd"]) for a in parse_json_cell(rows["case_903"]["allocations_json"])}
    assert allocation_match(facts, plan, ref) == "equivalent"
