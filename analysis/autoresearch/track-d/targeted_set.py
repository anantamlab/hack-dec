"""Targeted set for H2/H3: dev cases whose B0 trace (b0-full-muse-01) shows a rejected one-cell GroupCap
quoting an ad limit, or an inspect_media NO_SEGMENTS error. Dev cases only (asserts no holdout).
Writes targeted_cases.json."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
M = Path("C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26")
split = json.loads((HERE.parents[1] / "audit_b0/split.json").read_text(encoding="utf-8"))
dev, hold = set(split["dev"]), set(split["holdout"])
lim, seg = set(), set()
for cid in sorted(dev, key=lambda c: int(c.split("_")[1])):
    assert cid not in hold
    ev = [json.loads(l) for l in (M / "runs/b0-full-muse-01/traces" / f"{cid}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    last = max((e.get("attempt", 1) for e in ev), default=1)
    ev = [e for e in ev if e.get("attempt", 1) == last]
    calls = {tc["id"]: tc for e in ev if e.get("kind") == "assistant" for tc in e.get("tool_calls") or []}
    for e in ev:
        if e.get("kind") != "tool":
            continue
        if e.get("name") == "inspect_media" and ((e.get("result") or {}).get("error") or {}).get("code") == "NO_SEGMENTS":
            seg.add(cid)
        if e.get("name") == "register_obligations":
            items = ((calls.get(e.get("call_id")) or {}).get("arguments") or {}).get("add") or []
            for it, r in zip(items, (e.get("result") or {}).get("results") or []):
                if it.get("type") == "GroupCap" and r.get("status") == "rejected" and len(it.get("members") or []) == 1 \
                        and any(str(s.get("source", "")).startswith("ad-limit") for s in it.get("spans") or []):
                    lim.add(cid)
cases = sorted(lim | seg, key=lambda c: int(c.split("_")[1]))
out = {"method": "dev cases (split.json) whose b0-full-muse-01 trace has a rejected one-cell GroupCap quoting an ad-limit "
                  "id, or an inspect_media NO_SEGMENTS error", "limit_groupcap": sorted(lim), "no_segments": sorted(seg),
       "cases": cases}
(HERE / "targeted_cases.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
print(len(lim), len(seg), len(cases))
