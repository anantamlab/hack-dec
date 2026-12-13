"""Phase 5 P5-11, P5-21, P5-22: judgment evidence ids, media delivery and window checks, timestamp citations."""
from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from orchestrate.agent.loop import build_state
from orchestrate.config import Settings
from orchestrate.contracts.obligations import CellRef, Deliverable, Judgment, PlacementRequirement, Span
from orchestrate.contracts.sandbox import SegmentRow
from orchestrate.ledger import Ledger
from orchestrate.obligations import Register
from orchestrate.tools import CaseTools
from orchestrate import verify as V
from tests._d_fixtures import StubLedger, all_source_ids, derived_values
from tests.test_d_verify import Case, codes

DATA = Path(__file__).resolve().parents[2] / "dataset"
SPAN = [Span(source="request.question", text="propose a single opening-shot test")]


class ObsLedger(StubLedger):
    """StubLedger plus the observation store of the real ledger."""

    def __init__(self, *a, observations=None, **kw):
        super().__init__(*a, **kw)
        self.obs = dict(observations or {})

    def has(self, ledger_id: str) -> bool:
        return ledger_id in self.obs or ledger_id in self._v or any(j.judgment_id == ledger_id for j in self._j)

    def observation(self, obs_id: str) -> dict:
        return dict(self.obs[obs_id])


def _ledger(c: Case, observations):
    return ObsLedger(surfaced=all_source_ids(c.sb), values=derived_values(c.sb, c.m), judgments=c.judgments,
                     observations=observations)


def _placement(c: Case, ad="ad_13", scope="scope_29"):
    [r] = c.reg.add([PlacementRequirement(cells=[CellRef(scope_id=scope, ad_id=ad)],
                                          requirement="opening shot shows ordering ahead", spans=SPAN)])
    assert r.status == "binding", r.reason


# ---------------------------------------------------------------- P5-11

def test_record_judgments_rejects_unknown_ledger_ids():
    c = Case("case_01")
    st, _ = build_state(c.sb, Settings(), None, Ledger, Register)
    tools = CaseTools(st)
    res, _ = asyncio.run(tools.call("record_judgments", {"judgments": [
        {"kind": "creative_compliance", "subject": "scope_29|ad_13", "verdict": "compliant", "evidence_refs": ["M99999"]},
        {"kind": "other", "subject": "Q1", "verdict": "satisfied", "evidence_refs": ["J42"]},
        {"kind": "other", "subject": "Q1", "verdict": "satisfied", "evidence_refs": ["O77"]}]}, "j"))
    assert [r["status"] for r in res["results"]] == ["rejected"] * 3
    assert "M99999" in res["results"][0]["reason"]
    mid = st.ledger.add_observation({"ad_id": "ad_13", "frames": []})
    res, _ = asyncio.run(tools.call("record_judgments", {"judgments": [
        {"kind": "creative_compliance", "subject": "scope_29|ad_13", "verdict": "compliant", "evidence_refs": [mid]}]}, "k"))
    assert res["results"][0]["status"] == "recorded"


def test_placement_compliance_needs_an_existing_observation_of_the_cell_ad():
    c = Case("case_01")
    _placement(c)
    c.judgments = [Judgment(judgment_id="J1", kind="creative_compliance", subject="scope_29|ad_13", verdict="compliant",
                            evidence_refs=["M99999"])]
    v = c.run(ledger=_ledger(c, {}))
    assert codes(v) == {"OBL_PLACEMENT_COMPLIANCE"} and "M99999" in v.violations[0].message
    # an observation of another ad does not show this ad's creative
    c.judgments[0] = c.judgments[0].model_copy(update={"evidence_refs": ["M1"]})
    v = c.run(ledger=_ledger(c, {"M1": {"ad_id": "ad_17"}}))
    assert codes(v) == {"OBL_PLACEMENT_COMPLIANCE"} and "ad_13" in v.violations[0].message
    # a copy row alone does not show a video creative
    c.judgments[0] = c.judgments[0].model_copy(update={"evidence_refs": ["delivery_03"]})
    assert codes(c.run(ledger=_ledger(c, {"M1": {"ad_id": "ad_13"}}))) == {"OBL_PLACEMENT_COMPLIANCE"}
    c.judgments[0] = c.judgments[0].model_copy(update={"evidence_refs": ["M1", "delivery_03"]})
    assert c.run(ledger=_ledger(c, {"M1": {"ad_id": "ad_13"}})).accepted
    # an observation of another ad that shows the same media file shows this creative too
    path = c.sb.ads[1].media[0].path
    assert c.run(ledger=_ledger(c, {"M1": {"ad_id": "ad_99", "path": path}})).accepted


