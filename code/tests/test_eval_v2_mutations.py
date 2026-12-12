"""harness-v2 mutation tests: seeded defects in B0 dev rows and worked (gold) rows must be caught;
legal alternatives must not be flagged. Rows: tests/data/b0_v1_subset.json (B0 dev cases only, plus
case_642 which is not mutated) and dataset/sample_output.csv."""
from __future__ import annotations

import copy
import csv
import json
from fractions import Fraction
from pathlib import Path

import pytest

from evaluation import v2
from evaluation.data import DatasetView
from evaluation.harness import Collector, evaluate_case

ROOT = Path(__file__).resolve().parents[2]
DS = ROOT / "dataset"
FIX = json.loads((Path(__file__).resolve().parent / "data" / "b0_v1_subset.json").read_text(encoding="utf-8"))
DEV_ROWS = {c: v["row"] for c, v in FIX["cases"].items() if c != "case_642"}


def _csv(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


REQ = {r["case_id"]: r for r in _csv(DS / "marketing_requests.csv")}
SREQ = {r["case_id"]: r for r in _csv(DS / "sample_marketing_requests.csv")}
GOLD = {r["case_id"]: r for r in _csv(DS / "sample_output.csv")}


@pytest.fixture(scope="module")
def env():
    return DatasetView(DS), v2.V2Context(DS, sealed_dir="")


def run(env, cid, row):
    view, ctx = env
    req = REQ.get(cid) or SREQ[cid]
    byid = REQ if cid in REQ else SREQ
    return evaluate_case(view, req, row, requests_by_id=byid, harness_version=2, v2ctx=ctx)


def codes(ev):
    return {v.code for v in ev.mechanical_failures}, {v.code for v in ev.mechanical_warnings}


def J(row, col):
    return json.loads(row[col] or "[]")


def put(row, col, val):
    row = dict(row)
    row[col] = json.dumps(val)
    return row


def money(x: Fraction) -> float | int:
    return int(x) if x.denominator == 1 else float(x)


# ---------------------------------------------------------------- baselines
@pytest.mark.parametrize("cid", sorted(DEV_ROWS))
def test_dev_rows_never_fail(env, cid):
    assert run(env, cid, DEV_ROWS[cid]).verdict != "fail"


@pytest.mark.parametrize("cid", sorted(GOLD))
def test_gold_rows_clean(env, cid):
    ev = run(env, cid, GOLD[cid])
    assert ev.verdict == "pass", codes(ev)


ROWS = [("dev", c) for c in sorted(DEV_ROWS)] + [("gold", c) for c in sorted(GOLD)]


def base(kind, cid):
    return copy.deepcopy(DEV_ROWS[cid] if kind == "dev" else GOLD[cid])


def funded(row):
    return [a for a in J(row, "allocations_json") if a.get("allocation_usd")]


# ---------------------------------------------------------------- seeded defects
@pytest.mark.parametrize("kind,cid", ROWS)
def test_over_budget_caught(env, kind, cid):
    row = base(kind, cid)
    al = J(row, "allocations_json")
    if not al:
        pytest.skip("no allocation")
    req = REQ.get(cid) or SREQ[cid]
    al[0]["allocation_usd"] = money(Fraction(req["budget_usd"]) + 1)
    row = put(row, "allocations_json", al)
    f, _ = codes(run(env, cid, row))
    assert "S3_OVER_BUDGET" in f or "ORACLE_ILLEGAL" in f


@pytest.mark.parametrize("kind,cid", ROWS)
def test_wrong_unallocated_caught(env, kind, cid):
    row = base(kind, cid)
    row["unallocated_budget_usd"] = str(Fraction(row["unallocated_budget_usd"]) + 10)
    f, _ = codes(run(env, cid, row))
    assert "UNALLOCATED_MISMATCH" in f


@pytest.mark.parametrize("kind,cid", ROWS)
def test_illegal_cell_caught(env, kind, cid):
    """Move all funding to a cell the request-aware oracle marks not fundable."""
    view, ctx = env
    req = REQ.get(cid) or SREQ[cid]
    from evaluation.oracle_v2 import core

    X = core.build_expected(ctx.data, cid, req, ANN=ctx.ann)
    bad = [k for k, why in X["exp"]["cell_info"].items() if why]
    al = funded(base(kind, cid))
    if not bad or not al:
        pytest.skip("no non-fundable cell or no funding")
    ad, scope = bad[0]
    total = sum(Fraction(str(a["allocation_usd"])) for a in al)
    row = put(base(kind, cid), "allocations_json",
              [{"ad_variant_id": ad, "scope": {"scope_id": scope}, "allocation_usd": money(min(total, Fraction(1)))}])
    row["unallocated_budget_usd"] = str(money(Fraction(req["budget_usd"]) - min(total, Fraction(1))))
    f, w = codes(run(env, cid, row))
    assert f & {"ORACLE_ILLEGAL", "S2_INELIGIBLE_SCOPE", "S7_SECONDARY_NOT_PROVED", "S4_SCOPE_CAP", "S6_ZERO_CAPACITY",
                "S5_AD_LIMIT"} or w & {"ORACLE_UNVERIFIED", "ORACLE_UNCERTAIN"}, (f, w)


@pytest.mark.parametrize("kind,cid", ROWS)
def test_money_left_on_table_caught(env, kind, cid):
    """Halve the funded money (unallocated kept consistent): the oracle finds regret."""
    row = base(kind, cid)
    al = J(row, "allocations_json")
    if not funded(row):
        pytest.skip("nothing funded")
    req = REQ.get(cid) or SREQ[cid]
    cut = Fraction(0)
    for a in al:
        amt = Fraction(str(a["allocation_usd"]))
        new = Fraction(int(amt / 2))
        cut += amt - new
        a["allocation_usd"] = money(new)
    al = [a for a in al if a["allocation_usd"]]
    row = put(row, "allocations_json", al)
    row["unallocated_budget_usd"] = str(money(Fraction(row["unallocated_budget_usd"]) + cut))
    ev = run(env, cid, row)
    f, w = codes(ev)
    if ev.metrics.get("v2_verified") == "no":  # unread request text: the provisional regret is a warning
        assert "ORACLE_UNVERIFIED" in w or f & {"ORACLE_ILLEGAL"}, (f, w)
        return
    # a halved indivisible block is illegal rather than suboptimal
    assert f & {"ORACLE_REGRET", "ORACLE_ILLEGAL"} or "ORACLE_UNCERTAIN" in w, (f, w)


@pytest.mark.parametrize("kind,cid", ROWS)
def test_injected_label_caught_quarter_not(env, kind, cid):
    row = base(kind, cid)
    row["rationale"] = row["rationale"] + " Its cost per outcome is lower (D7)."
    assert "INTERNAL_LABEL_IN_TEXT" in codes(run(env, cid, row))[1]
    if kind == "gold":
        alt = base(kind, cid)
        alt["rationale"] = alt["rationale"] + " Review again in Q3 2026 and in H1 FY27."
        assert "INTERNAL_LABEL_IN_TEXT" not in codes(run(env, cid, alt))[1]


@pytest.mark.parametrize("kind,cid", ROWS)
def test_projected_confirmed_caught(env, kind, cid):
    row = base(kind, cid)
    dm = J(row, "decision_metrics_json")
    if not dm:
        pytest.skip("no metrics")
    fc = {"name": "projected qualifying outcomes at $50", "value": 10, "unit": "count", "status": "confirmed"}
    dm[0] = dict(dm[0], forecasts=list(dm[0].get("forecasts") or []) + [fc])
    assert "FORECAST_STATUS_CONFIRMED" in codes(run(env, cid, put(row, "decision_metrics_json", dm)))[1]
    if kind == "gold":  # same entry with the right status is legal
        dm[0]["forecasts"][-1] = dict(fc, status="projected")
        assert "FORECAST_STATUS_CONFIRMED" not in codes(run(env, cid, put(row, "decision_metrics_json", dm)))[1]


def test_b0_projected_to_confirmed(env):
    row = DEV_ROWS["case_518"]
    dm = J(row, "decision_metrics_json")
    for m in dm:  # first repair the real defect, then seed it again on the 'projected' entries
        for f in m.get("forecasts") or []:
            f["status"] = "projected"
    assert "FORECAST_STATUS_CONFIRMED" not in codes(run(env, "case_518", put(row, "decision_metrics_json", dm)))[1]
    dm[0]["forecasts"][0]["status"] = "confirmed"
    assert "FORECAST_STATUS_CONFIRMED" in codes(run(env, "case_518", put(row, "decision_metrics_json", dm)))[1]


def test_dashboard_count_caught_signed_count_not(env):
    row = DEV_ROWS["case_323"]
    assert "METRIC_SOURCE_DASHBOARD" in codes(run(env, "case_323", row))[1]
    dm = J(row, "decision_metrics_json")
    for m in dm:
        if m.get("qualifying_outcomes") == 27:
            m["qualifying_outcomes"] = 13
    assert "METRIC_SOURCE_DASHBOARD" not in codes(run(env, "case_323", put(row, "decision_metrics_json", dm)))[1]


@pytest.mark.parametrize("cid", ["case_91", "case_50", "case_88"])
def test_doubled_test_cost_caught(env, cid):
    row = DEV_ROWS[cid]
    assert not codes(run(env, cid, row))[0] & {"TEST_COST_WRONG", "TEST_FIT_WRONG"}
    cm = J(row, "comparisons_json")
    p = next(c for c in cm if c.get("status") == "proposed")
    p["estimated_cost_usd"] = 2 * p["estimated_cost_usd"]
    f, _ = codes(run(env, cid, put(row, "comparisons_json", cm)))
    assert "TEST_COST_WRONG" in f


def test_fit_flip_caught(env):
    row = DEV_ROWS["case_88"]
    cm = J(row, "comparisons_json")
    p = next(c for c in cm if c.get("status") == "proposed")
    p["fits_budget"] = not p["fits_budget"]
    assert "TEST_FIT_WRONG" in codes(run(env, "case_88", put(row, "comparisons_json", cm)))[0]


def test_deadline_flip_caught(env):
    row = DEV_ROWS["case_88"]
    cm = J(row, "comparisons_json")
    p = next(c for c in cm if c.get("status") == "proposed")
    p["fits_deadline"] = not p["fits_deadline"]
    assert "TEST_DEADLINE_WRONG" in codes(run(env, "case_88", put(row, "comparisons_json", cm)))[0]


def test_reordered_allocations_not_flagged(env):
    for cid, row in list(DEV_ROWS.items()) + list(GOLD.items()):
        al = J(row, "allocations_json")
        if len(al) < 2:
            continue
        before = codes(run(env, cid, row))
        after = codes(run(env, cid, put(row, "allocations_json", list(reversed(al)))))
        assert before[0] == after[0], cid


# ---------------------------------------------------------------- quoted total read per arm (stub data)
class _Data:
    def __init__(self, reason):
        self.scopes_by_case = {"case_x": [{"scope_id": "scope_x"}]}
        self.del_by_scope = {"scope_x": [{"ad_id": "ad_x", "delivery_id": "delivery_x"}]}
        self.lim_by_key = {("scope_x", "ad_x"): [{"reported_on": "2026-01-01", "reason": reason}]}


class _Ctx:
    def __init__(self, reason):
        self.data = _Data(reason)


TOTALS = ("Both slots attach to this version. Standard costs $28 total, needs 24 assigned users per arm. "
          "Accelerated costs $22 total, needs 16 per arm.")


@pytest.mark.parametrize("est,fits,bad", [(56, False, True), (44, True, True), (28, True, False), (22, True, False)])
def test_quoted_total_doubled(est, fits, bad):
    req = {"case_id": "case_x", "as_of": "2026-02-01", "budget_usd": "100", "question": "", "decision_deadline": ""}
    row = {"allocations_json": json.dumps([{"ad_variant_id": "ad_x", "scope": {"scope_id": "scope_x"}, "allocation_usd": 70}]),
           "comparisons_json": json.dumps([{"status": "proposed", "estimated_cost_usd": est, "fits_budget": fits}])}
    col = Collector()
    v2._test_checks(_Ctx(TOTALS), req, row, col, None, {})
    assert ("TEST_COST_WRONG" in {v.code for v in col.failures}) is bad


def test_limit_text_terms_match_dev_annotations(env):
    _, ctx = env
    assert v2.limit_test_terms(ctx, REQ["case_50"])["per_arm"] == {(Fraction(22), Fraction(6))}
    assert v2.limit_test_terms(ctx, REQ["case_88"])["per_arm"] == {(Fraction(22), Fraction(6))}
    assert v2.limit_test_terms(ctx, REQ["case_426"])["per_arm"] == {(Fraction(23), Fraction(0))}
    assert v2.limit_test_terms(ctx, REQ["case_50"])["totals"] == set()


# ---------------------------------------------------------------- degrade without annotation
@pytest.mark.parametrize("cid", ["case_71", "case_54", "case_82"])
def test_missing_annotation_never_fails(env, cid):
    view, ctx = env
    if cid not in DEV_ROWS:
        pytest.skip("row not in fixture")
    stripped = v2.V2Context.__new__(v2.V2Context)
    stripped.data, stripped.sealed_dir = ctx.data, None
    stripped.ann = {k: v for k, v in ctx.ann.items() if k != cid}
    ev = evaluate_case(view, REQ[cid], DEV_ROWS[cid], requests_by_id=REQ, harness_version=2, v2ctx=stripped)
    assert ev.verdict != "fail"


# ---------------------------------------------------------------- S7 override path forms
@pytest.mark.parametrize("path", ["allocations[0]", "allocations[scope_9|ad_9]"])
def test_s7_override_accepts_both_path_forms(env, monkeypatch, path):
    """A v1 S7 fail on a cell the request-aware oracle proves fundable (for example an authorized
    worst-case check) is removed, whatever the path form of the S7 violation."""
    _, ctx = env
    row = {"allocations_json": json.dumps([{"ad_variant_id": "ad_9", "scope": {"scope_id": "scope_9"},
                                             "allocation_usd": 10}]),
           "rationale": "", "comparisons_json": "[]", "creative_recommendations_json": "[]",
           "decision_metrics_json": "[]", "evidence_refs_json": "[]"}
    res = {"parse_status": "full", "verdict": "correct", "confidence": "high", "legality_violations": [],
           "regret": 0, "regret_pct": 0, "optimal_value": 1, "submitted_value": 1, "optimal_allocations": []}
    X = {"exp": {"blocks": None, "cell_info": {("ad_9", "scope_9"): []}}}
    monkeypatch.setattr(v2.OC, "run_case", lambda *a, **k: (res, X))
    monkeypatch.setattr(v2, "_test_checks", lambda *a, **k: None)
    col = Collector()
    col.fail("S7_SECONDARY_NOT_PROVED", "secondary pending", path)
    info = {}
    v2._apply(ctx, dict(next(iter(REQ.values())), case_id="case_x"), row, col, info)
    assert "S7_SECONDARY_NOT_PROVED" not in {v.code for v in col.failures}
    assert info.get("v1_overridden") == ["S7 ad_9|scope_9"]
