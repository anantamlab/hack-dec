"""Phase 4 Track A: report authority before date, and delivery dimensions in the dossier (constructed fixtures)."""
from __future__ import annotations

from datetime import date

from orchestrate.agent.dossier import differing_dimensions
from orchestrate.contracts.sandbox import Scope
from orchestrate.gateway import _snapshot_roles, is_operational_export

SIGNED = "Signed seven-day reconciliation. One eligible request per household."
OPS = "Operational dashboard export. Rolling 14-day submissions at refresh time. Includes repeated submissions."
KEY, VAL = ("delivery_id", "event"), ("count", "measurement_definition")


def _row(rid, did, count, day, md):
    return {"report_id": rid, "delivery_id": did, "event": "e", "count": count,
            "reported_on": date(2026, 1, day), "measurement_definition": md}


def test_operational_export_marker():
    assert is_operational_export(OPS)
    assert is_operational_export("Operational export of the funnel, refreshed hourly.")
    assert is_operational_export("Raw count at refresh time.")
    for md in (None, "", SIGNED, "Final unique qualifying outcomes after reconciliation.",
               "Qualification review still open for this cohort.",
               "Signed review replacing the cumulative snapshot. Exclusions include duplicate order."):
        assert not is_operational_export(md)


def test_newer_operational_export_does_not_displace_settled_row():
    rows = [_row("r1", "d", 23, 26, SIGNED), _row("r2", "d", 13, 28, SIGNED), _row("r3", "d", 27, 29, OPS)]
    roles = _snapshot_roles(rows, KEY, VAL, authority_field="measurement_definition")
    assert roles == {"r1": "superseded", "r2": "current", "r3": "superseded"}
    # without the authority field the date rule alone applies (secondary reports keep the B0 rule)
    assert _snapshot_roles(rows, KEY, VAL)["r3"] == "current"


def test_settled_row_after_export_and_export_only_series():
    rows = [_row("a1", "d", 23, 26, SIGNED), _row("a2", "d", 27, 29, OPS), _row("a3", "d", 13, 30, SIGNED),
            _row("b1", "x", 5, 10, OPS), _row("b2", "x", 7, 12, OPS)]
    roles = _snapshot_roles(rows, KEY, VAL, authority_field="measurement_definition")
    assert roles == {"a1": "superseded", "a2": "superseded", "a3": "current",
                     # a series with no settled row keeps the date rule
                     "b1": "superseded", "b2": "current"}


def test_contested_settled_rows_stay_contested_beside_export():
    rows = [_row("c1", "d", 4, 5, SIGNED), _row("c2", "d", 6, 5, SIGNED), _row("c3", "d", 9, 7, OPS)]
    roles = _snapshot_roles(rows, KEY, VAL, authority_field="measurement_definition")
    assert roles == {"c1": "contested", "c2": "contested", "c3": "superseded"}


def _scope(sid, **kw):
    base = dict(scope_id=sid, case_id="case_x", country="US", region="Northeast", audience="a", platform="Facebook",
                channel="feed", device="mobile", os="iOS", language="en-US", age_band="25-34", eligible=True,
                max_spend_usd=None, is_peer=False)
    base.update(kw)
    return Scope(**base)


def test_differing_dimensions_names_only_dimensions_that_differ():
    scopes = [_scope("s1"), _scope("s2", device="desktop", os="web"), _scope("s3", region="West Coast", os="Android")]
    assert differing_dimensions(scopes) == {
        "region": {"s1": "Northeast", "s2": "Northeast", "s3": "West Coast"},
        "device": {"s1": "mobile", "s2": "desktop", "s3": "mobile"},
        "os": {"s1": "iOS", "s2": "web", "s3": "Android"},
    }
    assert differing_dimensions([_scope("s1"), _scope("s2")]) == {}
    assert differing_dimensions([_scope("s1")]) == {}
