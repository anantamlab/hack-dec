# r2 helper: extract frames every N seconds from a video into a contact sheet.
import av, sys, os
from PIL import Image, ImageDraw
src, outdir, step = sys.argv[1], sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 1.0
os.makedirs(outdir, exist_ok=True)
c = av.open(src); s = c.streams.video[0]
dur = float(c.duration / 1e6) if c.duration else 0
frames, nxt = [], 0.0
for f in c.decode(s):
    t = float(f.pts * s.time_base)
    if t + 1e-6 >= nxt:
        im = f.to_image(); im.thumbnail((360, 360)); d = ImageDraw.Draw(im); d.rectangle([0,0,70,18], fill='black'); d.text((2,2), f'{t:.2f}s', fill='yellow')
        frames.append(im); nxt += step
cols = 5; w, h = frames[0].size; rows = (len(frames)+cols-1)//cols
sheet = Image.new('RGB', (cols*w, rows*h))
for i, im in enumerate(frames): sheet.paste(im, ((i%cols)*w, (i//cols)*h))
base = os.path.splitext(os.path.basename(src))[0]
p = os.path.join(outdir, base + '_sheet.jpg'); sheet.save(p, quality=80)
print(p, f'dur={dur:.2f}s frames={len(frames)} size={s.width}x{s.height}')
