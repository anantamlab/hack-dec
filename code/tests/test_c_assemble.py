"""Track C acceptance: assembler re-serialises the 37 worked plans; CSV round trip."""
from __future__ import annotations

import csv
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from orchestrate.assemble import (AssemblyError, build_row, render_money, render_unallocated, validate_csv,
                                  validate_row, write_csv)
from orchestrate.contracts.metrics import CellMetrics, DerivedValue, SecondaryCheck
from orchestrate.contracts.obligations import BoundedAudit, RegisteredObligation, Span
from orchestrate.contracts.plan import (OUTPUT_COLUMNS, AllocationItem, ComparisonItem, CreativeRecommendation,
                                        EvidenceRef, OutputRow, PlanDraft, ReportedCell)
from orchestrate.contracts.sandbox import Brief, RequestRow, Sandbox
from orchestrate.ledger import Ledger

DATASET = Path(__file__).resolve().parents[2] / "dataset"


def _read(name):
    with open(DATASET / name, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


WORKED = _read("sample_output.csv")
REQUESTS = {r["case_id"]: r for r in _read("sample_marketing_requests.csv")}
TEST_KEYS = ("estimated_cost_usd", "available_for_test_usd", "fits_budget", "fits_deadline", "delivery_days", "result_date")


def _opt_dec(s):
    return Decimal(s) if s not in ("", None) else None


def sandbox_for(case_id: str) -> Sandbox:
    r = REQUESTS[case_id]
    req = RequestRow(case_id=case_id, campaign_id=r["campaign_id"], question=r["question"],
                     as_of=date.fromisoformat(r["as_of"]),
                     decision_deadline=date.fromisoformat(r["decision_deadline"]) if r["decision_deadline"] else None,
                     budget_usd=Decimal(r["budget_usd"]), objective=r["objective"], success_event=r["success_event"],
                     outcome_value_usd=_opt_dec(r["outcome_value_usd"]), incentive_cost_usd=_opt_dec(r["incentive_cost_usd"]),
                     secondary_metric=r["secondary_metric"], secondary_operator=r["secondary_operator"],
                     secondary_limit_pct=Decimal(r["secondary_limit_pct"]))
    brief = Brief(campaign_id=r["campaign_id"], brand="b", path="", text="", total_budget_usd=None, testing_allowance_usd=None)
    return Sandbox(request=req, brief=brief, scopes=[], ads=[], deliveries=[], outcomes=[], secondaries=[], limits=[],
                   ab_rows=[], segments=[], digest="test")


def _dv(block: dict, formula: str) -> DerivedValue:
    return DerivedValue(formula=formula, name=block["name"], unit=block["unit"], exact=None, display=block["value"],
                        status=block["status"])


def worked_case(row: dict):
    """PlanDraft + CellMetrics + test results reconstructed from one worked row."""
    dm = json.loads(row["decision_metrics_json"])
    allocs = json.loads(row["allocations_json"])
    funded = {(a["scope"]["scope_id"], a["ad_variant_id"]) for a in allocs}
    metrics = {}
    for d in dm:
        key = (d["scope"]["scope_id"], d["ad_variant_id"])
        s = d["secondary"]
        qo = d.get("qualifying_outcomes")
        metrics[key] = CellMetrics(
            scope_id=key[0], ad_id=key[1], delivery_ids=[], spend_usd=Decimal(str(d.get("spend_usd", 0))),
            qualifying_outcomes=DerivedValue(formula="count", name="outcomes", unit="count", exact=None, display=qo,
                                             status="confirmed"),
            primary=_dv(d["primary"], d["primary"]["name"]),
            secondary=SecondaryCheck(value=_dv(s, "secondary_rate"), numerator=s.get("numerator"),
                                     denominator=s.get("denominator"), operator=s["operator"],
                                     limit=Decimal(str(s["limit"])), meets_limit=s["meets_limit"]),
            eligible=None, scope_cap_usd=None, in_force_limit_id=None, in_force_limit_usd=None, remaining_capacity=None)
    test_results = {}
    comparisons = []
    for i, c in enumerate(json.loads(row["comparisons_json"])):
        tid = None
        if any(k in c for k in TEST_KEYS):
            tid = f"O{i + 1}"
            test_results[tid] = {k: c[k] for k in TEST_KEYS if k in c}
            test_results[tid].setdefault("result_date", None)
        comparisons.append(ComparisonItem(status=c["status"], comparison_id=c["comparison_id"], arms=c["arms"],
                                          varied=c["varied"], held_fixed=c["held_fixed"], finding=c.get("finding"),
                                          decision_rule=c.get("decision_rule"), test_terms_id=tid))
    draft = PlanDraft(
        allocations=[AllocationItem(ad_variant_id=a["ad_variant_id"], scope_id=a["scope"]["scope_id"],
                                    allocation_usd=Decimal(str(a["allocation_usd"]))) for a in allocs],
        reported_cells=[ReportedCell(ad_variant_id=d["ad_variant_id"], scope_id=d["scope"]["scope_id"],
                                     role="funded" if (d["scope"]["scope_id"], d["ad_variant_id"]) in funded else "considered")
                        for d in dm],
        creative_recommendations=[CreativeRecommendation(
            ad_variant_id=c["ad_variant_id"], element=c["element"], proposed_change=c["proposed_change"],
            reference=c.get("reference"), reason=c.get("reason", ""),
            source_ids=[c["source_id"]] if c.get("source_id") else []) for c in json.loads(row["creative_recommendations_json"])],
        comparisons=comparisons,
        inventory_dispositions=[],
        evidence_refs=[EvidenceRef(**e) for e in json.loads(row["evidence_refs_json"])],
        rationale=row["rationale"],
        coverage_map=[],
    )
    return sandbox_for(row["case_id"]), draft, metrics, test_results


# Keys the assembler always writes that some worked rows omit (case_01 has no spend/outcome keys;
# a creative recommendation without a reason gets "reason": "").
ALLOWED_EXTRA = {"spend_usd", "qualifying_outcomes", "numerator", "denominator", "reason"}


def assert_covers(built, worked, path="$"):
    """`built` equals `worked` as parsed values; built may add only ALLOWED_EXTRA keys."""
    if isinstance(worked, dict):
        assert isinstance(built, dict), path
        for k, v in worked.items():
            assert k in built, f"{path}.{k} missing"
            assert_covers(built[k], v, f"{path}.{k}")
        extra = set(built) - set(worked)
        assert extra <= ALLOWED_EXTRA, f"{path}: unexpected keys {extra}"
        if "reason" in extra:
            assert built["reason"] == "", path
    elif isinstance(worked, list):
        assert isinstance(built, list) and len(built) == len(worked), path
        for i, (b, w) in enumerate(zip(built, worked)):
            assert_covers(b, w, f"{path}[{i}]")
    else:
        if isinstance(built, bool) or isinstance(worked, bool):
            assert built is worked, f"{path}: {built!r} != {worked!r}"
        else:
            assert built == worked, f"{path}: {built!r} != {worked!r}"


@pytest.fixture(scope="module")
def built_rows():
    rows = []
    for w in WORKED:
        sb, draft, metrics, tr = worked_case(w)
        rows.append(build_row(sb, draft, metrics, Ledger(w["case_id"]), [], tr))
    return rows


def test_37_worked_rows(built_rows):
    assert len(built_rows) == 37 == len(WORKED)


@pytest.mark.parametrize("i", range(37))
def test_rebuild_matches_worked(built_rows, i):
    w, b = WORKED[i], built_rows[i]
    assert b.case_id == w["case_id"]
    assert json.loads(b.allocations_json) == json.loads(w["allocations_json"])
    assert Decimal(b.unallocated_budget_usd) == Decimal(w["unallocated_budget_usd"])
    assert b.unallocated_budget_usd == w["unallocated_budget_usd"]
    assert_covers(json.loads(b.decision_metrics_json), json.loads(w["decision_metrics_json"]))
    assert_covers(json.loads(b.creative_recommendations_json), json.loads(w["creative_recommendations_json"]))
    assert json.loads(b.comparisons_json) == json.loads(w["comparisons_json"])
    assert json.loads(b.evidence_refs_json) == json.loads(w["evidence_refs_json"])
    assert b.rationale == w["rationale"]
    assert validate_row(b) == []


def _floats(o):
    if isinstance(o, float):
        yield o
    elif isinstance(o, dict):
        for v in o.values():
            yield from _floats(v)
    elif isinstance(o, list):
        for v in o:
            yield from _floats(v)


def test_compact_json_no_float_noise(built_rows):
    for b in built_rows:
        for col in ("allocations_json", "decision_metrics_json", "comparisons_json"):
            text = getattr(b, col)
            assert json.dumps(json.loads(text), separators=(",", ":"), ensure_ascii=False) == text
            for f in _floats(json.loads(text)):
                assert len(repr(f).split(".")[1]) <= 2, (b.case_id, col, f)


def test_csv_round_trip(built_rows, tmp_path):
    out = tmp_path / "output.csv"
    write_csv(built_rows, out)
    ids = [w["case_id"] for w in WORKED]
    assert validate_csv(out, ids) == []
    raw = out.read_bytes()
    assert b"\r\n" not in raw and raw.startswith(b"case_id,allocations_json,")
    with open(out, encoding="utf-8", newline="") as f:
        back = list(csv.DictReader(f))
    assert [r["case_id"] for r in back] == ids
    for r, b in zip(back, built_rows):
        assert r == b.model_dump()


def test_non_ascii_survives(tmp_path):
    w = WORKED[0]
    sb, draft, metrics, tr = worked_case(w)
    text = "Open with “Order ahead” – ₹50 off; देवनागरी पाठ; emoji ☕"
    draft = draft.model_copy(update={"rationale": text, "evidence_refs": [EvidenceRef(source_id="ad_13", detail=text)]})
    row = build_row(sb, draft, metrics, Ledger(), [], tr)
    assert "\\u" not in row.evidence_refs_json
    out = tmp_path / "o.csv"
    write_csv([row], out)
    assert validate_csv(out, [w["case_id"]]) == []
    with open(out, encoding="utf-8", newline="") as f:
        back = next(csv.DictReader(f))
    assert back["rationale"] == text and json.loads(back["evidence_refs_json"])[0]["detail"] == text


def test_number_rendering():
    assert render_money(Decimal("55")) == 55 and isinstance(render_money(Decimal("55.00")), int)
    assert render_money(Decimal("12.5")) == 12.5 and render_money(Decimal("0.105")) == 0.11
    assert render_unallocated(Decimal("15.00")) == "15" and render_unallocated(Decimal("12.50")) == "12.5"
    assert render_unallocated(Decimal("0.05")) == "0.05" and render_unallocated(Decimal("0")) == "0"


def _one():
    return worked_case(next(w for w in WORKED if w["case_id"] == "case_636"))


def test_cents_allocation_and_unallocated():
    sb, draft, metrics, tr = _one()
    a = draft.allocations[0].model_copy(update={"allocation_usd": Decimal("10.25")})
    draft = draft.model_copy(update={"allocations": [a]})
    row = build_row(sb, draft, metrics, Ledger(), [], tr)
    assert json.loads(row.allocations_json)[0]["allocation_usd"] == 10.25
    assert Decimal(row.unallocated_budget_usd) == sb.request.budget_usd - Decimal("10.25")


def test_forecasts_from_ledger_and_unknown_id():
    sb, draft, metrics, tr = _one()
    led = Ledger()
    vid = led.add_value(DerivedValue(formula="projection_floor", name="projected_outcomes", unit="count", exact=(7, 1),
                                     display=7, status="projected"))
    cell = draft.reported_cells[0].model_copy(update={"extra_value_ids": [vid]})
    d2 = draft.model_copy(update={"reported_cells": [cell] + draft.reported_cells[1:]})
    dm = json.loads(build_row(sb, d2, metrics, led, [], tr).decision_metrics_json)
    assert dm[0]["forecasts"] == [{"name": "projected_outcomes", "value": 7, "unit": "count", "status": "projected"}]
    cell = cell.model_copy(update={"extra_value_ids": ["D99"]})
    with pytest.raises(AssemblyError) as e:
        build_row(sb, draft.model_copy(update={"reported_cells": [cell]}), metrics, led, [], tr)
    assert e.value.code == "LEDGER_ID_UNKNOWN"


def test_missing_metrics_raises():
    sb, draft, metrics, tr = _one()
    with pytest.raises(AssemblyError) as e:
        build_row(sb, draft, {}, Ledger(), [], tr)
    assert e.value.code == "METRICS_MISSING"


def test_bounded_audit_fields():
    sb, draft, metrics, tr = _one()
    key = (draft.reported_cells[0].scope_id, draft.reported_cells[0].ad_variant_id)
    metrics = dict(metrics)
    metrics[key] = metrics[key].model_copy(update={"delivery_ids": ["delivery_9"]})
    ob = RegisteredObligation(obligation_id="O7", status="binding", body=BoundedAudit(
        spans=[Span(source="request.question", text="x")], report_id="secondary-report_5", delivery_id="delivery_9",
        metric="failure", denominator=40, known_events=2, unresolved=3))
    tr = dict(tr, O7={"best_case_pct": 5.0, "worst_case_pct": 12.5, "tolerated_additional": 0, "passes": False})
    row = build_row(sb, draft, metrics, Ledger(), [ob], tr)
    sec = json.loads(row.decision_metrics_json)[0]["secondary"]
    assert sec["value"] is None and sec["status"] == "pending" and sec["meets_limit"] is None
    assert sec["best_case"] == 5.0 and sec["worst_case"] == 12.5 and sec["tolerated_additional"] == 0
    assert "secondary-report_5" in sec["proof"] and "12.5" in sec["proof"]
    assert validate_row(row) == []
    with pytest.raises(AssemblyError):
        build_row(sb, draft, metrics, Ledger(), [ob], {k: v for k, v in tr.items() if k != "O7"})
    other = ob.model_copy(update={"status": "context"})
    sec2 = json.loads(build_row(sb, draft, metrics, Ledger(), [other], tr).decision_metrics_json)[0]["secondary"]
    assert "best_case" not in sec2


def test_test_terms_and_arm_results():
    w = next(w for w in WORKED if w["case_id"] == "case_01")
    sb, draft, metrics, tr = worked_case(w)
    c0 = draft.comparisons[0]
    assert c0.status == "analyzed"
    arm_m = {a: next(iter(metrics.values())).model_copy(update={"scope_id": None, "delivery_ids": [f"d_{a}"]})
             for a in reversed(c0.arms)}
    tr = dict(tr, O9={"estimated_cost_usd": Decimal("50"), "available_for_test_usd": Decimal("30.5"), "fits_budget": False,
                      "delivery_days": 6, "result_date": "2026-06-20", "fits_deadline": True}, arm_metrics={c0.comparison_id: arm_m})
    c0 = c0.model_copy(update={"test_terms_id": "O9"})
    row = build_row(sb, draft.model_copy(update={"comparisons": [c0] + draft.comparisons[1:]}), metrics, Ledger(), [], tr)
    c = json.loads(row.comparisons_json)[0]
    assert (c["estimated_cost_usd"], c["available_for_test_usd"], c["fits_budget"], c["fits_deadline"]) == (50, 30.5, False, True)
    assert c["delivery_days"] == 6 and c["result_date"] == "2026-06-20"
    assert [a["arm_id"] for a in c["arm_results"]] == c0.arms  # comparison order, not dict order
    assert c["arm_results"][0]["delivery_ids"] == [f"d_{c0.arms[0]}"] and "primary" in c["arm_results"][0]
    assert validate_row(row) == []


def test_unknown_deadline_fit_is_omitted():
    """A registered result deadline without timing terms gives fits_deadline None: omit it (the CSV
    contract allows only true/false), as result_date is omitted when unknown."""
    w = next(w for w in WORKED if w["case_id"] == "case_01")
    sb, draft, metrics, tr = worked_case(w)
    tr = dict(tr, O9={"estimated_cost_usd": Decimal("48"), "available_for_test_usd": Decimal("27"), "fits_budget": False,
                      "delivery_days": None, "result_date": None, "fits_deadline": None})
    c0 = draft.comparisons[0].model_copy(update={"test_terms_id": "O9"})
    row = build_row(sb, draft.model_copy(update={"comparisons": [c0] + draft.comparisons[1:]}), metrics, Ledger(), [], tr)
    c = json.loads(row.comparisons_json)[0]
    assert "fits_deadline" not in c and "result_date" not in c and c["fits_budget"] is False
    assert validate_row(row) == []


def _row(**kw):
    base = dict(case_id="case_x", allocations_json="[]", unallocated_budget_usd="10", decision_metrics_json="[]",
                creative_recommendations_json="[]", comparisons_json="[]", evidence_refs_json="[]", rationale="ok")
    base.update(kw)
    return OutputRow(**base)


@pytest.mark.parametrize("bad", [
    {"allocations_json": "{}"},
    {"allocations_json": '[{"ad_variant_id":"a","scope":"s","allocation_usd":5}]'},
    {"allocations_json": '[{"ad_variant_id":"a","scope":{"scope_id":"s"},"allocation_usd":0}]'},
    {"allocations_json": '[{"ad_variant_id":"a","scope":{"scope_id":"s"},"allocation_usd":1.234}]'},
    {"unallocated_budget_usd": "-1"},
    {"unallocated_budget_usd": "abc"},
    {"comparisons_json": '[{"status":"proposed","comparison_id":"ab-test_1","arms":["a"],"varied":["v"],"held_fixed":[],"decision_rule":"r"}]'},
    {"comparisons_json": '[{"status":"analyzed","comparison_id":null,"arms":["a"],"varied":["v"],"held_fixed":[],"finding":"f"}]'},
    {"comparisons_json": '[{"status":"done","comparison_id":null,"arms":["a"],"varied":["v"],"held_fixed":[]}]'},
    {"comparisons_json": '[{"status":"proposed","comparison_id":null,"arms":"a","varied":["v"],"held_fixed":[],"decision_rule":"r"}]'},
    {"decision_metrics_json": '[{"ad_variant_id":"a","scope":{"scope_id":"s"},"primary":{"name":"c","value":1,"unit":"USD","status":"ok"},'
                              '"secondary":{"name":"r","value":null,"unit":"percent","status":"pending","operator":"<=","limit":5,"meets_limit":null}}]'},
    {"decision_metrics_json": '[{"ad_variant_id":"a","scope":{"scope_id":"s"},"primary":{"name":"c","value":1,"unit":"USD","status":"confirmed"},'
                              '"secondary":{"name":"r","value":2,"unit":"percent","status":"confirmed","operator":"<=","limit":5,"meets_limit":"yes"}}]'},
    {"decision_metrics_json": '[{"ad_variant_id":"a","scope":{"scope_id":"s"},"primary":{"name":"c","value":NaN,"unit":"USD","status":"confirmed"},'
                              '"secondary":{"name":"r","value":2,"unit":"percent","status":"confirmed","operator":"<=","limit":5,"meets_limit":true}}]'},
    {"evidence_refs_json": '[{"source_id":"x"}]'},
    {"creative_recommendations_json": '[{"element":"e","proposed_change":"p"}]'},
    {"rationale": "  "},
])
def test_validate_row_rejects(bad):
    assert validate_row(_row(**bad)), bad


def test_validate_csv_file_problems(tmp_path, built_rows):
    out = tmp_path / "o.csv"
    write_csv(built_rows[:3], out)
    ids = [w["case_id"] for w in WORKED[:3]]
    assert validate_csv(out, ids) == []
    assert validate_csv(out, ids[::-1])  # order
    assert validate_csv(out, ids + ["case_zz"])  # missing row
    out.write_bytes(out.read_bytes().replace(b"\n", b"\r\n"))
    assert any("CRLF" in p for p in validate_csv(out, ids))
    bad = tmp_path / "h.csv"
    bad.write_text("case_id,foo\n", encoding="utf-8")
    assert validate_csv(bad, [])
    assert validate_csv(tmp_path / "none.csv", [])
    assert OUTPUT_COLUMNS[0] == "case_id"
