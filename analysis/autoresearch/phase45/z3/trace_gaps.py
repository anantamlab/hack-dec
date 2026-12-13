"""Scan p4.1 dev/sample traces for legality gaps (offline, no LLM). Usage: python trace_gaps.py RUNS_DIR OUT_JSON"""
import collections, json, sys
from pathlib import Path

RUNS = Path(sys.argv[1])
ROOT = Path(__file__).resolve().parents[4]
split = json.loads((ROOT / "analysis/audit_b0/split.json").read_text())
holdout = set(split["holdout"]) if isinstance(split["holdout"], list) else set()
RUN_IDS = ["int-p41-1-d", "int-p41-2-d", "int-p41-1-s", "int-p41-2-s", "cmp-p41-1", "cmp-p41-2", "cmp-p41-3"] + [f"int-rep581-{i}" for i in range(1, 6)]
C = collections.Counter
out = {"runs": {}, "holdout_skipped": 0}
for rid in RUN_IDS:
    tr = RUNS / rid / "traces"
    if not tr.exists():
        continue
    reg_status, solve_status, solve_method, proved, excl, tool_err, viol = C(), C(), C(), C(), C(), C(), C()
    infeasible_cases, unproved_cases, reg_reject = [], [], collections.defaultdict(list)
    n = 0
    for p in sorted(tr.glob("*.jsonl")):
        cid = p.stem
        if cid in holdout:
            out["holdout_skipped"] += 1
            continue
        n += 1
        for line in p.open(encoding="utf-8"):
            d = json.loads(line)
            if d.get("kind") != "tool":
                continue
            name, r = d.get("name"), d.get("result") or {}
            if not r.get("ok", True) or not d.get("ok", True):
                tool_err[(name, (r.get("error") or {}).get("code") if isinstance(r.get("error"), dict) else str(r.get("error"))[:40])] += 1
                continue
            if name == "register_obligations":
                for x in r.get("results", []):
                    reg_status[(x["type"], x["status"])] += 1
                    if x["status"] not in ("binding", "context"):
                        reg_reject[x["status"]].append((cid, x["type"], x["reason"][:120]))
            elif name == "solve_allocation":
                solve_status[r.get("status")] += 1
                solve_method[r.get("method")] += 1
                proved[(r.get("method"), r.get("proved_optimal"))] += 1
                if r.get("status") == "infeasible":
                    infeasible_cases.append(cid)
                if r.get("method") == "cp_sat" and not r.get("proved_optimal"):
                    unproved_cases.append(cid)
                for k, v in (r.get("excluded") or {}).items():
                    excl[v.split(":")[0]] += 1
            elif name == "submit_plan":
                for v in r.get("violations", []):
                    viol[v["code"]] += 1
    out["runs"][rid] = {
        "cases": n, "register_status": {f"{a}|{b}": v for (a, b), v in sorted(reg_status.items())},
        "non_binding_examples": {k: v[:8] for k, v in reg_reject.items()},
        "non_binding_counts": {k: len(v) for k, v in reg_reject.items()},
        "solve_status": dict(solve_status), "solve_method": dict(solve_method),
        "proved": {f"{a}|{b}": v for (a, b), v in proved.items()},
        "infeasible_cases": sorted(set(infeasible_cases)), "cp_sat_unproved_cases": sorted(set(unproved_cases)),
        "excluded_reasons": dict(excl.most_common()), "tool_errors": {f"{a}|{b}": v for (a, b), v in tool_err.items()},
        "submit_violations": dict(viol.most_common()),
    }
Path(sys.argv[2]).write_text(json.dumps(out, indent=1))
for rid, v in out["runs"].items():
    print(rid, v["cases"], v["solve_status"], v["solve_method"], v["proved"], "infeasible:", v["infeasible_cases"][:10],
          "unproved:", v["cp_sat_unproved_cases"][:10], "nonbinding:", v["non_binding_counts"], "toolerr:", {k: c for k, c in v["tool_errors"].items() if k.split("|")[0] in ("solve_allocation", "register_obligations", "record_judgments")})
print("holdout skipped", out["holdout_skipped"])