def test_placement_compliance_on_a_text_only_ad_accepts_a_copy_source():
    c = Case("case_01")
    _placement(c, ad="ad_12", scope="scope_110")
    c.judgments = [Judgment(judgment_id="J1", kind="creative_compliance", subject="scope_110|ad_12",
                            verdict="compliant", evidence_refs=["ad_12"])]
    assert c.run(ledger=_ledger(c, {})).accepted


# ---------------------------------------------------------------- P5-22

def test_parse_timestamps_original_timeline():
    parse_timestamps = V.parse_timestamps
    assert parse_timestamps("00:03–00:04") == [(3000, 1000), (4000, 1000)]
    assert parse_timestamps("00:03.334-00:05.967 and 1:02:03") == [(3334, 1), (5967, 1), (3723000, 1000)]
    assert parse_timestamps("99:59") == [(5999000, 1000)]
    assert parse_timestamps("ratio 3:75, 10:30.5") == [(630500, 100)]
    assert parse_timestamps("a bubble reading hello at 10:01 AM") == []


def _rec(c: Case, **kw):
    return c.plan.model_copy(update={"creative_recommendations": [c.plan.creative_recommendations[0].model_copy(update=kw)]})


def test_timestamp_beyond_the_video_fails_the_timestamp_deliverable():
    c = Case("case_01")
    [r] = c.reg.add([Deliverable(kind="timestamp_citation", description="Cite the video timing", spans=SPAN)])
    assert r.status == "binding"
    dur = {"ad_13": 10005.0}
    assert c.run(fn=None).accepted
    assert verify_with(c, c.plan, dur).accepted
    v = verify_with(c, _rec(c, reference="99:59"), dur)
    assert {"CITATION_UNKNOWN", "DELIVERABLE_MISSING"} <= codes(v), codes(v)
    assert any(x.path == "creative_recommendations[0].reference" for x in v.violations)
    # a segment row may end after the container duration; its end point is a valid citation
    assert verify_with(c, _rec(c, reference="00:10.005"), {"ad_13": 10000.0}).accepted
    # rounding of a whole-second end point is not an error
    assert verify_with(c, _rec(c, reference="00:09–00:11"), dur).accepted
    assert not verify_with(c, _rec(c, reference="00:09–00:12"), dur).accepted


def test_timestamp_outside_the_cited_played_window_is_reported():
    c = Case("case_01")
    segs = [g for g in c.sb.segments if g.delivery_id != "delivery_03" or g.end_ms <= 4000]  # window 0-4000 ms
    c.sb = c.sb.model_copy(update={"segments": segs})
    dur = {"ad_13": 10005.0}
    assert verify_with(c, _rec(c, reference="00:03–00:04", source_ids=["video-segment_02"]), dur).accepted
    v = verify_with(c, _rec(c, reference="00:08.500", source_ids=["video-segment_02"]), dur)
    # advisory only: recorded legitimate proposed-edit references fall outside the played window (see EXPERIMENTS.md)
    assert v.accepted and [(x.code, x.path) for x in v.advisories if x.code == "CITATION_NOT_VISIBLE"] == [
        ("CITATION_NOT_VISIBLE", "creative_recommendations[0].reference")]
    # a whole-video reference with no played-window citation stays legal (proposed edits, new cuts)
    assert verify_with(c, _rec(c, reference="00:08.500", source_ids=[]), dur).accepted


def test_recommendation_citing_only_another_ads_segments_is_flagged():
    c = Case("case_01")
    seg = SegmentRow(segment_report_id="video-segment_99001", delivery_id="delivery_02", start_ms=0, end_ms=2000,
                     playbacks_at_start=10, playbacks_at_end=5, cta_clicks=0, reported_on=c.sb.request.as_of)
    c.sb = c.sb.model_copy(update={"segments": [*c.sb.segments, seg]})
    v = verify_with(c, _rec(c, reference="00:01", source_ids=["video-segment_99001"]), {"ad_13": 10005.0})
    flagged = [x for x in v.advisories if x.code == "CITATION_UNKNOWN"]
    assert v.accepted and len(flagged) == 1 and "ad_12" in flagged[0].message


