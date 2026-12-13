"""F4 trace: do cell metrics depend on delivery order? Dev cases only, offline, no model.

Run from code/: .venv/Scripts/python.exe ../analysis/generalization_p56/f4_trace/f4_trace.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "code"))

from orchestrate.calc import metrics as M
from orchestrate.gateway import Dataset

CELLS = [("case_107", ("scope_160", "ad_156")), ("case_412", ("scope_135", "ad_146")),
         ("case_457", ("scope_189", "ad_167")), ("case_565", ("scope_239", "ad_184"))]


def norm(x):
    if isinstance(x, dict):
        return {k: norm(v) for k, v in x.items()}
    if isinstance(x, list):
        return sorted((norm(v) for v in x), key=lambda v: json.dumps(v, sort_keys=True))
    return x


ds = Dataset(Path("../dataset"))
reqs = {r.case_id: r for r in ds.requests(Path("../dataset/marketing_requests.csv"))}
out = {}
for cid, cell in CELLS:
    sb = ds.sandbox(reqs[cid])
    dl = sb.deliveries_of(*cell)
    a = json.loads(M._metrics(sb, dl, *cell, None).model_dump_json())
    b = json.loads(M._metrics(sb, list(reversed(dl)), *cell, None).model_dump_json())
    out[cid] = {"cell": "|".join(cell), "deliveries": len(dl), "exact_equal": a == b,
                "equal_ignoring_list_order": norm(a) == norm(b)}
    print(cid, out[cid])
Path(__file__).with_name("results.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
