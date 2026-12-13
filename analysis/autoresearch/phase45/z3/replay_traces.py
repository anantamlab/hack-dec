"""Replay the obligation registrations, judgments and solve_allocation calls of p4.1 traces offline (no LLM,
no media) and cross-check every CP-SAT / greedy result with the independent Z3 oracle (code/tests/z3_oracle.py).

Usage: code/.venv/Scripts/python.exe replay_traces.py RUNS_DIR OUT_JSON RUN_ID [RUN_ID ...]
Holdout cases are skipped (analysis/audit_b0/split.json)."""
from __future__ import annotations

import asyncio
import collections
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "code"))

from orchestrate import solver  # noqa: E402
from orchestrate.agent.loop import build_state  # noqa: E402
from orchestrate.config import load_settings  # noqa: E402
from orchestrate.gateway import Dataset  # noqa: E402
from orchestrate.ledger import Ledger  # noqa: E402
from orchestrate.obligations import Register  # noqa: E402
from orchestrate.tools import CaseTools, _jsonable  # noqa: E402
from tests import z3_oracle  # noqa: E402

RUNS, OUT, RUN_IDS = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:]
holdout = set(json.loads((ROOT / "analysis/audit_b0/split.json").read_text())["holdout"])
settings = load_settings(ROOT / "code/configs/muse-ember.toml")
ds = Dataset(ROOT / "dataset")
rows = {r.case_id: r for f in ("marketing_requests.csv", "sample_marketing_requests.csv") for r in ds.requests(ROOT / "dataset" / f)}

_orig = solver.solve
captured: list = []


def _spy(sb, metrics, obligations, objective, budget, priority=(), candidates=None, judgments=()):
    res = _orig(sb, metrics, obligations, objective, budget, priority=priority, candidates=candidates, judgments=judgments)
    captured.append((sb, dict(metrics), list(obligations), objective, budget, list(priority), candidates, list(judgments), res))
    return res


solver.solve = _spy
REPLAY = ("register_obligations", "record_judgments", "solve_allocation")
summary = collections.Counter()
records = []
t0 = time.time()
for rid in RUN_IDS:
    for p in sorted((RUNS / rid / "traces").glob("*.jsonl")):
        cid = p.stem
        if cid in holdout:
            summary["holdout_skipped"] += 1
            continue
        lines = [json.loads(x) for x in p.open(encoding="utf-8")]
        by_attempt = collections.defaultdict(list)
        for d in lines:
            by_attempt[d.get("attempt", 1)].append(d)
        sb = ds.sandbox(rows[cid])
        for att, ds_lines in sorted(by_attempt.items()):
            results = {d["call_id"]: d.get("result") for d in ds_lines if d.get("kind") == "tool"}
            calls = [c for d in ds_lines if d.get("kind") == "assistant" for c in d.get("tool_calls") or [] if c["name"] in REPLAY]
            if not any(c["name"] == "solve_allocation" for c in calls):
                continue
            start = next((d for d in ds_lines if d.get("kind") == "start"), {})
            if start.get("sandbox_digest") and start["sandbox_digest"] != sb.digest:
                summary["digest_mismatch"] += 1
            st, _ = build_state(sb, settings, None, Ledger, Register)
            for d in ds_lines:  # surface every id the live run surfaced (judgment evidence refs)
                if d.get("kind") == "ledger":
                    for r in d["jsonl"].splitlines():
                        e = json.loads(r)
                        if e["kind"] == "surface":
                            st.ledger.surface(e["source_ids"], by=e["by"])
            tools = CaseTools(st)
            for c in calls:
                captured.clear()
                res, _ = asyncio.run(tools.call(c["name"], c["arguments"] if isinstance(c["arguments"], dict) else {}, c["id"]))
                live = results.get(c["id"])
                if c["name"] != "solve_allocation":
                    if live is not None:
                        same = json.dumps(_jsonable(res), sort_keys=True, default=str) == json.dumps(live, sort_keys=True, default=str)
                        summary[f"replay_{c['name']}_{'same' if same else 'diff'}"] += 1
                    continue
                if not captured:
                    summary["solve_not_reached"] += 1
                    continue
                sb_, mets, obs, objective, budget, prio, cand, js, sres = captured[0]
                fid = live is not None and live.get("allocations") == _jsonable(sres)["allocations"] and \
                    live.get("objective_exact") == list(_jsonable(sres)["objective_exact"])
                summary["solve_replay_same" if fid else "solve_replay_diff"] += 1
                t1 = time.time()
                chk = z3_oracle.cross_check(sb_, mets, obs, objective, budget, sres, prio, cand, js)
                chk.update(run=rid, case=cid, attempt=att, call=c["id"], method=sres["method"], replay_same=fid,
                           z3_s=round(time.time() - t1, 3))
                records.append(chk)
                summary["solve_calls"] += 1
                summary[f"method_{sres['method']}"] += 1
                summary["feasibility_agree" if chk["feasibility_agree"] else "feasibility_DISAGREE"] += 1
                summary["objective_agree" if chk.get("objective_agree") else "objective_DISAGREE"] += 1
                summary["no_violation" if not chk["violations"] else "VIOLATION"] += 1
                if chk.get("cents_gain") not in (None, "0"):
                    summary["cents_gain_positive"] += 1
summary["wall_s"] = round(time.time() - t0, 1)
OUT.write_text(json.dumps({"summary": dict(summary), "records": records}, indent=1, default=str))
print(json.dumps(dict(summary), indent=1))
bad = [r for r in records if not (r["feasibility_agree"] and r.get("objective_agree") and not r["violations"])]
for r in bad[:20]:
    print("DISAGREE", {k: r[k] for k in r if k != "cons"})
