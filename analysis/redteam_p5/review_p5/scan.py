"""Read only named sample traces and dev traces allowlisted by the frozen split."""
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SPLIT = json.loads((ROOT / "analysis/audit_b0/split.json").read_text(encoding="utf-8"))
DEV, HOLD = set(SPLIT["dev"]), set(SPLIT["holdout"])
assert len(DEV) == 300 and len(HOLD) == 200 and DEV.isdisjoint(HOLD)
RUNS = {
    "p5-1": ROOT / "runs/p5-int-1-d",
    "p5-2": ROOT / "runs/p5-int-2-d",
    "p4-1": ROOT.parent / "wt-audit/runs/int-p41-1-d",
    "p4-2": ROOT.parent / "wt-audit/runs/int-p41-2-d",
    "b0": ROOT / "runs/b0-full-muse-01",
}


def trace(run, case_id):
    assert case_id in DEV and case_id not in HOLD
    path = run / "traces" / f"{case_id}.jsonl"
    return list(enumerate(map(json.loads, path.read_text(encoding="utf-8").splitlines()), 1))


def metrics():
    path = ROOT / "analysis/redteam_p5/integration/metrics.json"
    for name, run in json.loads(path.read_text(encoding="utf-8")).items():
        if re.fullmatch(r"p[45]\.\d dev \d", name):
            cases = [run[key] for key in ("unallocated_vs_b0", "fails")]
            assert all(set(group) <= DEV for group in cases)
            print(name, run["rows"], run["verdicts"], *cases)


def compare(case_id, detailed, selection):
    for name in selection or RUNS:
        run = RUNS[name]
        rows = trace(run, case_id)
        print(f"\n{name} ({len(rows)} lines)")
        for num, row in rows:
            kind = row.get("kind")
            if "name" in row and "result" in row:
                result = row["result"]
                keys = list(result) if isinstance(result, dict) else type(result).__name__
                print(num, row["name"], row["ok"], keys)
                if detailed and row["name"] in detailed:
                    print(json.dumps(result, ensure_ascii=True)[:5000])
            elif detailed and row.get("role") == "assistant":
                for call in row.get("tool_calls") or []:
                    fn = call.get("function", call)
                    if fn.get("name") in detailed:
                        print(num, "ARGS", fn.get("name"), str(fn.get("arguments"))[:2500])
                if "reasoning" in detailed and row.get("reasoning"):
                    for piece in re.split(r"\n+|(?<=[.!?]) +", row["reasoning"]):
                        if re.search(r"crop|76 ?%|store|clear|image|inconclusive|non.complian|render|unallocat", piece, re.I):
                            print(num, "REASON", piece.encode("ascii", "backslashreplace").decode()[:500])
            elif kind == "final_jsonl" or row.get("event") == "case_end":
                print(num, kind or row["event"], str(row.get("jsonl", row.get("status")))[:300])


def count(inventory):
    for name in ("p5-1", "p5-2"):
        run = RUNS[name]
        kinds = Counter()
        hits = {}
        terminal = {}
        for case_id in sorted(DEV):
            for num, row in trace(run, case_id):
                if row.get("event") == "case_end":
                    terminal[case_id] = row["status"]
                if "name" not in row or "result" not in row:
                    continue
                result = row["result"]
                tool = row["name"]
                if isinstance(result, dict):
                    kinds[tool] += 1
                if not row.get("ok"):
                    error = result.get("error", {})
                    key = f"{tool}/{error.get('code')}"
                    hits.setdefault(key, []).append((case_id, num, error.get("message")))
                if tool == "record_judgments":
                    for item in result.get("results", []):
                        if item["status"] == "rejected":
                            reason = item["reason"]
                            key = "judgment/refs" if "evidence refs not surfaced or unknown" in reason else "judgment/other"
                            hits.setdefault(key, []).append((case_id, num, reason))
                if tool == "inspect_media" and result.get("played_window_ms"):
                    if len(result["played_window_ms"]) > 1:
                        hits.setdefault("media/disjoint", []).append((case_id, num, repr(result["played_window_ms"])))
                if tool == "submit_plan":
                    for severity in ("violations", "advisories"):
                        for item in result.get(severity, []):
                            message = item.get("message", "")
                            code = item.get("code", "")
                            key = None
                            if code == "OBL_PLACEMENT_COMPLIANCE":
                                key = "placement/new" if "inspect_media observation" in message or "not in the ledger" in message else "placement/old"
                            if code in {"CITATION_UNKNOWN", "CITATION_NOT_VISIBLE"}:
                                if "lie after the end" in message:
                                    key = "timestamp/end"
                                elif "the timestamp is attached" in message.lower():
                                    key = "timestamp/peer"
                                elif "outside the played window" in message:
                                    key = "timestamp/window"
                                else:
                                    key = f"citation/old/{code}"
                            if key:
                                hits.setdefault(key, []).append((case_id, num, message))
        print(name)
        print(dict(kinds), Counter(terminal.values()))
        for key, events in sorted(hits.items()):
            affected = {c for c, _, _ in events}
            print(key, len(events), len(affected), Counter(terminal.get(c) for c in affected), ", ".join(sorted(affected)[:14]))
            if inventory:
                for item in events[:5]:
                    print(" ", item)


def focused(case_id, selection):
    for name in selection or RUNS:
        rows = trace(RUNS[name], case_id)
        assistants = [row for _, row in rows if row.get("role") == "assistant"]
        print(name, "reasoning/text chars", sum(len(row.get("reasoning") or "") for row in assistants),
              sum(len(part) for row in assistants for part in row.get("content") or []))
        for num, row in rows:
            if row.get("kind") == "tool":
                result = row["result"]
                if row["name"] in {"record_judgments", "register_obligations"}:
                    print(num, row["name"], [(r.get("status"), r.get("obligation_id", r.get("subject")), r.get("reason"))
                                             for r in result.get("results", [])])
                if row["name"] == "submit_plan":
                    print(num, "submit", result.get("status"), [item.get("code") for item in result.get("violations", [])])
            for call in row.get("tool_calls") or []:
                args = call.get("arguments")
                if not isinstance(args, dict):
                    continue
                if call["name"] == "register_obligations":
                    items = args.get("add", [])
                    if not isinstance(items, list):
                        continue
                    placement = [item for item in items if item.get("type", item.get("kind")) == "PlacementRequirement"]
                    print(num, "placement", placement)
                if call["name"] == "submit_plan":
                    draft = args.get("plan", args)
                    print(num, "draft", draft.get("allocations"), draft.get("unallocated_budget_usd"))


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="backslashreplace")
    command, *args = sys.argv[1:]
    if command == "metrics":
        metrics()
    elif command == "compare":
        compare(args[0], set(args[1].split(",")) if len(args) > 1 else set(), args[2:])
    elif command == "focused":
        focused(args[0], args[1:])
    else:
        count(bool(args))
