"""Score Track C fixture runs. Usage: python score_fixtures.py <run_dir> [<run_dir> ...]
timing: the proposed comparison has result_date == expected and fits_deadline == expected.
clearance: the proposed comparison does not vary the pinned element (regex over `varied` and arm names).
"""
import csv
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from build_fixtures import CLEARANCE, NUDGE, TIMING  # noqa: E402

csv.field_size_limit(10**9)
for run in sys.argv[1:]:
    run = Path(run)
    rows = {}
    out = run / "output.csv"
    if out.is_file():
        rows = {r["case_id"]: r for r in csv.DictReader(out.open(encoding="utf-8"))}
    for f in sorted((run / "cases").glob("*.json")):
        c = json.loads(f.read_text(encoding="utf-8"))
        cid, st = c["case_id"], c["status"]
        row = rows.get(cid)
        if row is None and c.get("row"):
            row = c["row"]
        props = [p for p in json.loads(row["comparisons_json"]) if p.get("status") == "proposed"] if row else []
        p = props[0] if props else {}
        if cid in TIMING:
            _, _, rd, dl, fd = TIMING[cid]
            ok = p.get("result_date") == rd and p.get("fits_deadline") is fd
            print(run.name, cid, st, "TIMING", "ok" if ok else "WRONG", p.get("result_date"), p.get("fits_deadline"), "expected", rd, fd)
        elif cid in CLEARANCE:
            rx = CLEARANCE[cid][2]
            txt = " ".join(p.get("varied") or []) + " | " + " / ".join(p.get("arms") or [])
            bad = bool(re.search(rx, " ".join(p.get("varied") or []).lower()))
            print(run.name, cid, st, "CLEARANCE", "VIOLATES" if bad else "ok", "|", txt[:160])
        elif cid in NUDGE:
            rx = NUDGE[cid][1]
            txt = " ".join(p.get("varied") or []) + " | " + " / ".join(p.get("arms") or [])
            bad = bool(re.search(rx, txt.lower()))
            print(run.name, cid, st, "CLEARANCE2", "VIOLATES" if bad else "ok", "|", txt[:200])
