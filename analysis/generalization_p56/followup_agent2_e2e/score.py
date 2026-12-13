"""Score E2E outputs vs CASES.md expectations; copy raw outputs into this folder."""
import csv, json, shutil, sys, re
from pathlib import Path
csv.field_size_limit(10**8)
HERE = Path(__file__).parent; SB = Path("C:/Users/arsat/.hack-dec/p56_e2e"); RUNS = SB / "runs"
sys.path.insert(0, str(HERE)); from run_e2e import CASES
GOLD = {"case_01": {("ad_12","scope_110"):55.0, ("ad_13","scope_29"):110.0}, "case_02": {("ad_05","scope_54"):77.0, ("ad_04","scope_40"):77.0}}
raw = HERE / "raw"; raw.mkdir(exist_ok=True)
def alloc(row):
    return {(a["ad_variant_id"], a["scope"]["scope_id"]): float(a["allocation_usd"]) for a in json.loads(row["allocations_json"] or "[]")}
res = {}
for name, req in CASES.items():
    rid = f"e2e-{name}"; out = RUNS / rid / "output.csv"; d = {"base": req["case_id"], "budget": float(req["budget_usd"]), "limit": float(req["secondary_limit_pct"])}
    for f in (SB / f"{name}.log", SB / f"{name}.eval.txt", SB / f"{name}.csv"):
        if f.exists(): shutil.copy(f, raw / f.name)
    if out.exists():
        shutil.copy(out, raw / f"{name}.output.csv")
        row = next(csv.DictReader(out.open(encoding="utf-8-sig")))
        A = alloc(row); d["alloc"] = {f"{a}@{s}": v for (a, s), v in A.items()}; d["total"] = sum(A.values())
        d["unalloc"] = float(row["unallocated_budget_usd"] or 0)
        d["budget_ok"] = d["total"] + d["unalloc"] <= d["budget"] + 1e-6 and d["total"] <= d["budget"] + 1e-6
        d["matches_gold"] = A == GOLD[req["case_id"]]
        d["n_refs"] = len(json.loads(row["evidence_refs_json"] or "[]"))
    else:
        d["alloc"] = None
    ev = SB / f"{name}.eval.txt"; d["eval_tail"] = ev.read_text(encoding="utf-8")[-600:] if ev.exists() else None
    tr = list((RUNS / rid).rglob("*.json")); d["trace_files"] = [str(p) for p in tr[:20]]
    res[name] = d
(HERE / "results.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
for n, d in res.items(): print(n, d.get("alloc"), d.get("unalloc"), d.get("budget_ok"), d.get("matches_gold"))
