"""Show the first metric difference under id renumbering. python .../debug_one.py"""
import json, random, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import invariance as I
rng = random.Random(I.SEED); ids = I.collect_ids(); idmap = I.make_map(ids, "perm", rng); back = {v: k for k, v in idmap.items()}
d = Path(tempfile.mkdtemp()) / "perm"; I.build(d, idmap, False, rng)
base, _ = I.summarize(I.Dataset(I.SRC), None); got, _ = I.summarize(I.Dataset(d), back)
import collections
cnt = collections.Counter()
for o in I.OBJS:
    for c in base:
        A, B = base[c][o], got[c][o]
        if I.norm(A) != I.norm(B):
            cnt[(o, "same_objective" if A["objective_value"] == B["objective_value"] and A["total_usd"] == B["total_usd"] else "DIFFERENT_objective")] += 1
            if A["objective_value"] != B["objective_value"] and cnt[(o, "shown")] < 2:
                cnt[(o, "shown")] += 1; print(o, c, A["objective_value"], A["total_usd"], A["allocations"], "||", B["objective_value"], B["total_usd"], B["allocations"])
print(dict(cnt))
