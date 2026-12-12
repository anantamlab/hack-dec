"""Phase 4 Track A: delivery dimensions in the dossier; window-edge video sampling (constructed fixtures)."""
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


def test_sample_edges_shows_window_opening_and_closing_frames(tmp_path):
    from pathlib import Path

    from orchestrate.media import MediaService

    ds = Path(__file__).resolve().parents[2] / "dataset"
    video = sorted(p.relative_to(ds).as_posix() for p in (ds / "media").rglob("*.mp4"))[0]
    with MediaService(ds, tmp_path) as media:
        for windows in ([(4900, 10500)], [(0, 1000), (5000, 9733)], None):
            frames = media.sample(video, windows, 12, long_edge=64, edges=True)
            union = [(0, 10**9)] if windows is None else windows
            start, end = union[0][0], union[-1][1]
            assert frames[0]["pts_ms"] <= start < frames[0]["next_pts_ms"]  # the opening frame of the window
            if windows is not None:
                assert frames[-1]["pts_ms"] < end <= frames[-1]["next_pts_ms"] + 1  # the closing frame
            for fr in frames:
                assert any(a <= fr["t_ms"] < b for a, b in union)
            assert [f["pts_ms"] for f in frames] == sorted(f["pts_ms"] for f in frames)
            mid = media.sample(video, windows, 12, long_edge=64)
            assert mid[0]["pts_ms"] >= frames[0]["pts_ms"]


def test_inspect_media_played_window_sheet_uses_window_edges():
    from types import SimpleNamespace

    from orchestrate.contracts.tools import TOOL_ARG_MODELS
    from orchestrate.tools import VIDEO_SHEET_FRAMES, CaseState, CaseTools

    calls = []

    class FakeMedia:
        def sample(self, path, windows, n, long_edge=768, edges=False):
            calls.append((path, windows, n, edges))
            return [{"pts_ms": 4900.0, "next_pts_ms": 4941.7, "jpeg": b""}]

        def contact_sheet(self, frames):
            return b"sheet"

    class FakeLedger:
        def surface(self, ids, by):
            pass

        def add_observation(self, obs):
            return "M1"

    ad = SimpleNamespace(ad_id="ad_1", media=[SimpleNamespace(panel=0, kind="video", path="media/x/v.mp4")])
    segs = [SimpleNamespace(delivery_id="delivery_1", start_ms=4900, end_ms=7000, segment_report_id="video-segment_1"),
            SimpleNamespace(delivery_id="delivery_1", start_ms=7000, end_ms=10500, segment_report_id="video-segment_2")]
    st = CaseState(sb=SimpleNamespace(ads=[ad], segments=segs), metrics={}, ledger=FakeLedger(), register=None,
                   media=FakeMedia(), settings=SimpleNamespace(agent=SimpleNamespace(max_images_per_case=10)))
    args = TOOL_ARG_MODELS["inspect_media"].model_validate(
        {"ad_id": "ad_1", "delivery_id": "delivery_1", "mode": "played_window", "question": "q"})
    res, imgs = CaseTools(st)._t_inspect_media(args, "c1")
    assert calls == [("media/x/v.mp4", [(4900, 10500)], VIDEO_SHEET_FRAMES, True)] and VIDEO_SHEET_FRAMES == 12
    assert res["played_window_ms"] == [(4900, 10500)] and len(imgs) == 1
    assert "first and last of the window" in res["note"]
