"""Build code/tests/data/p57_supplementary_rows.json from runs/p5f-2-d (dev cases only, read-only).
Traces keep only the retrieval lines (user case packet, non-submit tool results) with their line numbers."""
import csv, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
RUN = (Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "runs") / "p5f-2-d"
CASES = ["case_36", "case_41", "case_50"]
dev = set(json.loads((ROOT / "analysis/audit_b0/split.json").read_text())["dev"])
assert set(CASES) <= dev
csv.field_size_limit(10 ** 8)
rows = {r["case_id"]: r for r in csv.DictReader(open(RUN / "output.csv", encoding="utf-8"))}
out = {"source": "runs/p5f-2-d (dev)", "rows": {}, "traces": {}}
for c in CASES:
    out["rows"][c] = rows[c]
    keep = []
    for i, raw in enumerate((RUN / "traces" / f"{c}.jsonl").read_text(encoding="utf-8").splitlines(), 1):
        d = json.loads(raw)
        if d.get("kind") == "message" and d.get("role") == "user":
            keep.append([i, {"kind": "message", "role": "user", "content": d.get("content")}])
        elif d.get("kind") == "tool":
            keep.append([i, {"kind": "tool", "name": d.get("name"),
                             "result": d.get("result") if d.get("name") != "submit_plan" else {}}])
    out["traces"][c] = keep
(ROOT / "code/tests/data/p57_supplementary_rows.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
print("ok", {c: len(v) for c, v in out["traces"].items()})
