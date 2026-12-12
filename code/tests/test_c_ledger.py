"""Track C: evidence ledger."""
from __future__ import annotations

import json

import pytest

from orchestrate.contracts.metrics import DerivedValue
from orchestrate.contracts.obligations import Judgment
from orchestrate.ledger import Ledger, LedgerError


def _dv(name="cost_per_outcome", display=6.0):
    return DerivedValue(formula="cost_per_outcome", name=name, unit="USD", exact=(6, 1), display=display, status="confirmed")


def test_ids_are_sequential_per_kind():
    led = Ledger("case_01")
    assert led.add_value(_dv()) == "D1"
    assert led.add_value(_dv(display=7.0)) == "D2"
    assert led.add_observation({"path": "media/x.mp4", "pts_ms": 33.334}) == "M1"
    assert led.add_judgment(Judgment(kind="creative_compliance", subject="scope_1|ad_1", verdict="compliant")) == "J1"
    assert led.add_value(_dv()) == "D3"
    assert led.value("D2").display == 7.0 and led.value("D2").value_id == "D2"
    assert [j.judgment_id for j in led.judgments()] == ["J1"]
    assert led.observation("M1")["pts_ms"] == 33.334
    assert led.ids() == {"D1", "D2", "D3", "M1", "J1"}
    with pytest.raises(LedgerError):
        led.value("D9")


def test_append_only_copies():
    led = Ledger()
    v = _dv()
    vid = led.add_value(v)
    assert v.value_id == ""  # caller object untouched
    got = led.value(vid)
    got.display = 99
    assert led.value(vid).display == 6.0
    obs = {"a": [1]}
    mid = led.add_observation(obs)
    obs["a"].append(2)
    assert led.observation(mid) == {"a": [1]}


def test_surface_records_who():
    led = Ledger()
    led.surface(["delivery_1", "outcome-report_2"], by="dossier")
    led.surface(["delivery_1", "ad-limit_03", ""], by="call_7")
    assert led.surfaced() == {"delivery_1", "outcome-report_2", "ad-limit_03"}
    assert led.surfaced_by("delivery_1") == ["dossier", "call_7"]
    assert led.surfaced_by("nope") == []


def test_to_jsonl_in_append_order_and_utf8():
    led = Ledger()
    led.surface(["d1"], by="dossier")
    led.add_value(_dv(name="net value – ₹"))
    led.add_judgment(Judgment(kind="other", subject="Q3", verdict="unknown", note="“quoted” देवनागरी"))
    lines = led.to_jsonl().splitlines()
    kinds = [json.loads(x)["kind"] for x in lines]
    assert kinds == ["surface", "value", "judgment"]
    assert "देवनागरी" in lines[2] and "–" in lines[1]
    assert json.loads(lines[1])["id"] == "D1"
