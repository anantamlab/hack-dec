"""Media service: images and video frames for the model (pillow + PyAV, no system ffmpeg).

Frame semantics (final_architecture.md section 9): a requested time `t` returns the DISPLAYED
frame, i.e. the latest frame whose presentation time is <= t. Its displayed interval is
[pts_ms, next_pts_ms). The last frame is displayed until the end of the stream
(last pts + last packet duration). Times are milliseconds of the original video.

Thread safety: every decode opens its own container (PyAV containers are not shared), the
in-memory index caches are guarded by a lock, and the pixel cache is a diskcache.Cache, which is
safe across threads and processes. Pixel cache keys = content sha256 + transform.
"""
from __future__ import annotations

import bisect
import hashlib
import io
import math
import threading
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any

import av
import diskcache
from PIL import Image, ImageDraw, ImageFont, ImageOps

from orchestrate.contracts.sandbox import Ad

__all__ = ["MediaError", "MediaService", "format_ts"]

_JPEG_QUALITY = 85
_VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}
# Version of the `sample` time-placement rule. Bump it when the rule changes. The pixel cache holds
# single frames keyed by exact pts (never a sampled set or a sheet), so a new rule cannot reuse a
# stale selection; run checkpoints see the change through the build digest (pipeline.build_digest).
SAMPLER_VERSION = 2


def _sample_offsets(total: Fraction, n: int) -> list[Fraction]:
    """Offsets (ms from the start of the window union) of the n sample times.

    v2: offset 0 (the frame displayed at the window start) and the midpoints of slices 2..n of n
    equal slices. v1 used the midpoints of all n slices, so a short opening shot (shorter than
    half a slice) was never shown (P5-19). The count, and so the image budget, is unchanged.
    """
    return [Fraction(0)] + [total * (2 * k + 1) / (2 * n) for k in range(1, n)]


class MediaError(Exception):
    """Typed media failure. code: MEDIA_UNAVAILABLE | DECODE_ERROR | OUT_OF_RANGE | BAD_ARGUMENT."""

    def __init__(self, code: str, message: str, path: str | None = None) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.path = path

    def to_dict(self) -> dict:
        return {"code": self.code, "message": self.message, "path": self.path}


def format_ts(ms: float) -> str:
    """mm:ss.mmm; the label time is rounded up so it lies inside [pts, next_pts)."""
    total = max(0, math.ceil(ms - 1e-9))
    m, rem = divmod(total, 60_000)
    s, milli = divmod(rem, 1000)
    return f"{m:02d}:{s:02d}.{milli:03d}"


@dataclass(frozen=True)
class _VideoIndex:
    sha256: str
    width: int
    height: int
    fps: Fraction | None
    time_base: Fraction
    pts: tuple[int, ...]  # sorted presentation timestamps (stream time base)
    end_pts: int  # end of the last displayed interval

    def ms(self, pts: int) -> Fraction:
        return pts * self.time_base * 1000

    @property
    def duration_ms(self) -> Fraction:
        return self.ms(self.end_pts)

    def interval(self, i: int) -> tuple[Fraction, Fraction]:
        nxt = self.pts[i + 1] if i + 1 < len(self.pts) else self.end_pts
        return self.ms(self.pts[i]), self.ms(nxt)

    def index_at(self, t_ms: Fraction) -> int:
        """Index of the displayed frame at t (latest pts <= t)."""
        target = t_ms / 1000 / self.time_base  # in stream ticks (may be fractional)
        i = bisect.bisect_right(self.pts, target) - 1
        return max(i, 0)


def _num(ms: Fraction) -> float:
    """Reported time: rounded UP to 0.001 ms. With request times floored to 0.001 ms (see
    `_as_fraction`), `pts_ms <= t < next_pts_ms` then holds exactly for the reported numbers, and
    asking for `next_pts_ms` returns the next frame."""
    return float(Fraction(math.ceil(ms * 1000), 1000))


