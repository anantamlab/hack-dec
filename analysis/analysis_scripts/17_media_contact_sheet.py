"""Build contact sheets (derived, outside dataset/) for visual inspection. Usage: 17_media_contact_sheet.py out.jpg video_path t1,t2,... | images img1 img2 ..."""
import sys, os, cv2, numpy as np
from PIL import Image, ImageDraw
def frames(video, times_s, w=240):
    cap = cv2.VideoCapture(video); out = []
    for t in times_s:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000); ok, fr = cap.read()
        if not ok: continue
        h = int(fr.shape[0] * w / fr.shape[1]); im = Image.fromarray(cv2.cvtColor(cv2.resize(fr, (w, h)), cv2.COLOR_BGR2RGB))
        ImageDraw.Draw(im).rectangle([0, 0, 60, 14], fill=(0, 0, 0)); ImageDraw.Draw(im).text((2, 1), f"{t:.1f}s", fill=(255, 255, 0)); out.append(im)
    return out
def sheet(ims, cols=4, pad=4):
    if not ims: return None
    cw = max(i.width for i in ims); ch = max(i.height for i in ims); rows = (len(ims) + cols - 1) // cols
    S = Image.new("RGB", (cols * (cw + pad), rows * (ch + pad)), (30, 30, 30))
    for k, im in enumerate(ims): S.paste(im, ((k % cols) * (cw + pad), (k // cols) * (ch + pad)))
    return S
if __name__ == "__main__":
    out = sys.argv[1]
    if sys.argv[2] == "images":
        ims = []
        for p in sys.argv[3:]:
            im = Image.open(p).convert("RGB"); r = 300 / im.height; im = im.resize((int(im.width * r), 300)); ims.append(im)
        S = sheet(ims, cols=len(ims))
    else:
        S = sheet(frames(sys.argv[2], [float(x) for x in sys.argv[3].split(",")]), cols=4)
    S.save(out, quality=82)
