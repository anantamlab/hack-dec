"""Helper for hand annotation: contact sheets of the media each eligible cell actually served.
For a video cell, frames are taken inside the played window [min segment_start, max segment_end]
of the cell's delivery (video_segment_metrics, original-video time); without segment rows, frames
span the whole video. Images are shown whole. Output: PNG sheets in the folder given by --out.
Usage: python media_sheets.py --out DIR case_N [case_M ...]
"""
import sys, os, json
import av
from PIL import Image, ImageDraw
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import data as D, evidence as EV

W = 300
FIRST = "--first" in sys.argv


def video_frames(path, t_list):
    out = []
    with av.open(path) as c:
        st = c.streams.video[0]
        dur = float(st.duration * st.time_base) if st.duration else float(c.duration / 1e6)
        for t in t_list:
            t = max(0, min(t, dur - 0.05))
            c.seek(int(t / st.time_base), stream=st, any_frame=False, backward=True)
            img = None
            for fr in c.decode(st):
                ft = float(fr.pts * st.time_base)
                img = fr.to_image()
                if ft >= t - 0.02:
                    break
            out.append((t, img))
    return out, dur


def sheet(d, cid, outdir, nframes=4):
    req = d.req(cid)
    E = EV.case_evidence(d, cid, req)
    rows = []
    for (ad, sc), c in sorted(E["cells"].items()):
        if not c["eligible"]:
            continue
        paths = [p for p in (d.ads[ad]["media_path"] or "").split("\n") if p]
        dl = c["deliveries"][0]["delivery_id"]
        segs = d.vid_by_del[dl]
        for p in paths:
            fp = os.path.join(D.D, p)
            if p.endswith(".mp4"):
                if segs:
                    a = min(s["segment_start_ms"] for s in segs) / 1000; b = max(s["segment_end_ms"] for s in segs) / 1000
                else:
                    a, b = None, None
                with av.open(fp) as cc:
                    dur = float(cc.duration / 1e6)
                if a is None:
                    a, b = 0, dur
                ts = [a + (b - a) * (i + 0.5) / nframes for i in range(nframes)]
                if FIRST:
                    ts = [0.1, 0.5, 0.9] + ts
                fr, dur = video_frames(fp, ts)
                rows.append((f"{ad}|{sc} {dl} win {a:.1f}-{b:.1f}s of {dur:.1f}s", [(f"{t:.1f}s", im) for t, im in fr]))
            else:
                rows.append((f"{ad}|{sc} image {os.path.basename(p)[:40]}", [("img", Image.open(fp).convert("RGB"))]))
    if not rows:
        return None
    cells = []
    for label, frs in rows:
        ims = []
        for t, im in frs:
            im = im.copy(); im.thumbnail((W, W))
            ims.append((t, im))
        cells.append((label, ims))
    width = max(sum(im.width + 4 for _, im in ims) for _, ims in cells) + 4
    height = sum(max(im.height for _, im in ims) + 22 for _, ims in cells) + 4
    S = Image.new("RGB", (max(width, 600), height), "white")
    dr = ImageDraw.Draw(S)
    y = 2
    for label, ims in cells:
        dr.text((4, y), label, fill="black")
        x = 4; y += 14
        for t, im in ims:
            S.paste(im, (x, y)); dr.text((x + 2, y + 2), t, fill="yellow")
            x += im.width + 4
        y += max(im.height for _, im in ims) + 8
    p = os.path.join(outdir, f"{cid}.png")
    S.save(p)
    return p


if __name__ == "__main__":
    out = sys.argv[sys.argv.index("--out") + 1]
    os.makedirs(out, exist_ok=True)
    d = D.Data()
    for cid in [a for a in sys.argv[1:] if a.startswith("case_")]:
        print(sheet(d, cid, out))
