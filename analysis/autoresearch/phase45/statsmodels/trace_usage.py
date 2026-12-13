"""Count statistical tool use and statistical language in p4.1 DEV reference runs (read-only)."""
import ast, csv, json, re, sys
from collections import Counter
from pathlib import Path
RUNS = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("C:/Users/arsat/OneDrive/Desktop/hack-dec/wt-audit/runs")
ROOT = Path(__file__).resolve().parents[4]
dev = set(json.loads((ROOT / "analysis/audit_b0/split.json").read_text())["dev"])
STAT = re.compile(r"signific|p-value|p value|confidence|wilson|interval|margin of error|power|sample size|noise|small sample|underpowered|directional", re.I)
csv.field_size_limit(10**8)
def parse(s):
    try: return ast.literal_eval(s)
    except Exception: return None
out = {}
for run in ["int-p41-1-d", "int-p41-2-d"]:
    ops, tools = Counter(), Counter(); case_ops = {}
    for f in sorted((RUNS / run / "traces").glob("*.jsonl")):
        cid = f.stem
        assert cid in dev, cid
        for line in f.open(encoding="utf-8"):
            d = json.loads(line)
            if d.get("kind") != "assistant": continue
            for tc in (d.get("tool_calls") or []):
                tools[tc["name"]] += 1
                if tc["name"] == "calc":
                    op = (tc.get("arguments") or {}).get("operation")
                    ops[op] += 1; case_ops.setdefault(op, set()).add(cid)
    stat_lang, comp_cases, analyzed = Counter(), set(), 0
    with open(RUNS / run / "output.csv", newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            cid = r["case_id"]
            comps = json.loads(r.get("comparisons_json") or "[]")
            if any(c.get("status") == "analyzed" for c in comps):
                analyzed += 1
            if comps: comp_cases.add(cid)
            text = " ".join(v for v in r.values() if v)
            for m in set(x.lower() for x in STAT.findall(text)):
                stat_lang[m] += 1
    out[run] = {"tool_calls": dict(tools.most_common()), "calc_ops": dict(ops.most_common()),
                "calc_op_cases": {k: sorted(v)[:10] + (["..."] if len(v) > 10 else []) for k, v in case_ops.items()},
                "calc_op_case_counts": {k: len(v) for k, v in case_ops.items()},
                "cases_with_comparisons_json": len(comp_cases), "cases_with_analyzed_comparison": analyzed,
                "output_rows_with_stat_terms": dict(stat_lang.most_common())}
json.dump(out, sys.stdout, indent=1)
