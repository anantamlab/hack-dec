# r2 helper: frames in [t0,t1] every step seconds, larger thumbnails.
import av, sys, os
from PIL import Image, ImageDraw
src, outp, t0, t1, step = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4]), float(sys.argv[5])
size = int(sys.argv[6]) if len(sys.argv) > 6 else 480
c = av.open(src); s = c.streams.video[0]
frames, nxt = [], t0
for f in c.decode(s):
    t = float(f.pts * s.time_base)
    if t > t1 + 1e-6: break
    if t + 1e-6 >= nxt:
        im = f.to_image(); im.thumbnail((size, size)); d = ImageDraw.Draw(im); d.rectangle([0,0,70,18], fill='black'); d.text((2,2), f'{t:.2f}s', fill='yellow')
        frames.append(im); nxt += step
cols = min(4, len(frames)); w, h = frames[0].size; rows = (len(frames)+cols-1)//cols
sheet = Image.new('RGB', (cols*w, rows*h))
for i, im in enumerate(frames): sheet.paste(im, ((i%cols)*w, (i//cols)*h))
sheet.save(outp, quality=85); print(outp, len(frames), f'{s.width}x{s.height}', f'dur={c.duration/1e6:.2f}')
