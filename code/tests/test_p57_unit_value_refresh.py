"""Phase 5.7 MEDIUM-1: net values follow the current UnitEconomics obligations.

Arguments are the real case_36 (dev) register_obligations calls from runs/p5f-2-d/traces/case_36.jsonl.
Before the fix, a withdrawal that left no binding UnitEconomics kept the old net values in the metrics,
and the verifier read them as confirmed."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from orchestrate.agent.loop import build_state
from orchestrate.config import Settings
from orchestrate.ledger import Ledger
from orchestrate.obligations import Register
from orchestrate.tools import CaseTools
from orchestrate.verify import _Verifier
from tests._d_fixtures import build_sandbox, load_requests

S = "scope_1379"
AD09, AD11 = (S, "ad_09"), (S, "ad_11")
JOINT = ("The signed contribution terms published and effective on 2026-12-15 are $22 per qualifying unit for ad_09 "
         "and $25 for ad_11.")


def _ue(ad: str, value: int, text: str) -> dict:
    return {"type": "UnitEconomics",
            "spans": [{"source": "request.question", "text": "effective on 2026-12-15"},
                      {"source": "request.question", "text": text}],
            "cells": [{"scope_id": S, "ad_id": ad}], "value_per_outcome_usd": value,
            "incentive_per_outcome_usd": 0, "effective_on": "2026-12-15"}


UE09 = _ue("ad_09", 22, "$22 per qualifying unit for ad_09")
UE11 = _ue("ad_11", 25, "$25 for ad_11")
UE_JOINT = {"type": "UnitEconomics", "spans": [{"source": "request.question", "text": JOINT}],
            "cells": [{"scope_id": S, "ad_id": "ad_09"}, {"scope_id": S, "ad_id": "ad_11"}],
            "value_per_outcome_usd": 22, "incentive_per_outcome_usd": 0, "effective_on": "2026-12-15"}


@pytest.fixture(scope="module")
def sb():
    return build_sandbox(next(r for r in load_requests("marketing_requests.csv") if r.case_id == "case_36"))


@pytest.fixture
def tools(sb):
    st, _ = build_state(sb, Settings(), None, Ledger, Register)
    return st, CaseTools(st)


def _reg(t: CaseTools, **args) -> dict:
    res, _ = asyncio.run(t.call("register_obligations", args, "call"))
    assert res["ok"], res
    return res


def _net(st, c):
    p = st.metrics[c].primary
    return p.status, p.display


UNAVAILABLE = ("unavailable", None)


def test_registration_sets_net_values(tools):
    st, t = tools
    assert _net(st, AD09) == UNAVAILABLE and _net(st, AD11) == UNAVAILABLE
    res = _reg(t, add=[UE09, UE11])
    assert [r["status"] for r in res["results"]] == ["binding", "binding"]
    assert _net(st, AD09) == ("confirmed", 4819.36)
    assert _net(st, AD11) == ("confirmed", 4259.36)


def test_partial_withdrawal_resets_only_the_uncovered_cell(tools):
    st, t = tools
    _reg(t, add=[UE09, UE11])
    _reg(t, withdraw=["O1"], reason="test")
    assert _net(st, AD09) == UNAVAILABLE
    assert _net(st, AD11) == ("confirmed", 4259.36)
    assert AD09 not in st.unit_values


def test_complete_withdrawal_restores_base_metrics(tools):
    st, t = tools
    base = {c: st.metrics[c] for c in (AD09, AD11)}
    _reg(t, add=[UE09, UE11])
    _reg(t, withdraw=["O1", "O2"], reason="test")
    assert _net(st, AD09) == UNAVAILABLE and _net(st, AD11) == UNAVAILABLE
    assert st.unit_values == {}
    for c, m in base.items():
        assert st.metrics[c].primary.exact == m.primary.exact and st.metrics[c].primary.status == m.primary.status


def test_replacement_uses_the_new_terms(tools):
    """The case_36 sequence: a joint $22 clause (O1), then withdraw it and add per-ad terms in one call."""
    st, t = tools
    _reg(t, add=[UE_JOINT])
    assert _net(st, AD11) == ("confirmed", 3587.36)
    res = _reg(t, add=[UE09, UE11], withdraw=["O1"], reason="split per-ad economics")
    assert [r["status"] for r in res["results"]] == ["withdrawn", "binding", "binding"]
    assert _net(st, AD09) == ("confirmed", 4819.36)
    assert _net(st, AD11) == ("confirmed", 4259.36)


def test_funding_gate_does_not_use_a_withdrawn_net_value(tools, sb):
    """PositiveNetValueRequired reads _net_value: after complete withdrawal it must not see a confirmed value."""
    st, t = tools
    draft = SimpleNamespace(allocations=[SimpleNamespace(scope_id=S, ad_variant_id="ad_09", allocation_usd=125)])
    _reg(t, add=[UE09, UE11])
    nv, why = _Verifier(sb, draft, st.register, st.ledger, st.metrics, None)._net_value(AD09)
    assert nv is not None and nv > 0 and why == "net value from metrics"
    _reg(t, withdraw=["O1", "O2"], reason="test")
    nv, why = _Verifier(sb, draft, st.register, st.ledger, st.metrics, None)._net_value(AD09)
    assert nv is None and "no unit value" in why