class MediaService:
    def __init__(self, dataset_root: Path, cache_dir: Path) -> None:
        self.root = Path(dataset_root).resolve()
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._pixels = diskcache.Cache(str(self.cache_dir / "media_pixels"), size_limit=2**30)
        self._lock = threading.Lock()
        self._sha: dict[tuple[str, int, int], str] = {}
        self._video: dict[str, _VideoIndex] = {}  # by sha256
        self._image_meta: dict[str, tuple[int, int]] = {}  # by sha256

    # ---- lifecycle -----------------------------------------------------------
    def close(self) -> None:
        self._pixels.close()

    def __enter__(self) -> MediaService:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # ---- paths and hashes ----------------------------------------------------
    def _resolve(self, path: str) -> Path:
        rel = str(path).replace("\\", "/").lstrip("/")
        p = (self.root / rel).resolve()
        if self.root != p and self.root not in p.parents:
            raise MediaError("MEDIA_UNAVAILABLE", "path is outside the dataset root", path)
        if not p.is_file():
            raise MediaError("MEDIA_UNAVAILABLE", "file not found", path)
        return p

    def _sha256(self, p: Path) -> str:
        st = p.stat()
        key = (str(p), st.st_size, st.st_mtime_ns)
        with self._lock:
            hit = self._sha.get(key)
        if hit:
            return hit
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        digest = h.hexdigest()
        with self._lock:
            self._sha[key] = digest
        return digest

    def content_sha256(self, path: str) -> str | None:
        """sha256 of the file bytes (cached per path, size and mtime); None when missing or outside."""
        try:
            return self._sha256(self._resolve(path))
        except (MediaError, OSError):
            return None

    @staticmethod
    def _is_video(p: Path) -> bool:
        return p.suffix.lower() in _VIDEO_EXT

    # ---- probing -------------------------------------------------------------
    def _video_index(self, p: Path, path: str) -> _VideoIndex:
        sha = self._sha256(p)
        with self._lock:
            hit = self._video.get(sha)
        if hit:
            return hit
        try:
            with av.open(str(p)) as c:
                if not c.streams.video:
                    raise MediaError("DECODE_ERROR", "no video stream", path)
                s = c.streams.video[0]
                tb = Fraction(s.time_base)
                width, height = s.codec_context.width, s.codec_context.height
                fps = Fraction(s.average_rate) if s.average_rate else None
                pts: list[int] = []
                last_end = 0
                for pk in c.demux(s):
                    if pk.pts is None:
                        continue
                    pts.append(pk.pts)
                    last_end = max(last_end, pk.pts + (pk.duration or 0))
        except MediaError:
            raise
        except Exception as e:  # noqa: BLE001 - every PyAV failure is a decode error
            raise MediaError("DECODE_ERROR", f"{type(e).__name__}: {e}", path) from e
        if not pts:
            raise MediaError("DECODE_ERROR", "video has no frames", path)
        pts.sort()
        if last_end <= pts[-1]:  # no packet duration: use the median frame step, else 1/fps
            steps = sorted(b - a for a, b in zip(pts, pts[1:]))
            step = steps[len(steps) // 2] if steps else (int(1 / (fps * tb)) if fps else 1)
            last_end = pts[-1] + max(step, 1)
        idx = _VideoIndex(sha, width, height, fps, tb, tuple(pts), last_end)
        with self._lock:
            self._video[sha] = idx
        return idx

    def _image_size(self, p: Path, path: str) -> tuple[str, int, int]:
        sha = self._sha256(p)
        with self._lock:
            hit = self._image_meta.get(sha)
        if hit:
            return sha, *hit
        img = self._open_image(p, path)
        size = img.size
        with self._lock:
            self._image_meta[sha] = size
        return sha, *size

    def probe(self, path: str) -> dict:
        """Metadata of one file: path, kind, sha256, width, height, duration_ms, fps, frames."""
        p = self._resolve(path)
        if self._is_video(p):
            idx = self._video_index(p, path)
            return {"path": path, "kind": "video", "sha256": idx.sha256, "width": idx.width,
                    "height": idx.height, "duration_ms": _num(idx.duration_ms),
                    "fps": round(float(idx.fps), 3) if idx.fps else None, "frames": len(idx.pts)}
        sha, w, h = self._image_size(p, path)
        return {"path": path, "kind": "image", "sha256": sha, "width": w, "height": h,
                "duration_ms": None, "fps": None, "frames": None}

    def assets(self, ad: Ad) -> list[dict]:
        """One entry per media panel of the ad. A missing or broken file gives `error` (a code)."""
        out = []
        for m in ad.media:
            entry: dict[str, Any] = {"path": m.path, "panel": m.panel, "kind": m.kind, "sha256": None,
                                     "width": None, "height": None, "duration_ms": None, "fps": None}
            try:
                meta = self.probe(m.path)
                entry.update({k: meta[k] for k in ("sha256", "width", "height", "duration_ms", "fps")})
                if meta["kind"] != m.kind:
                    entry["kind_detected"] = meta["kind"]
            except MediaError as e:
                entry["error"] = e.code
                entry["error_message"] = e.message
            out.append(entry)
        return out

    # ---- pixels ---------------------------------------------------------------
    @staticmethod
    def _open_image(p: Path, path: str) -> Image.Image:
        try:
            with Image.open(p) as im:
                im.load()
                return ImageOps.exif_transpose(im).convert("RGB")
        except Exception as e:  # noqa: BLE001
            raise MediaError("DECODE_ERROR", f"{type(e).__name__}: {e}", path) from e

    @staticmethod
    def _crop_box(crop: tuple | None, w: int, h: int, path: str) -> tuple[int, int, int, int] | None:
        """crop = (left, top, right, bottom): ints are pixels; floats in [0, 1] are fractions."""
        if crop is None:
            return None
        if len(crop) != 4:
            raise MediaError("BAD_ARGUMENT", "crop needs 4 values (left, top, right, bottom)", path)
        if all(isinstance(v, float) for v in crop) and all(0.0 <= v <= 1.0 for v in crop):
            box = (round(crop[0] * w), round(crop[1] * h), round(crop[2] * w), round(crop[3] * h))
        else:
            box = tuple(int(round(v)) for v in crop)
        left, top, right, bottom = max(0, box[0]), max(0, box[1]), min(w, box[2]), min(h, box[3])
        if right <= left or bottom <= top:
            raise MediaError("BAD_ARGUMENT", f"empty crop {crop} for {w}x{h}", path)
        return left, top, right, bottom

    @staticmethod
    def _encode(img: Image.Image, long_edge: int | None) -> bytes:
        img = img.convert("RGB")
        if long_edge and max(img.size) > long_edge:
            scale = long_edge / max(img.size)
            img = img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))),
                             Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=_JPEG_QUALITY)
        return buf.getvalue()

    def _cached(self, key: str, make) -> bytes:
        hit = self._pixels.get(key)
        if hit is not None:
            return hit
        data = make()
        self._pixels.set(key, data)
        return data

    def image(self, path: str, long_edge: int = 768, crop: tuple | None = None) -> bytes:
        """JPEG of an image (crop first, then downscale to `long_edge`; 0/None keeps native size).

        For a video, returns the displayed frame at t=0.
        """
        p = self._resolve(path)
        if self._is_video(p):
            return self.frame_at(path, 0, long_edge=long_edge, crop=crop)["jpeg"]
        sha, w, h = self._image_size(p, path)
        box = self._crop_box(crop, w, h, path)

        def make() -> bytes:
            img = self._open_image(p, path)
            return self._encode(img.crop(box) if box else img, long_edge)

        return self._cached(f"img|{sha}|{box}|{long_edge}", make)

    def _decode_frame(self, p: Path, path: str, idx: _VideoIndex, i: int) -> Image.Image:
        target = idx.pts[i]
        try:
            for attempt in ("seek", "scan"):
                with av.open(str(p)) as c:
                    s = c.streams.video[0]
                    if attempt == "seek":
                        c.seek(target, stream=s, backward=True, any_frame=False)
                    for frame in c.decode(s):
                        if frame.pts is None or frame.pts < target:
                            continue
                        if frame.pts == target:
                            return frame.to_image()
                        break  # overshoot: the seek landed after the target; scan from the start
        except MediaError:
            raise
        except Exception as e:  # noqa: BLE001
            raise MediaError("DECODE_ERROR", f"{type(e).__name__}: {e}", path) from e
        raise MediaError("DECODE_ERROR", f"frame pts {target} not decodable", path)

    def _frame(self, p: Path, path: str, idx: _VideoIndex, i: int, long_edge: int | None,
               crop: tuple | None, t_ms: Fraction | None) -> dict:
        box = self._crop_box(crop, idx.width, idx.height, path)

        def make() -> bytes:
            img = self._decode_frame(p, path, idx, i)
            return self._encode(img.crop(box) if box else img, long_edge)

        jpeg = self._cached(f"frame|{idx.sha256}|{idx.pts[i]}|{box}|{long_edge}", make)
        start, end = idx.interval(i)
        out = {"path": path, "frame_index": i, "pts_ms": _num(start), "next_pts_ms": _num(end),
               "label": format_ts(start), "jpeg": jpeg}
        if t_ms is not None:
            out["t_ms"] = _num(t_ms)
        if box:
            out["crop"] = list(box)
        return out

    @staticmethod
    def _as_fraction(t: float | int | Fraction) -> Fraction:
        """Request time in ms, floored to 0.001 ms."""
        exact = t if isinstance(t, Fraction) else Fraction(str(t)) if isinstance(t, float) else Fraction(t)
        return Fraction(math.floor(exact * 1000), 1000)

    def frame_at(self, path: str, t_ms: float, long_edge: int = 768, crop: tuple | None = None) -> dict:
        """Displayed frame at t: {"jpeg", "pts_ms", "next_pts_ms", "frame_index", "label", "t_ms"}.

        Invariant: pts_ms <= t_ms < next_pts_ms. t outside [0, duration) -> OUT_OF_RANGE.
        """
        p = self._resolve(path)
        if not self._is_video(p):
            raise MediaError("BAD_ARGUMENT", "frame_at needs a video", path)
        idx = self._video_index(p, path)
        t = self._as_fraction(t_ms)
        if t < 0 or t >= idx.duration_ms:
            raise MediaError("OUT_OF_RANGE", f"t={float(t)} ms outside [0, {_num(idx.duration_ms)})", path)
        return self._frame(p, path, idx, idx.index_at(t), long_edge, crop, t)

    def _union(self, idx: _VideoIndex, windows: list[tuple[int, int]] | None, path: str) -> list[tuple[Fraction, Fraction]]:
        dur = idx.duration_ms
        raw = [(Fraction(0), dur)] if windows is None else [
            (max(Fraction(0), self._as_fraction(a)), min(dur, self._as_fraction(b))) for a, b in windows]
        raw = sorted((a, b) for a, b in raw if b > a)
        merged: list[tuple[Fraction, Fraction]] = []
        for a, b in raw:
            if merged and a <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], b))
            else:
                merged.append((a, b))
        if not merged:
            raise MediaError("OUT_OF_RANGE", f"no window overlaps [0, {_num(dur)}) ms", path)
        return merged

    def frame_times(self, path: str, windows: list[tuple[int, int]] | None = None) -> list[dict]:
        """Every displayed frame whose interval intersects the window union (no pixels; for dense mode)."""
        p = self._resolve(path)
        idx = self._video_index(p, path)
        out = []
        for a, b in self._union(idx, windows, path):
            for i in range(idx.index_at(a), len(idx.pts)):
                start, end = idx.interval(i)
                if start >= b:
                    break
                if end > a:
                    out.append({"frame_index": i, "pts_ms": _num(start), "next_pts_ms": _num(end)})
        return list({d["frame_index"]: d for d in out}.values())

    def sample(self, path: str, windows: list[tuple[int, int]] | None, n: int, long_edge: int = 768) -> list[dict]:
        """Up to n displayed frames inside the union of windows (half-open, ms): the frame displayed at
        the union start, then evenly spaced times (see `_sample_offsets`).

        Each requested time t lies inside a window and inside the frame's displayed interval, so the
        frame's interval intersects the window. Duplicate frames are dropped; order is by time.
        """
        if n < 1:
            raise MediaError("BAD_ARGUMENT", "n must be >= 1", path)
        p = self._resolve(path)
        if not self._is_video(p):
            raise MediaError("BAD_ARGUMENT", "sample needs a video", path)
        idx = self._video_index(p, path)
        union = self._union(idx, windows, path)
        total = sum(b - a for a, b in union)
        picks: dict[int, tuple[Fraction, tuple[Fraction, Fraction]]] = {}
        for off in _sample_offsets(total, n):
            for a, b in union:
                if off < b - a:
                    t = a + off
                    break
                off -= b - a
            else:  # pragma: no cover - arithmetic guard
                a, b = union[-1]
                t = b - Fraction(1, 1000)
            t_ms = Fraction(math.floor(t * 1000), 1000)  # ms with 3 decimals, still inside [a, b)
            if t_ms < a:
                t_ms = t
            picks.setdefault(idx.index_at(t_ms), (t_ms, (a, b)))
        out = []
        for i, (t, (a, b)) in sorted(picks.items()):
            fr = self._frame(p, path, idx, i, long_edge, None, t)
            fr["window"] = [_num(a), _num(b)]
            out.append(fr)
        return out

    def contact_sheet(self, frames: list[dict], cols: int = 4, cell_long_edge: int = 256) -> bytes:
        """One JPEG grid of the frames, each labelled `mm:ss.mmm` (its `label`, else from pts_ms)."""
        if not frames:
            raise MediaError("BAD_ARGUMENT", "no frames for a contact sheet")
        cols = max(1, min(cols, len(frames)))
        thumbs = []
        for f in frames:
            try:
                with Image.open(io.BytesIO(f["jpeg"])) as im:
                    im = im.convert("RGB")
                    im.thumbnail((cell_long_edge, cell_long_edge), Image.Resampling.LANCZOS)
                    thumbs.append(im.copy())
            except Exception as e:  # noqa: BLE001
                raise MediaError("DECODE_ERROR", f"frame jpeg: {type(e).__name__}: {e}") from e
        label_h, pad = 18, 4
        cw = max(t.width for t in thumbs) + 2 * pad
        ch = max(t.height for t in thumbs) + label_h + 2 * pad
        rows = math.ceil(len(thumbs) / cols)
        sheet = Image.new("RGB", (cols * cw, rows * ch), (24, 24, 24))
        draw = ImageDraw.Draw(sheet)
        font = ImageFont.load_default()
        for k, (f, t) in enumerate(zip(frames, thumbs)):
            x, y = (k % cols) * cw + pad, (k // cols) * ch + pad
            sheet.paste(t, (x, y))
            label = f.get("label") or (format_ts(f["pts_ms"]) if f.get("pts_ms") is not None else str(k + 1))
            draw.text((x, y + t.height + 2), label, fill=(255, 255, 255), font=font)
        buf = io.BytesIO()
        sheet.save(buf, format="JPEG", quality=_JPEG_QUALITY)
        return buf.getvalue()
