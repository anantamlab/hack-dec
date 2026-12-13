"""Collect every inspect_media observation from p4.1 compliance traces (dev cases only).

Output: obs.json = list of {run, case, mid, call_id, ad_id, path, mode, question, frames:[{from_ms,to_ms,crop}],
image:bool, after_text} where after_text is all assistant text + tool-call arguments emitted after the
observation (what the model said it saw). Holdout cases are refused.
"""
import json, sqlite3, sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
RUNS = Path("C:/Users/arsat/OneDrive/Desktop/hack-dec/wt-audit/runs")
RUN_IDS = ["cmp-p41-1", "cmp-p41-2", "cmp-p41-3", "int-rep581-1", "int-rep581-2", "int-rep581-3", "int-rep581-4",
           "int-rep581-5", "int-p41-1-d", "int-p41-2-d"]
cases = set((REPO / "analysis/autoresearch/integration/compliance_cases.txt").read_text().replace(",", " ").split())
split = json.loads((REPO / "analysis/audit_b0/split.json").read_text())
holdout = set(split["holdout"])
assert not (cases & holdout), "compliance list touches holdout"
ads = {a: m for a, m in sqlite3.connect(REPO / "dataset/ads.sqlite").execute("select ad_id, media_path from ads")}

out = []
for run in RUN_IDS:
    for tf in sorted((RUNS / run / "traces").glob("*.jsonl")):
        case = tf.stem
        if case not in cases:
            continue
        assert case not in holdout
        recs = [json.loads(l) for l in tf.read_text(encoding="utf-8").splitlines() if l.strip()]
        args = {}
        for i, r in enumerate(recs):
            if r.get("kind") == "assistant":
                for tc in r.get("tool_calls") or []:
                    args[tc["id"]] = tc.get("arguments") or {}
            if r.get("kind") == "tool" and r.get("name") == "inspect_media" and (r.get("result") or {}).get("ok"):
                a = args.get(r["call_id"], {})
                res = r["result"]
                after = []
                for r2 in recs[i + 1:]:
                    if r2.get("kind") == "assistant":
                        after.append(" ".join(r2.get("content") or []))
                        for tc in r2.get("tool_calls") or []:
                            after.append(json.dumps(tc.get("arguments"), ensure_ascii=False))
                fr = res.get("frames") or []
                path = ads.get(a.get("ad_id"), "")
                out.append({"run": run, "case": case, "mid": res.get("observation_id"), "call_id": r["call_id"],
                            "ad_id": a.get("ad_id"), "path": path, "mode": a.get("mode"),
                            "question": a.get("question"), "crop_box": a.get("crop_box"),
                            "image": path.endswith((".jpg", ".jpeg", ".png")),
                            "frames": [{"from_ms": f.get("displayed_from_ms"), "to_ms": f.get("displayed_to_ms")}
                                       for f in fr if "displayed_from_ms" in f],
                            "after_text": "\n".join(after)})
dst = Path(sys.argv[1] if len(sys.argv) > 1 else "obs.json")
dst.write_text(json.dumps(out, ensure_ascii=False, indent=0), encoding="utf-8")
print(len(out), "observations;", len({(o['run'], o['case']) for o in out}), "case runs;",
      len({o['path'] for o in out}), "assets;", sum(len(o['frames']) or 1 for o in out), "frame refs")
