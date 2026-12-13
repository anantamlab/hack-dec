"""Render adjudication sheets for candidate cuts where the three detectors disagree.

Each cell: frames i-2, i-1, i, i+1 of one candidate group, labelled "<id> <video> f<i> <votes>".
Usage: python adjudicate.py <detect.json> <out_dir>  -> sheets + candidates.json (id -> video, frame, votes)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import av
from PIL import Image, ImageDraw

KEYS = ("numpy", "content", "adaptive")


def groups(r: dict) -> list[tuple[list[int], str]]:
    allc = sorted(set().union(*(r[k]["cuts"] for k in KEYS)))
    gs: list[list[int]] = []
    for c in allc:
        if gs and c - gs[-1][-1] <= 2:
            gs[-1].append(c)
        else:
            gs.append([c])
    out = []
    for g in gs:
        who = "".join(k[0].upper() for k in KEYS if any(abs(c - x) <= 2 for x in r[k]["cuts"] for c in g))
        out.append((g, who))
    return out


def main(det_path: str, out_dir: str) -> None:
    det = json.loads(Path(det_path).read_text())
    cands = []
    for vi, (p, r) in enumerate(det.items()):
        for g, who in groups(r):
            if who != "NCA":
                cands.append({"id": len(cands), "video": p, "vi": vi, "frames": g, "votes": who})
    th, per_row, rows_per_sheet = 80, 4, 6
    cells = []
    by_video: dict[str, list[dict]] = {}
    for c in cands:
        by_video.setdefault(c["video"], []).append(c)
    for p, cs in by_video.items():
        want = {f for c in cs for f in range(c["frames"][0] - 2, c["frames"][0] + 2)}
        with av.open(p) as cont:
            dec = sorted(((fr.pts, fr) for fr in cont.decode(cont.streams.video[0]) if fr.pts is not None),
                         key=lambda x: x[0])
            ims = {}
            for i, (_, fr) in enumerate(dec):
                if i in want:
                    im = fr.to_image()
                    ims[i] = im.resize((round(im.width * th / im.height), th))
        for c in cs:
            f0 = c["frames"][0]
            fr = [ims[i] for i in range(f0 - 2, f0 + 2) if i in ims]
            w = sum(im.width + 2 for im in fr)
            cell = Image.new("RGB", (w, th + 14), "white")
            x = 0
            for im in fr:
                cell.paste(im, (x, 14))
                x += im.width + 2
            ImageDraw.Draw(cell).text((2, 1), f"#{c['id']} v{c['vi']} f{f0} {c['votes']}", fill="black")
            cells.append(cell)
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    cw = max(c.width for c in cells) + 10
    ch = th + 20
    per = per_row * rows_per_sheet
    for s in range(0, len(cells), per):
        part = cells[s:s + per]
        sheet = Image.new("RGB", (per_row * cw, ((len(part) + per_row - 1) // per_row) * ch), (200, 200, 200))
        for k, cell in enumerate(part):
            sheet.paste(cell, ((k % per_row) * cw, (k // per_row) * ch))
        sheet.save(Path(out_dir) / f"adj_{s // per:02d}.png")
    (Path(out_dir) / "candidates.json").write_text(json.dumps(cands))
    print(len(cands), "candidates")


if __name__ == "__main__":
    main(*sys.argv[1:])
