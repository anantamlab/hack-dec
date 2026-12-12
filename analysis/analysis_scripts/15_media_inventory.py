"""Inventory media: file existence vs ads.media_path, formats, dimensions, video duration/fps/audio via ffprobe (read-only)."""
import sys, os, json, subprocess, collections; sys.path.insert(0, os.path.dirname(__file__))
from common import *
con = attach_all(); ads = q(con, "select * from ads.ads")
files = []
for dp, _, fs in os.walk(os.path.join(DS, "media")):
    for f in fs: files.append(os.path.relpath(os.path.join(dp, f), DS).replace(os.sep, "/"))
print("files on disk:", len(files), collections.Counter(os.path.splitext(f)[1].lower() for f in files))
paths = collections.defaultdict(list)
for a in ads:
    if a['media_path']:
        for p in a["media_path"].split("\n"): paths[p.strip()].append(a['ad_id'])
print("distinct media paths referenced:", len(paths), " ads with media:", sum(1 for a in ads if a['media_path']), " ads without:", sum(1 for a in ads if not a['media_path']))
print("multi-path ads (newline separated):", sum(1 for a in ads if "\n" in a["media_path"]), "| sample media_path with sep:", [a['media_path'][:150] for a in ads if ';' in a['media_path']][:1])
missing = [p for p in paths if p not in set(files)]; extra = [f for f in files if f not in paths]
print("referenced but missing on disk:", len(missing), missing[:5]); print("on disk but unreferenced:", len(extra), extra[:8])
print("media shared by >1 ad:", sum(1 for p, v in paths.items() if len(v) > 1))
from PIL import Image
info = {}; dims = collections.Counter(); fmts = collections.Counter()
for p in sorted(paths):
    fp = os.path.join(DS, p)
    if not os.path.exists(fp): continue
    if p.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
        im = Image.open(fp); dims[im.size] += 1; fmts[im.format] += 1; info[p] = dict(kind="image", size=im.size, fmt=im.format, bytes=os.path.getsize(fp))
    else:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,codec_name,width,height,r_frame_rate", "-of", "json", fp], capture_output=True, text=True)
        j = json.loads(r.stdout or "{}"); st = j.get("streams", [])
        v = next((s for s in st if s["codec_type"] == "video"), {}); a = next((s for s in st if s["codec_type"] == "audio"), None)
        info[p] = dict(kind="video", duration_s=round(float(j.get("format", {}).get("duration", 0)), 2), w=v.get("width"), h=v.get("height"), fps=v.get("r_frame_rate"), audio=bool(a), bytes=os.path.getsize(fp))
print("image formats:", fmts, "top dims:", dims.most_common(6))
vids = {p: i for p, i in info.items() if i['kind'] == 'video'}
print("videos:", len(vids), "with audio:", sum(1 for i in vids.values() if i['audio']), "durations min/med/max:", min(i['duration_s'] for i in vids.values()), sorted(i['duration_s'] for i in vids.values())[len(vids)//2], max(i['duration_s'] for i in vids.values()), "res:", collections.Counter((i['w'], i['h']) for i in vids.values()).most_common(4))
json.dump(info, open(os.path.join(os.path.dirname(__file__), "..", "raw", "media_inventory.json"), "w"), indent=0)
