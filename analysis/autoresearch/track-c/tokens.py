"""Per-case token and cost means of runs. Usage: python tokens.py <runs_dir> <run_id> ..."""
import glob
import json
import statistics as S
import sys

root = sys.argv[1]
for r in sys.argv[2:]:
    v = []
    for f in glob.glob(f"{root}/{r}/cases/*.json"):
        c = json.load(open(f, encoding="utf-8"))
        u = (c.get("detail") or {}).get("usage") or {}
        if not u:
            continue
        v.append((u.get("cost_usd", 0), u.get("input_tokens", 0), u.get("cached_input_tokens", 0),
                  u.get("output_tokens", 0), u.get("reasoning_tokens", 0), u.get("calls", 0), c["detail"].get("submits", 0)))
    if v:
        print(r, len(v), "cost", round(S.mean(x[0] for x in v), 5), "in", int(S.mean(x[1] for x in v)),
              "uncached", int(S.mean(x[1] - x[2] for x in v)), "out", int(S.mean(x[3] for x in v)),
              "reasoning", int(S.mean(x[4] for x in v)), "calls", round(S.mean(x[5] for x in v), 2),
              "submits", round(S.mean(x[6] for x in v), 2))
