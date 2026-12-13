"""Replay placement judgments and compare the pre-fix cents expression."""
import asyncio
from collections import Counter, defaultdict
from decimal import Decimal
import inspect
import json
from pathlib import Path

from evidence import DATA, approved_runs, read_json, trace_events
from live import FIXTURES, request_subset, safe_requests
from orchestrate import solver
from orchestrate.agent.loop import build_state
from orchestrate.config import Settings
from orchestrate.contracts import obligations as ob
from orchestrate.contracts.tools import SolveAllocationArgs
from orchestrate.gateway import Dataset
from orchestrate.ledger import Ledger
from orchestrate.obligations import Register
from orchestrate.tools import CaseTools, _jsonable
from tests import test_a_solver as fixture
from tests import test_z3_oracle
from tests import z3_oracle


def allocations(result):
    return _jsonable(result)["allocations"]


def cents_check():
    current = solver._cp_sat
    source = inspect.getsource(current)
    assert source.count("coef[c] * u if c in an.blocks else coef[c]") == 1
    scope = dict(vars(solver))
    exec(source.replace("coef[c] * u if c in an.blocks else coef[c]", "coef[c]"), scope)
    prior = scope["_cp_sat"]
    sb = fixture.make_sb([("s0", "a0", 10, 5, 0, 10), ("s1", "a1", 10, 10, 0, 10)],
                         budget=Decimal("10.01"), scope_caps={"s0": 10})
    refs = [fixture.C("s0", "a0"), fixture.C("s1", "a1")]
    obligations = fixture.reg(ob.IndivisibleBlock(spans=fixture.SP, cell=refs[1], price_usd=Decimal(10)),
                              ob.AtMostK(spans=fixture.SP, members=refs, k=1))
    res = {}
    for amount in (Decimal(10), Decimal("10.01")):
        res[str(amount)] = {}
        for name, cp in (("before", prior), ("after", current)):
            solver._cp_sat = cp
            try:
                run = solver.solve(sb, {}, obligations, "max_projected_outcomes", amount)
            finally:
                solver._cp_sat = current
            res[str(amount)][name] = {"allocation": allocations(run), "objective": run["objective_exact"],
                                     "proved_optimal": run["proved_optimal"]}
    rng = test_z3_oracle.random.Random(76)
    diff = 0
    compared = 0
    for _ in range(200):
        sb, obligations, _ = test_z3_oracle._case(rng, False)
        compared += 1
        fixed = solver.solve(sb, {}, obligations, "max_projected_outcomes", sb.request.budget_usd)
        solver._cp_sat = prior
        try:
            old = solver.solve(sb, {}, obligations, "max_projected_outcomes", sb.request.budget_usd)
        finally:
            solver._cp_sat = current
        diff += old != fixed
    return {"integer_fixtures": compared, "integer_differences": diff, "example": res}


async def replay(sb, events, stats):
    attempts = defaultdict(list)
    for e in events:
        attempts[e.get("attempt", 1)].append(e)
    for lines in attempts.values():
        calls = [c for e in lines if e.get("kind") == "assistant" for c in e.get("tool_calls", [])]
        if not any(c["name"] == "solve_allocation" for c in calls):
            continue
        stats["trace_attempts_with_solve"] += 1
        if not any(c["name"] == "record_judgments" for c in calls):
            continue
        by_id = {e["call_id"]: e["result"] for e in lines if e.get("kind") == "tool"}
        st, _ = build_state(sb, Settings(), None, Ledger, Register)
        for e in lines:
            if e.get("kind") == "ledger":
                for item in map(json.loads, e["jsonl"].splitlines()):
                    if item["kind"] == "surface":
                        st.ledger.surface(item["source_ids"], by=item["by"])
        tools = CaseTools(st)
        for call in calls:
            name, args, call_id = call["name"], call["arguments"], call["id"]
            if name in {"register_obligations", "record_judgments"}:
                await tools.call(name, args if isinstance(args, dict) else None, call_id)
            if name != "solve_allocation" or call_id not in by_id or not isinstance(args, dict):
                continue
            js = st.ledger.judgments()
            creative = [j for j in js if j.kind == "creative_compliance"]
            last_all = {j.subject: j.verdict for j in js}
            last_creative = {j.subject: j.verdict for j in creative}
            collision = sorted(s for s, v in last_creative.items() if (v == "compliant") != (last_all[s] == "compliant"))
            if not collision:
                continue
            bound = st.register.binding()
            covered = {f"{c.scope_id}|{c.ad_id}" for r in bound if isinstance(r.body, ob.PlacementRequirement)
                       for c in r.body.cells}
            if not covered.intersection(collision):
                continue
            stats["collision_calls"] += 1
            args = SolveAllocationArgs.model_validate(args)
            budget_arg = args.budget_usd
            budget = Decimal(str(sb.request.budget_usd if budget_arg is None else budget_arg))
            objective = args.objective
            opts = {"priority": args.priority, "candidates": args.candidate_cells}
            actual = solver.solve(sb, st.metrics, bound, objective, budget, judgments=js, **opts)
            fixed = solver.solve(sb, st.metrics, bound, objective, budget, judgments=creative, **opts)
            same = allocations(actual) == by_id[call_id].get("allocations")
            stats["collision_fidelity" if same else "collision_fidelity_mismatch"] += 1
            if same and allocations(actual) != allocations(fixed):
                stats["changed_solve_allocations"] += 1
                ref = z3_oracle.cross_check(sb, st.metrics, bound, objective, budget, actual,
                                            judgments=js, cents=False, **opts)
                yield {"call_id": call_id, "subjects": sorted(covered.intersection(collision)),
                       "solver": allocations(actual), "kind_filtered": allocations(fixed),
                       "z3_agrees_with_solver": ref["feasibility_agree"] and ref["objective_agree"]}


async def main():
    data = safe_requests()
    all_ids = [cid for _, rows in data.values() for cid in rows]
    FIXTURES.mkdir(parents=True, exist_ok=True)
    req = FIXTURES / "solver-allowed.csv"
    request_subset(req, all_ids)
    ds = Dataset(DATA)
    sandboxes = {rq.case_id: ds.sandbox(rq) for rq in ds.requests(req)}
    stats, compliance = Counter(), Counter()
    changed = []
    for run in approved_runs():
        p = run / "run.json"
        if not p.is_file() or "annotation-" in run.name:
            continue
        manifest = read_json(p)
        if not manifest.get("ended_at") or not set(manifest["case_ids"]) <= sandboxes.keys():
            continue
        for cid in manifest["case_ids"]:
            p = run / "traces" / f"{cid}.jsonl"
            if not p.is_file():
                continue
            stats["case_runs"] += 1
            rec = read_json(run / "cases" / f"{cid}.json")
            obs = rec.get("detail", {}).get("obligations", [])
            if any(o["status"] == "binding" and o["body"]["type"] == "PlacementRequirement" for o in obs):
                compliance[run.name] += 1
            async for diff in replay(sandboxes[cid], trace_events(p), stats):
                changed.append({"run": run.name, "case": cid, **diff})
    out = {"cents": cents_check(), "replay": stats, "compliance_case_runs": compliance, "changed": changed}
    (Path(__file__).parent / "solver_replay.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({**out, "changed": changed[:10]}))


if __name__ == "__main__":
    asyncio.run(main())