def test_timestamp_bound_uses_the_cited_source_video():
    """Review P5 blocker 2: a scene borrowed from a longer source video is checked against that video."""
    c = Case("case_01")
    c.reg.add([Deliverable(kind="timestamp_citation", description="Cite the video timing", spans=SPAN)])
    seg = SegmentRow(segment_report_id="video-segment_99001", delivery_id="delivery_02", start_ms=10000, end_ms=18000,
                     playbacks_at_start=10, playbacks_at_end=5, cta_clicks=0, reported_on=c.sb.request.as_of)
    c.sb = c.sb.model_copy(update={"segments": [*c.sb.segments, seg]})
    dur = {"ad_13": 10005.0, "ad_12": 18000.0}
    for ref, src in [("Borrow the scene from ad_12 at 00:14", ["video-segment_99001"]),  # segment source
                     ("Borrow the scene at 00:14", ["video-segment_99001"]),
                     ("Borrow the scene from ad_12 at 00:14", [])]:  # ad named in the text only
        assert verify_with(c, _rec(c, reference=ref, source_ids=src), dur).accepted, (ref, src)
    # past the end of every candidate video: still a hard rejection
    v = verify_with(c, _rec(c, reference="Borrow the scene from ad_12 at 00:19", source_ids=["video-segment_99001"]), dur)
    assert {"CITATION_UNKNOWN", "DELIVERABLE_MISSING"} <= codes(v)
    # a cited source with an unknown duration disables the hard bound (no false rejection)
    assert verify_with(c, _rec(c, reference="Borrow the scene from ad_12 at 00:14", source_ids=[]),
                       {"ad_13": 10005.0}).accepted


def test_timestamp_attributed_to_a_shorter_named_video_is_checked_against_it():
    """Owner concern after blocker 2: the longest cited video must not cover a time that the text attributes
    to a shorter video. A time bound to one named ad (within three words, same clause) uses that ad's length."""
    c = Case("case_01")
    c.reg.add([Deliverable(kind="timestamp_citation", description="Cite the video timing", spans=SPAN)])
    seg = SegmentRow(segment_report_id="video-segment_99001", delivery_id="delivery_02", start_ms=10000, end_ms=18000,
                     playbacks_at_start=10, playbacks_at_end=5, cta_clicks=0, reported_on=c.sb.request.as_of)
    c.sb = c.sb.model_copy(update={"segments": [*c.sb.segments, seg]})
    dur = {"ad_13": 10005.0, "ad_12": 18000.0}
    src = ["video-segment_99001"]
    for ref in ("Extend ad_13 at 00:14; borrow the ad_12 scene at 00:05",   # ad_13 is 10 s long
                "00:14 in ad_13 shows the end card; use the ad_12 opening",
                "ad_13's 00:14 end card"):
        v = verify_with(c, _rec(c, reference=ref, source_ids=src), dur)
        assert "CITATION_UNKNOWN" in {x.code for x in v.violations}, ref
    for ref in ("Borrow the scene from ad_12 at 00:14",          # bound to the 18 s source: valid
                "00:14 in ad_12, moved into ad_13 at 00:03",
                "ad_13 at 00:08 and ad_12 at 00:14",
                # bound to nothing (the ad is far away): the longest candidate video, as before
                "00:14 in the played window shows the scene that contrasts with the ad_13 opening"):
        assert verify_with(c, _rec(c, reference=ref, source_ids=src), dur).accepted, ref
    # a time bound to two ads at once is checked against the longer one; past the shorter one is an advisory
    v = verify_with(c, _rec(c, reference="ad_13/ad_12 at 00:14", source_ids=src), dur)
    assert v.accepted and any(x.code == "CITATION_UNKNOWN" for x in v.advisories)


def test_timestamp_attribution_review_variants():
    """Independent review (analysis/redteam_p5/review_freeze_prep): sentence ends, nearest ad, ranges, new ideas."""
    c = Case("case_01")
    c.reg.add([Deliverable(kind="timestamp_citation", description="Cite the video timing", spans=SPAN)])
    seg = SegmentRow(segment_report_id="video-segment_99001", delivery_id="delivery_02", start_ms=10000, end_ms=18000,
                     playbacks_at_start=10, playbacks_at_end=5, cta_clicks=0, reported_on=c.sb.request.as_of)
    c.sb = c.sb.model_copy(update={"segments": [*c.sb.segments, seg]})
    dur = {"ad_13": 10005.0, "ad_12": 18000.0}
    src = ["video-segment_99001"]
    for end in (".", "!", "?"):  # a sentence end separates the time from the next sentence's ad
        ref = f"Use the scene from ad_12 after the intro at 00:14{end} Cut ad_13 first."
        assert verify_with(c, _rec(c, reference=ref, source_ids=src), dur).accepted, ref
    for ref in ("ad_13 at 00:14, then use ad_12 at 00:03",   # nearest ad wins
                "ad_13 at 00:08-00:14",                       # both range ends belong to ad_13
                "ad_13 at 00:08 to 00:14",
                "00:08–00:14 in ad_13"):
        v = verify_with(c, _rec(c, reference=ref, source_ids=src), dur)
        assert "CITATION_UNKNOWN" in {x.code for x in v.violations}, ref
    assert verify_with(c, _rec(c, reference="ad_12 at 00:08-00:14", source_ids=src), dur).accepted
    # a new idea (no recipient ad) still gets the length check of a named source video
    v = verify_with(c, _rec(c, reference="00:14 in ad_13 shows the presenter", ad_variant_id=None, source_ids=[]), dur)
    assert "CITATION_UNKNOWN" in {x.code for x in v.violations}
    v = verify_with(c, _rec(c, reference="00:09 in ad_13 shows the presenter", ad_variant_id=None, source_ids=[]), dur)
    assert "CITATION_UNKNOWN" not in {x.code for x in v.violations}


