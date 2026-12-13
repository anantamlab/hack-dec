"""Track C acceptance: media service (pillow + PyAV)."""
from __future__ import annotations

import io
import threading
import time
from pathlib import Path

import pytest
from PIL import Image

from orchestrate.contracts.sandbox import Ad, MediaRef
from orchestrate.media import MediaError, MediaService, format_ts

DATASET = Path(__file__).resolve().parents[2] / "dataset"
ALL_MEDIA = sorted(p.relative_to(DATASET).as_posix() for p in (DATASET / "media").rglob("*") if p.is_file())
VIDEOS = [p for p in ALL_MEDIA if p.endswith(".mp4")]
IMAGES = [p for p in ALL_MEDIA if p.endswith(".jpg")]


@pytest.fixture(scope="module")
def media(tmp_path_factory):
    svc = MediaService(DATASET, tmp_path_factory.mktemp("media_cache"))
    yield svc
    svc.close()


def _decode(jpeg: bytes) -> Image.Image:
    im = Image.open(io.BytesIO(jpeg))
    im.load()
    return im


def test_inventory_is_88_files():
    assert len(ALL_MEDIA) == 88 and len(VIDEOS) == 28 and len(IMAGES) == 60


def test_all_88_media_files_open(media):
    t0 = time.perf_counter()
    for path in ALL_MEDIA:
        meta = media.probe(path)
        assert len(meta["sha256"]) == 64 and meta["width"] > 0 and meta["height"] > 0, path
        if meta["kind"] == "video":
            assert meta["duration_ms"] > 1000 and 20 <= meta["fps"] <= 60, (path, meta)
            assert meta["frames"] > 10
        else:
            im = _decode(media.image(path, long_edge=256))
            assert max(im.size) <= 256
    assert time.perf_counter() - t0 < 60


def test_assets_of_ad_and_missing_file(media):
    ad = Ad(ad_id="ad_x", campaign_id="c", ad_copy=None, cta=None, ad_source="campaign", brand=None, is_peer=False,
            media=[MediaRef(path=VIDEOS[0], panel=0, kind="video"), MediaRef(path=IMAGES[0], panel=1, kind="image"),
                   MediaRef(path="media/none/missing.jpg", panel=2, kind="image")])
    a = media.assets(ad)
    assert [x["panel"] for x in a] == [0, 1, 2]
    assert a[0]["duration_ms"] > 0 and a[0]["fps"] > 0 and a[0]["sha256"]
    assert a[1]["duration_ms"] is None and a[1]["width"] > 0
    assert a[2]["error"] == "MEDIA_UNAVAILABLE"


@pytest.mark.parametrize("call", ["image", "frame_at", "probe"])
def test_missing_file_is_media_unavailable(media, call):
    with pytest.raises(MediaError) as e:
        if call == "frame_at":
            media.frame_at("media/none/missing.mp4", 0)
        else:
            getattr(media, call)("media/none/missing.jpg")
    assert e.value.code == "MEDIA_UNAVAILABLE"


def test_path_escape_is_rejected(media):
    with pytest.raises(MediaError) as e:
        media.image("../code/pytest.ini")
    assert e.value.code == "MEDIA_UNAVAILABLE"


def test_undecodable_file_is_decode_error(tmp_path):
    root = tmp_path / "ds"
    (root / "media").mkdir(parents=True)
    (root / "media" / "bad.mp4").write_bytes(b"not a video at all" * 10)
    (root / "media" / "bad.jpg").write_bytes(b"\xff\xd8garbage")
    with MediaService(root, tmp_path / "cache") as svc:
        for p in ("media/bad.mp4", "media/bad.jpg"):
            with pytest.raises(MediaError) as e:
                svc.probe(p)
            assert e.value.code == "DECODE_ERROR"


def test_frame_at_returns_displayed_frame(media):
    for path in VIDEOS[::4]:
        dur = media.probe(path)["duration_ms"]
        times = [0, 1, 33, 34, 400, 1000, 1001, 2417, dur / 2, dur - 40, dur - 1, int(dur) - 1 if int(dur) < dur else dur - 0.5]
        for t in times:
            fr = media.frame_at(path, t, long_edge=128)
            assert fr["pts_ms"] <= t < fr["next_pts_ms"], (path, t, fr["pts_ms"], fr["next_pts_ms"])
            assert fr["label"] == format_ts(fr["pts_ms"])
            assert max(_decode(fr["jpeg"]).size) <= 128


def test_frame_at_boundaries_and_neighbours(media):
    path = next(v for v in VIDEOS if "starbucks" in v)  # 30 fps, 33.333 ms frames
    a = media.frame_at(path, 0)
    assert a["pts_ms"] == 0 and a["frame_index"] == 0
    b = media.frame_at(path, a["next_pts_ms"])  # exactly the next pts -> next frame
    assert b["frame_index"] == 1 and b["pts_ms"] == a["next_pts_ms"]
    c = media.frame_at(path, 33)  # 33 ms is still frame 0 at 30 fps
    assert c["frame_index"] == 0
    dur = media.probe(path)["duration_ms"]
    with pytest.raises(MediaError) as e:
        media.frame_at(path, dur)
    assert e.value.code == "OUT_OF_RANGE"
    with pytest.raises(MediaError):
        media.frame_at(path, -1)


