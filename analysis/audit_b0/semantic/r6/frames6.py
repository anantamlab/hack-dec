# r6 helper: extract frames every `step` seconds into outdir as a contact sheet.
import av, sys, os
from PIL import Image
src, out, step = sys.argv[1], sys.argv[2], float(sys.argv[3])
os.makedirs(out, exist_ok=True)
c = av.open(src); s = c.streams.video[0]
imgs = []; nxt = 0.0
for f in c.decode(s):
    t = float(f.pts * s.time_base)
    if t + 1e-6 >= nxt:
        im = f.to_image(); im.thumbnail((240, 240)); imgs.append((t, im)); nxt += step
print('duration', float(s.duration * s.time_base) if s.duration else None, 'frames', len(imgs))
W = max(i.width for _, i in imgs); H = max(i.height for _, i in imgs); cols = 6
rows = (len(imgs) + cols - 1) // cols
sheet = Image.new('RGB', (cols * W, rows * (H + 14)), 'white')
from PIL import ImageDraw
d = ImageDraw.Draw(sheet)
for k, (t, im) in enumerate(imgs):
    x, y = (k % cols) * W, (k // cols) * (H + 14)
    sheet.paste(im, (x, y + 14)); d.text((x + 2, y), f'{t:.2f}s', fill='black')
p = os.path.join(out, os.path.basename(src) + '.jpg'); sheet.save(p); print(p)