def test_timestamp_deliverable_needs_a_parseable_timestamp():
    """Review P5: '00:61' and '10:01 AM' are not video timestamps and do not satisfy timestamp_citation."""
    c = Case("case_01")
    c.reg.add([Deliverable(kind="timestamp_citation", description="Cite the video timing", spans=SPAN)])
    for ref in ("00:61", "at 10:01 AM"):
        assert "DELIVERABLE_MISSING" in codes(verify_with(c, _rec(c, reference=ref), {"ad_13": 10005.0})), ref


def verify_with(c: Case, plan, durations):
    from orchestrate.verify import verify
    return verify(c.sb, plan, c.reg, c.ledger(), c.m, media_durations=durations)


# ---------------------------------------------------------------- P5-21

@pytest.fixture(scope="module")
def media(tmp_path_factory):
    from orchestrate.media import MediaService
    with MediaService(DATA, tmp_path_factory.mktemp("media")) as m:
        yield m


def _media_tools(c: Case, media, segments):
    sb = c.sb.model_copy(update={"segments": segments})
    st, _ = build_state(sb, Settings(), media, Ledger, Register)
    return st, CaseTools(st)


def test_inspect_media_rejects_a_delivery_of_another_ad(media):
    c = Case("case_01")
    st, tools = _media_tools(c, media, list(c.sb.segments))
    res, imgs = asyncio.run(tools.call("inspect_media", {"ad_id": "ad_13", "delivery_id": "delivery_02",
                                                        "mode": "played_window"}, "x"))
    assert not res.get("ok") and imgs == []
    assert res["error"]["code"] == "DELIVERY_MISMATCH" and "delivery_03" in res["error"]["message"]
    assert st.images_used == 0


def test_inspect_media_samples_only_inside_disjoint_segments(media):
    c = Case("case_01")
    spans = [(1000, 1200), (3500, 3700)]
    segs = [SegmentRow(segment_report_id=f"video-segment_9900{i}", delivery_id="delivery_03", start_ms=a, end_ms=b,
                       playbacks_at_start=100, playbacks_at_end=90, cta_clicks=0, reported_on=c.sb.request.as_of)
            for i, (a, b) in enumerate(spans)]
    _, tools = _media_tools(c, media, segs)
    res, _ = asyncio.run(tools.call("inspect_media", {"ad_id": "ad_13", "delivery_id": "delivery_03",
                                                     "mode": "played_window"}, "x"))
    assert res["ok"] and [list(w) for w in res["played_window_ms"]] == [[1000, 1200], [3500, 3700]]
    for f in res["frames"]:
        assert any(f["displayed_from_ms"] < b and f["displayed_to_ms"] > a for a, b in spans), f
        assert f["in_played_window"] is True


def test_inspect_media_whole_video_fallback_frames_are_marked_outside(media):
    c = Case("case_01")
    _, tools = _media_tools(c, media, [g for g in c.sb.segments if g.delivery_id != "delivery_01"])
    res, _ = asyncio.run(tools.call("inspect_media", {"ad_id": "ad_13", "delivery_id": "delivery_01",
                                                     "mode": "played_window"}, "x"))
    assert res["ok"] and res["played_window_ms"] is None and res["frames"]
    assert all(f["in_played_window"] is False for f in res["frames"])
    assert "outside" in res["note"]


def test_submit_plan_passes_video_durations_to_the_verifier(media):
    c = Case("case_01")
    st, tools = _media_tools(c, media, list(c.sb.segments))
    dur = tools._video_durations()
    assert set(dur) == {"ad_13"} and 9000 < dur["ad_13"] < 11000