def test_frame_pixels_differ_over_time_and_cache_hits(media):
    path = VIDEOS[0]
    f1 = media.frame_at(path, 0, long_edge=64)["jpeg"]
    f2 = media.frame_at(path, 10_000, long_edge=64)["jpeg"]
    assert f1 != f2
    t0 = time.perf_counter()
    assert media.frame_at(path, 10_000, long_edge=64)["jpeg"] == f2
    assert time.perf_counter() - t0 < 0.5


def test_native_crop(media):
    img = IMAGES[0]
    meta = media.probe(img)
    crop = _decode(media.image(img, long_edge=0, crop=(10, 20, 110, 70)))
    assert crop.size == (100, 50)
    frac = _decode(media.image(img, long_edge=0, crop=(0.0, 0.0, 0.5, 0.5)))
    assert frac.size == (round(meta["width"] / 2), round(meta["height"] / 2))
    with pytest.raises(MediaError) as e:
        media.image(img, crop=(50, 50, 10, 10))
    assert e.value.code == "BAD_ARGUMENT"


def test_sample_stays_inside_window(media):
    for path in VIDEOS[::5]:
        frames = media.sample(path, [(400, 4400)], 6, long_edge=96)
        assert 1 <= len(frames) <= 6
        for fr in frames:
            assert 400 <= fr["t_ms"] < 4400
            assert fr["pts_ms"] <= fr["t_ms"] < fr["next_pts_ms"]
            assert fr["next_pts_ms"] > 400 and fr["pts_ms"] < 4400  # displayed interval intersects window
        assert [f["pts_ms"] for f in frames] == sorted(f["pts_ms"] for f in frames)


def test_sample_union_of_windows_and_unaligned_bounds(media):
    path = next(v for v in VIDEOS if "jbl" in v)
    windows = [(0, 1000), (2417, 2450), (5000, 9733), (800, 1200)]  # overlap merges; 33 ms window between frames
    frames = media.sample(path, windows, 12, long_edge=64)
    merged = [(0, 1200), (2417, 2450), (5000, 9733)]
    for fr in frames:
        assert any(a <= fr["t_ms"] < b for a, b in merged)
        assert any(fr["next_pts_ms"] > a and fr["pts_ms"] < b for a, b in merged)
    dense = media.frame_times(path, [(2417, 2450)])
    assert 1 <= len(dense) <= 3 and all(d["next_pts_ms"] > 2417 and d["pts_ms"] < 2450 for d in dense)
    whole = media.sample(path, None, 4, long_edge=64)
    assert len(whole) == 4
    with pytest.raises(MediaError) as e:
        media.sample(path, [(10**9, 10**9 + 5)], 3)
    assert e.value.code == "OUT_OF_RANGE"


def test_contact_sheet_decodes(media):
    frames = media.sample(VIDEOS[1], [(0, 5000)], 6, long_edge=160)
    sheet = _decode(media.contact_sheet(frames, cols=3))
    assert sheet.format == "JPEG" and sheet.width >= 3 * 100 and sheet.height >= 2 * 100
    assert format_ts(0) == "00:00.000" and format_ts(33.3667) == "00:00.034" and format_ts(61_005) == "01:01.005"


def test_thread_safe_parallel_decodes(tmp_path):
    with MediaService(DATASET, tmp_path / "c") as svc:
        results: dict[tuple, dict] = {}
        errors: list[Exception] = []

        def work(path, t):
            try:
                results[(path, t)] = svc.frame_at(path, t, long_edge=64)
            except Exception as e:  # noqa: BLE001
                errors.append(e)

        jobs = [(v, t) for v in VIDEOS[:6] for t in (0, 1500, 4000)]
        threads = [threading.Thread(target=work, args=j) for j in jobs]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        assert not errors and len(results) == len(jobs)
        for (path, t), fr in results.items():
            assert fr["pts_ms"] <= t < fr["next_pts_ms"]


def test_sample_includes_opening_displayed_frame_same_budget(media):
    """P5-19: an overview or played-window sheet shows the frame displayed at the window start."""
    for path in VIDEOS:
        whole = media.sample(path, None, 8, long_edge=64)
        assert whole[0]["frame_index"] == 0 and whole[0]["pts_ms"] <= 0 < whole[0]["next_pts_ms"]
        assert 1 <= len(whole) <= 8
    path = next(v for v in VIDEOS if "jbl" in v)
    played = media.sample(path, [(2417, 6000)], 8, long_edge=64)
    first = played[0]
    assert first["t_ms"] == 2417 and first["pts_ms"] <= 2417 < first["next_pts_ms"]
    assert 1 <= len(played) <= 8
