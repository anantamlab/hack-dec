"""Score A/B runs against expected.json: allocation match per case, plus the CellExclusion spans each trace registered."""
import csv, json, sys
from pathlib import Path

RUNS = Path("C:/Users/arsat/.hack-dec/p5/p502-prompt/runs")
EXP = json.loads((Path(__file__).parent / "expected.json").read_text(encoding="utf-8"))


def alloc(row):
    return {f"{a['scope']['scope_id']}|{a['ad_variant_id']}": a["allocation_usd"] for a in json.loads(row["allocations_json"] or "[]")}


def exclusions(trace):
    out = []
    if not trace.exists():
        return out
    for line in trace.open(encoding="utf-8"):
        e = json.loads(line)
        for tc in e.get("tool_calls") or []:
            if tc["name"] == "register_obligations":
                for o in tc["arguments"].get("add", []):
                    if o.get("type") == "CellExclusion":
                        out.append(" / ".join(s.get("text", "")[:70] for s in o.get("spans", [])))
    return out


def main():
    rows, summary = [], {}
    for run in sorted(p for p in RUNS.iterdir() if p.is_dir() and (p / "output.csv").exists()):
        parts = run.name.split("-")  # p5-p502-prompt-<arm>-<kind...>-<rep>
        arm = parts[3]
        variant = "base" if "s2508" in run.name or "c25" in run.name else ("-".join(parts[5:-1]) if parts[4] == "fx" else None)
        if variant is None:
            continue
        for r in csv.DictReader((run / "output.csv").open(encoding="utf-8")):
            key = f"{variant}/{r['case_id']}"
            if key not in EXP:
                continue
            ok = alloc(r) == EXP[key]
            rows.append({"run": run.name, "arm": arm, "key": key, "ok": ok, "alloc": alloc(r),
                         "exclusions": exclusions(run / "traces" / f"{r['case_id']}.jsonl")})
            s = summary.setdefault(f"{arm} {variant}", [0, 0])
            s[0] += ok
            s[1] += 1
    for k in sorted(summary):
        print(f"{k:22s} {summary[k][0]}/{summary[k][1]}")
    for r in rows:
        if not r["ok"]:
            print("MISS", r["run"], r["key"], r["alloc"], "expected", EXP[r["key"]], r["exclusions"])
    json.dump({"summary": summary, "rows": rows}, open(Path(__file__).parent / "ab_results.json", "w", encoding="utf-8"), indent=1)


if __name__ == "__main__":
    main()
