"""Review HIGH-1: every creative source id of the draft survives serialization (evidence_refs_json)."""
from __future__ import annotations

import json

import pytest

import orchestrate.assemble as asm
from orchestrate.assemble import AssemblyError, build_row, creative_citation_gaps
from orchestrate.contracts.plan import CreativeRecommendation, EvidenceRef
from orchestrate.ledger import Ledger

from tests.test_c_assemble import _one


def _with_creative(recs, refs=None):
    sb, draft, metrics, tr = _one()
    upd = {"creative_recommendations": recs}
    if refs is not None:
        upd["evidence_refs"] = refs
    return sb, draft.model_copy(update=upd), metrics, Ledger(), [], tr


def _rec(ad, element, ids, reference=None):
    return CreativeRecommendation(ad_variant_id=ad, element=element, proposed_change="Open with the phone shot.",
                                  reference=reference, reason="It held viewers.", source_ids=ids)


def test_multi_source_recommendation_keeps_every_id():
    recs = [_rec("ad_13", "video opening", ["video-segment_556", "video-segment_557", "video-segment_559"],
                 reference="00:03–00:04")]
    row = build_row(*_with_creative(recs, refs=[EvidenceRef(source_id="ad_13", detail="the ad")]))
    creative = json.loads(row.creative_recommendations_json)
    refs = json.loads(row.evidence_refs_json)
    assert creative[0]["source_id"] == "video-segment_556"  # contract: one source_id per creative row
    assert [r["source_id"] for r in refs] == ["ad_13", "video-segment_556", "video-segment_557", "video-segment_559"]
    assert refs[1]["detail"] == "video opening: 00:03–00:04"  # the model's own words, nothing invented
    assert creative_citation_gaps(_with_creative(recs)[1], row) == []


def test_dedupe_and_order():
    recs = [_rec("ad_13", "hook", ["ad_13", "delivery_7"]), _rec("ad_14", "copy line", ["delivery_7", "ad_14"])]
    refs = [EvidenceRef(source_id="ad_13", detail="model detail kept")]
    row = build_row(*_with_creative(recs, refs=refs))
    got = json.loads(row.evidence_refs_json)
    assert [r["source_id"] for r in got] == ["ad_13", "delivery_7", "ad_14"]
    assert got[0]["detail"] == "model detail kept"  # an existing ref is not replaced or repeated
    assert got[1]["detail"] == "hook" and got[2]["detail"] == "copy line"
    assert build_row(*_with_creative(recs, refs=refs)).evidence_refs_json == row.evidence_refs_json  # deterministic


def test_no_creative_ids_leaves_refs_unchanged():
    sb, draft, *rest = _one()
    base = [{"source_id": e.source_id, "detail": e.detail} for e in draft.evidence_refs]
    recs = [_rec(None, "new idea", [])]
    row = build_row(*_with_creative(recs))
    assert json.loads(row.evidence_refs_json) == base
    assert "source_id" not in json.loads(row.creative_recommendations_json)[0]


def test_post_serialization_check_catches_dropped_id(monkeypatch):
    recs = [_rec("ad_13", "video opening", ["video-segment_556", "video-segment_557"])]
    monkeypatch.setattr(asm, "_creative_refs", lambda draft, have: [])  # the old, lossy behaviour
    with pytest.raises(AssemblyError) as e:
        build_row(*_with_creative(recs))
    assert e.value.code == "CREATIVE_CITATION_DROPPED"
    assert "video-segment_557" in str(e.value)


def test_gap_check_on_a_row_directly():
    _, draft, *_ = _with_creative([_rec("ad_13", "end card", ["ad_13", "delivery_9"])])
    row = {"creative_recommendations_json": json.dumps([{"source_id": "ad_13"}]),
           "evidence_refs_json": json.dumps([{"source_id": "ad_13", "detail": "x"}])}
    gaps = creative_citation_gaps(draft, row)
    assert len(gaps) == 1 and "delivery_9" in gaps[0]
    row["creative_recommendations_json"] = json.dumps([{"source_id": "delivery_9"}])
    row["evidence_refs_json"] = json.dumps([{"source_id": "ad_13", "detail": "x"}, {"source_id": "delivery_9", "detail": "y"}])
    assert creative_citation_gaps(draft, row) == ["creative_recommendations_json[0].source_id is 'delivery_9', expected 'ad_13'"]
