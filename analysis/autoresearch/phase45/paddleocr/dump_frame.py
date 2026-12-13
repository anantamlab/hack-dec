"""Save the displayed frame at t ms (native resolution) as PNG, for hand labelling. Usage: dump_frame.py OUT_DIR path t_ms..."""
import sys
from fractions import Fraction
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO / "code"))
from orchestrate.media import MediaService  # noqa: E402

out, path, *ts = sys.argv[1:]
with MediaService(REPO / "dataset", Path(out) / "mcache") as ms:
    p = ms._resolve(path)
    idx = ms._video_index(p, path)
    for t in ts:
        i = idx.index_at(Fraction(t) + Fraction(1, 10000))
        img = ms._decode_frame(p, path, idx, i)
        dst = Path(out) / f"{Path(path).stem[:24]}_{int(float(idx.interval(i)[0]))}.png"
        img.save(dst)
        print(dst, img.size, float(idx.interval(i)[0]))
