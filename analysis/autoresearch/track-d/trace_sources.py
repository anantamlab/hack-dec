"""Sources of correction rounds and wasted model calls in B0 dev traces (dev cases only; asserts no holdout).

Usage: python trace_sources.py <runs_dir> <run_id> [<run_id> ...]
A "wasted call" = a model call whose every tool call failed (ok false) or was rejected
(register_obligations results all rejected, submit_plan rejected). Output tokens of such calls are summed.
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPLIT = json.loads((HERE.parents[1] / "audit_b0/split.json").read_text(encoding="utf-8"))
HOLD, DEV = set(SPLIT["holdout"]), set(SPLIT["dev"])


def norm(reason: str) -> str:
    r = re.sub(r"'[^']*'", "'X'", reason)
    r = re.sub(r"\b[a-z]+[-_]\w*\d+\b", "ID", r)
    r = re.sub(r"\d+(\.\d+)?", "N", r)
    return r[:110]


def main():
    runs = Path(sys.argv[1])
    viol, obrej, toolerr, waste_kind = Counter(), Counter(), Counter(), Counter()
    n_cases = calls = wasted = out_tok = wasted_out = corr = 0
    per_case_waste = Counter()
    for rid in sys.argv[2:]:
        for p in sorted((runs / rid / "traces").glob("case_*.jsonl")):
            cid = p.stem
            if cid in HOLD:
                continue  # never read holdout traces
            if rid.startswith("b0-full") and cid not in DEV:
                continue
            n_cases += 1
            ev = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
            last = max((e.get("attempt", 1) for e in ev), default=1)
            ev = [e for e in ev if e.get("attempt", 1) == last]
            i = 0
            while i < len(ev):
                e = ev[i]
                if e.get("kind") != "assistant":
                    i += 1
                    continue
                calls += 1
                ot = int((e.get("usage") or {}).get("output_tokens") or 0)
                out_tok += ot
                tools = []
                j = i + 1
                while j < len(ev) and ev[j].get("kind") in ("tool", "images"):
                    if ev[j].get("kind") == "tool":
                        tools.append(ev[j])
                    j += 1
                bad = []
                for t in tools:
                    r = t.get("result") or {}
                    if not t.get("ok"):
                        code = (r.get("error") or {}).get("code", "?")
                        toolerr[f"{t['name']}:{code}"] += 1
                        bad.append(True)
                    elif t["name"] == "register_obligations":
                        res = r.get("results") or []
                        rej = [x for x in res if x.get("status") == "rejected"]
                        for x in rej:
                            obrej[f"{x.get('type')}: {norm(x.get('reason', ''))}"] += 1
                        bad.append(bool(res) and len(rej) == len(res))
                    elif t["name"] == "submit_plan" and str(r.get("status", "")).startswith("rejected") \
                            and "dry run" not in str(r.get("status")):
                        corr += 1
                        for v in r.get("violations") or []:
                            viol[v.get("code", "?") if isinstance(v, dict) else str(v)[:40]] += 1
                        bad.append(True)
                    else:
                        bad.append(False)
                if tools and all(bad):
                    wasted += 1
                    wasted_out += ot
                    per_case_waste[cid] += 1
                    waste_kind["+".join(sorted({t["name"] for t in tools}))] += 1
                i = j
    print(json.dumps({"cases": n_cases, "calls_per_case": round(calls / n_cases, 2),
                      "out_tokens_per_case": round(out_tok / n_cases), "corrections_per_case": round(corr / n_cases, 3),
                      "wasted_calls_per_case": round(wasted / n_cases, 3),
                      "wasted_out_tokens_share": round(wasted_out / max(out_tok, 1), 3),
                      "cases_with_waste": len(per_case_waste)}, indent=1))
    for name, c in (("submit violations", viol), ("obligation rejections", obrej), ("tool errors", toolerr),
                    ("wasted call kinds", waste_kind)):
        print(f"== {name} (total {sum(c.values())})")
        for k, v in c.most_common(12):
            print(f"{v:5d}  {k}")


if __name__ == "__main__":
    main()
