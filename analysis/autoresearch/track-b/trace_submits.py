"""Track B helper: per case, the sequence of submit_plan calls (violation codes, label count in client text).

usage: python trace_submits.py <run_dir> <cases.txt|dev|all> [out.json]
"""
import json, re, sys, collections
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "code"))
from evaluation.v2 import LABEL_RE, label_hits  # noqa: E402

def plan_texts(a):
    out = [a.get("rationale") or ""]
    for c in a.get("comparisons") or []:
        out += [c.get("finding") or "", c.get("decision_rule") or ""]
    for c in a.get("creative_recommendations") or []:
        out += [c.get("reason") or "", c.get("proposed_change") or ""]
    return out

def labels(a):
    return label_hits(plan_texts(a), set())

def main():
    run, cases = Path(sys.argv[1]), sys.argv[2]
    split = json.loads((ROOT / "analysis/audit_b0/split.json").read_text())
    hold = set(split["holdout"])
    if cases == "all":
        ids = sorted(p.stem for p in (run / "traces").glob("*.jsonl"))
    else:
        ids = list(split["dev"]) if cases == "dev" else Path(cases).read_text().split()
    res = {}
    for cid in ids:
        if cid in hold:
            continue
        f = run / "traces" / f"{cid}.jsonl"
        if not f.is_file():
            continue
        subs, pend = [], {}
        for line in f.open(encoding="utf-8"):
            d = json.loads(line)
            if d.get("kind") == "assistant":
                for tc in d.get("tool_calls") or []:
                    if tc.get("name") == "submit_plan":
                        args = tc.get("arguments")
                        if isinstance(args, str):
                            try: args = json.loads(args)
                            except Exception: args = {}
                        pend[tc.get("id")] = args or {}
            elif d.get("kind") == "tool" and d.get("name") == "submit_plan":
                r = d.get("result") or {}
                a = pend.get(d.get("call_id"), {})
                a = a.get("plan", a) if isinstance(a, dict) else {}
                subs.append({"status": r.get("status"), "codes": [v.get("code") for v in r.get("violations") or []],
                             "labels": labels(a) if isinstance(a, dict) else []})
        res[cid] = subs
    if len(sys.argv) > 3:
        Path(sys.argv[3]).write_text(json.dumps(res, indent=0))
    n_sub = collections.Counter(len(s) for s in res.values())
    codes = collections.Counter(c for s in res.values() for x in s for c in set(x["codes"]))
    rej_cases = collections.Counter(c for s in res.values() for c in {c for x in s for c in x["codes"]})
    print("cases", len(res), "submits/case", dict(sorted(n_sub.items())))
    print("rejection codes (cases):", rej_cases.most_common(12))
    pnu = [s for s in res.values() if any("PROSE_NUMBER_UNBOUND" in x["codes"] for x in s)]
    first = sum(len(s[0]["labels"]) for s in pnu); last = sum(len(s[-1]["labels"]) for s in pnu)
    print(f"PNU cases {len(pnu)}: labels first submit {first}, final {last}")
    print("cases with labels in final submit", sum(1 for s in res.values() if s and s[-1]["labels"]),
          "in first submit", sum(1 for s in res.values() if s and s[0]["labels"]))

main()
