"""Track A acceptance: cell_metrics reproduces every decision-metric entry of dataset/sample_output.csv."""
from __future__ import annotations

import csv
import json
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest

from orchestrate.calc.metrics import cell_metrics, display, meets_limit, pooled_metrics
from orchestrate.gateway import Dataset

DS = Path(__file__).resolve().parents[2] / "dataset"


@pytest.fixture(scope="module")
def data():
    ds = Dataset(DS)
    reqs = {r.case_id: r for r in ds.requests(DS / "sample_marketing_requests.csv")}
    with open(DS / "sample_output.csv", encoding="utf-8", newline="") as fh:
        out = {r["case_id"]: r for r in csv.DictReader(fh)}
    return ds, reqs, out


def _entries(data):
    ds, reqs, out = data
    for cid, row in out.items():
        sb = ds.sandbox(reqs[cid])
        for e in json.loads(row["decision_metrics_json"]):
            yield cid, sb, e


def _diff(sb, e) -> list[str]:
    m = cell_metrics(sb, e["scope"]["scope_id"], e["ad_variant_id"])
    bad = []
    p, s = e["primary"], e["secondary"]
    if "spend_usd" in e and Decimal(str(e["spend_usd"])) != m.spend_usd:
        bad.append(f"spend {e['spend_usd']} != {m.spend_usd}")
    if "qualifying_outcomes" in e and e["qualifying_outcomes"] != m.qualifying_outcomes.display:
        bad.append(f"qual {e['qualifying_outcomes']} != {m.qualifying_outcomes.display}")
    if p["name"] != m.primary.name or p["unit"] != m.primary.unit:
        bad.append(f"primary name/unit {p['name']},{p['unit']} != {m.primary.name},{m.primary.unit}")
    if p["value"] != m.primary.display or p["status"] != m.primary.status:
        bad.append(f"primary {p['value']},{p['status']} != {m.primary.display},{m.primary.status}")
    if s["name"] != m.secondary.value.name or s["value"] != m.secondary.value.display or s["status"] != m.secondary.value.status:
        bad.append(f"secondary {s['value']},{s['status']} != {m.secondary.value.display},{m.secondary.value.status}")
    if s["meets_limit"] != m.secondary.meets_limit:
        bad.append(f"meets {s['meets_limit']} != {m.secondary.meets_limit}")
    if s["operator"] != m.secondary.operator or Decimal(str(s["limit"])) != m.secondary.limit:
        bad.append("operator/limit")
    if "numerator" in s and (s["numerator"], s["denominator"]) != (m.secondary.numerator, m.secondary.denominator):
        bad.append("num/den")
    return bad


def test_sample_decision_metrics_270_of_270(data):
    total, bad = 0, []
    for cid, sb, e in _entries(data):
        total += 1
        d = _diff(sb, e)
        if d:
            bad.append((cid, e["scope"]["scope_id"], e["ad_variant_id"], d))
    assert total == 270
    assert not bad, f"{len(bad)} of {total} mismatch: {bad[:10]}"


def test_source_ids_and_population(data):
    ds, reqs, _ = data
    sb = ds.sandbox(reqs["case_01"])
    for scope_id, ad_id in sb.cells():
        m = cell_metrics(sb, scope_id, ad_id)
        assert set(m.delivery_ids) <= set(m.primary.source_ids)
        for sid in m.primary.source_ids + m.secondary.value.source_ids:
            assert sid in sb.visible_ids()
        for sid in m.qualifying_outcomes.source_ids:
            assert sb.record(sid).snapshot == "current"


def test_pooled_equals_cell(data):
    ds, reqs, _ = data
    sb = ds.sandbox(reqs["case_01"])
    for scope_id, ad_id in sb.cells():
        a = cell_metrics(sb, scope_id, ad_id)
        b = pooled_metrics(sb, a.delivery_ids)
        assert a.model_dump() == b.model_dump()


def test_meets_limit_exact_and_equality():
    assert meets_limit(1, 16, "<=", Decimal("6.25")) and meets_limit(1, 16, ">=", Decimal("6.25"))
    assert not meets_limit(1, 16, "<=", Decimal("6"))  # 6.25 % rounds to 6 but fails
    assert meets_limit(93, 100, ">=", Decimal("93")) and not meets_limit(92, 100, ">=", Decimal("93"))
    with pytest.raises(ValueError):
        meets_limit(1, 0, "<=", Decimal(1))


def test_display_rounding():
    assert display(Fraction(1, 8), "USD") == 0.12  # tie -> even (worked-plan convention)
    assert display(Fraction(3, 8), "USD") == 0.38
    assert display(Fraction(1, 8), "USD", mode="half_up") == 0.13
    assert display(Fraction(-1, 8), "USD", mode="half_up") == -0.13
    assert display(Fraction(41, 8), "USD") == 5.12
    assert display(Fraction(100, 3), "percent") == 33.33
    assert display(Fraction(5, 2), "count") == 2 and display(Fraction(7, 2), "count") == 4
    assert display(Fraction(19 * 26 - 58), "USD") == 436.0
