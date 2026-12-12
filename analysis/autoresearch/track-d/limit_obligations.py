"""How often the model registers an obligation that restates an in-force ad limit, and NO_SEGMENTS follow-ups.

Usage: python limit_obligations.py <runs_dir> <run_id> [...]   (dev cases and samples only; asserts no holdout)
"""
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPLIT = json.loads((HERE.parents[1] / "audit_b0/split.json").read_text(encoding="utf-8"))
HOLD, DEV = set(SPLIT["holdout"]), set(SPLIT["dev"])

c = Counter()
cases_lim = set()
runs = Path(sys.argv[1])
for rid in sys.argv[2:]:
    for p in sorted((runs / rid / "traces").glob("case_*.jsonl")):
        if p.stem in HOLD or (rid.startswith("b0-full") and p.stem not in DEV):
            continue
        c["cases"] += 1
        ev = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
        last = max((e.get("attempt", 1) for e in ev), default=1)
        ev = [e for e in ev if e.get("attempt", 1) == last]
        calls = {}
        nos_turn = None
        turn = 0
        for e in ev:
            if e.get("kind") == "assistant":
                turn += 1
                for tc in e.get("tool_calls") or []:
                    calls[tc["id"]] = (turn, tc)
            if e.get("kind") == "tool" and e.get("name") == "register_obligations":
                t, tc = calls.get(e.get("call_id"), (0, None))
                items = ((tc or {}).get("arguments") or {}).get("add") or []
                res = (e.get("result") or {}).get("results") or []
                for it, r in zip(items, res):
                    srcs = [s.get("source", "") for s in it.get("spans") or [] if isinstance(s, dict)]
                    lim = any(s.startswith("ad-limit") for s in srcs)
                    if it.get("type") == "GroupCap":
                        n_cells = len(it.get("members") or [])
                        c[f"groupcap items lim={lim} cells={'1' if n_cells == 1 else '2+'} status={r.get('status')}"] += 1
                        if lim and r.get("status") == "rejected":
                            cases_lim.add((rid, p.stem))
            if e.get("kind") == "tool" and e.get("name") == "inspect_media" and not e.get("ok") \
                    and ((e.get("result") or {}).get("error") or {}).get("code") == "NO_SEGMENTS":
                c["no_segments errors"] += 1
                t, _ = calls.get(e.get("call_id"), (0, None))
                nos_turn = t
        if nos_turn:
            c["cases with NO_SEGMENTS"] += 1
            later = [tc for (t, tc) in calls.values() if t > nos_turn and tc["name"] == "inspect_media"]
            if later:
                c["...followed by a later inspect_media turn"] += 1
c["cases with a rejected limit-quoting GroupCap"] = len(cases_lim)
for k, v in sorted(c.items()):
    print(f"{v:5d}  {k}")
