"""Phase 4 Track A: delivery dimensions that differ between client scopes (dossier; constructed fixtures)."""
from __future__ import annotations

from orchestrate.agent.dossier import differing_dimensions
from orchestrate.contracts.sandbox import Scope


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

