"""Render a review filmstrip per video for hand-labelled ground truth.

Thumbnails: one per second of video plus the pair (i-1, i) around every candidate cut from any
detector. Each thumbnail shows its frame index; a coloured bar on top marks detector votes for a cut
at that frame (red = numpy, green = ContentDetector, blue = AdaptiveDetector).

Usage: python filmstrip.py <detect.json> <out_dir> [name_filter]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import av
from PIL import Image, ImageDraw


def frames_by_index(path: str, want: set[int], h: int) -> dict[int, Image.Image]:
    got = {}
    with av.open(path) as c:
        s = c.streams.video[0]
        decoded = sorted(((fr.pts, fr) for fr in c.decode(s) if fr.pts is not None), key=lambda x: x[0])
        for i, (_, fr) in enumerate(decoded):
            if i in want:
                im = fr.to_image()
                got[i] = im.resize((max(1, round(im.width * h / im.height)), h))
    return got


def main(det_path: str, out_dir: str, filt: str = "") -> None:
    det = json.loads(Path(det_path).read_text())
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    for n, (p, r) in enumerate(det.items()):
        if filt and filt not in p:
            continue
        pts = r["pts_ms"]
        votes = {k: set(r[k]["cuts"]) for k in ("numpy", "content", "adaptive")}
        want = set()
        sec = 0.0
        for i, t in enumerate(pts):
            if t >= sec:
                want.add(i)
                sec += 1000.0
        for k in votes:
            for c in votes[k]:
                want |= {c - 1, c}
        want = {i for i in want if 0 <= i < len(pts)}
        th = 96
        ims = frames_by_index(p, want, th)
        idxs = sorted(ims)
        tw = max(im.width for im in ims.values())
        cols = 16
        rows = (len(idxs) + cols - 1) // cols
        cw, ch = tw + 4, th + 18
        sheet = Image.new("RGB", (cols * cw, rows * ch), "white")
        d = ImageDraw.Draw(sheet)
        for k, i in enumerate(idxs):
            x, y = (k % cols) * cw, (k // cols) * ch
            sheet.paste(ims[i], (x + 2, y + 6))
            for j, (name, col) in enumerate((("numpy", "red"), ("content", "green"), ("adaptive", "blue"))):
                if i in votes[name]:
                    d.rectangle([x + 2 + j * tw // 3, y, x + 2 + (j + 1) * tw // 3 - 1, y + 4], fill=col)
            d.text((x + 2, y + th + 6), f"{i} {pts[i] / 1000:.2f}", fill="black")
        sheet.save(Path(out_dir) / f"{n:02d}_{Path(p).stem[:30]}.png")


if __name__ == "__main__":
    main(*sys.argv[1:])
