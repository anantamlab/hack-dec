"""HIGH-2 reproduction: nine in-memory mutations of real dev rows (runs/p5f-2-d, read-only).

Prints the frozen harness 2.1 verdict and the supplementary verdict for each mutation.
Usage (from the repository root, project venv):
    python analysis/p57_corrections/agent2_evaluator/mutations_high2.py [runs_dir] [--harness-only]
No model call. Sealed holdout labels are not opened (sealed_dir='').
"""
from __future__ import annotations

import copy
import csv
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "code"))
from evaluation import harness as h  # noqa: E402
from evaluation.v2 import V2Context  # noqa: E402

RUN = "p5f-2-d"


def _set(row: dict, col: str, fn) -> dict:
    r = dict(row)
    v = json.loads(r[col])
    fn(v)
    r[col] = json.dumps(v)
    return r


def _reverse(cs):  # 1: swap the reported arm results so the conclusion favours the other arm
    a = next(c for c in cs if c["status"] == "analyzed")
    x, y = a["arm_results"][0], a["arm_results"][1]
    for k in ("qualifying_outcomes", "primary", "secondary"):
        x[k], y[k] = y[k], x[k]


def _arm_count(cs):  # 3
    a = next(c for c in cs if c["status"] == "analyzed")
    a["arm_results"][0]["qualifying_outcomes"] = 999999


def _forecast(ms):  # 4
    m = next(m for m in ms if m.get("forecasts"))
    f = next(f for f in m["forecasts"] if f.get("status") == "projected" and f.get("unit") == "count")
    f["value"] = 99999


def _numerator(ms):  # 5
    ms[0]["secondary"]["numerator"] += 7


def _drop_test(cs):  # 6
    cs[:] = [c for c in cs if c["status"] != "proposed"]


def _drop_timing(cs):  # 7
    p = next(c for c in cs if c["status"] == "proposed")
    p.pop("result_date", None)
    p.pop("delivery_days", None)


def _bad_date(cs):  # 8
    next(c for c in cs if c["status"] == "proposed")["result_date"] = "2026-01-20"  # before as_of 2026-01-27


def _invent_copy(rs):  # 2
    rs[0]["reference"] = '"Order today and get free same-day delivery on every kit."'


MUTATIONS = [
    ("1 reverse completed comparison conclusion", "case_41", "comparisons_json", _reverse),
    ("2 invent ad copy reference", "case_50", "creative_recommendations_json", _invent_copy),
    ("3 arm outcome count 999,999", "case_41", "comparisons_json", _arm_count),
    ("4 forecast 99,999", "case_36", "decision_metrics_json", _forecast),
    ("5 wrong secondary numerator", "case_50", "decision_metrics_json", _numerator),
    ("6 remove requested proposed test", "case_50", "comparisons_json", _drop_test),
    ("7 remove required timing fields", "case_50", "comparisons_json", _drop_timing),
    ("8 impossible result date", "case_50", "comparisons_json", _bad_date),
    ("9 empty trace id set", "case_50", None, None),
]


def mutated_rows(rows: dict) -> list[tuple[str, str, dict, bool]]:
    out = []
    for name, cid, col, fn in MUTATIONS:
        r = rows[cid] if col is None else _set(rows[cid], col, fn)
        out.append((name, cid, r, col is None))
    return out


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    runs = Path(args[0]) if args else ROOT / "runs"
    run_dir = runs / RUN
    csv.field_size_limit(10 ** 8)
    rows = {r["case_id"]: r for r in csv.DictReader(open(run_dir / "output.csv", encoding="utf-8"))}
    reqs = {r["case_id"]: r for r in csv.DictReader(open(ROOT / "dataset/marketing_requests.csv", encoding="utf-8"))}
    view = h.DatasetView(ROOT / "dataset")
    v2 = V2Context(ROOT / "dataset", sealed_dir="")
    sup = None
    if "--harness-only" not in sys.argv:
        from evaluation import supplementary as S
        sup = (S, S.load_data(ROOT / "dataset"))
    empty = Path(tempfile.mkdtemp()) / "empty.jsonl"
    empty.write_text("", encoding="utf-8")
    print("| Mutation | Case | Harness 2.1 (frozen) | Supplementary | Reason |")
    print("| --- | --- | --- | --- | --- |")
    for name, cid, row, empty_trace in [("0 unmutated", c, rows[c], False) for c in ("case_36", "case_41", "case_50")] \
            + mutated_rows(rows):
        ids = set() if empty_trace else h._trace_ids(run_dir, cid)
        ev = h.evaluate_case(view, reqs[cid], row, requests_by_id=reqs, trace_ids=ids, run_dir_given=True,
                             harness_version="2.1", v2ctx=v2)
        verdict, why = "-", ""
        if sup:
            S, data = sup
            tp = empty if empty_trace else run_dir / "traces" / f"{cid}.jsonl"
            res = S.verify_case(data, reqs[cid], row, tp, True)
            verdict = res["verdict"]
            bad = [x for x in res["claims"] if x["status"] == "incorrect"]
            why = "; ".join(f"{x['claim']}: {x['reason']}" for x in bad[:2])
        print(f"| {name} | {cid} | {ev.verdict} | {verdict} | {why[:260].replace('|', '/')} |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
