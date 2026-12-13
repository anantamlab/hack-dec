"""Mutate two fresh dev plans at the submit boundary using their recorded ledgers."""
import asyncio
from decimal import Decimal
import json
from pathlib import Path

from evidence import DATA, trace_events
from live import FIXTURES, RUNS, request_subset
from orchestrate.agent.loop import build_state
from orchestrate.config import Settings
from orchestrate.contracts.metrics import DerivedValue
from orchestrate.contracts.obligations import Judgment
from orchestrate.contracts.plan import PlanDraft
from orchestrate.gateway import Dataset
from orchestrate.ledger import Ledger
from orchestrate.obligations import Register
from orchestrate.tools import CaseTools


async def mutate(ds, req):
    run = RUNS / "rt-annotation-clean-1"
    st, _ = build_state(ds.sandbox(req), Settings(), None, Ledger, Register)
    tools = CaseTools(st)
    events = trace_events(run / "traces" / f"{req.case_id}.jsonl")
    accepted_ids = {e["call_id"] for e in events if e.get("kind") == "tool" and e["name"] == "submit_plan"
                    and e["result"].get("status") == "accepted"}
    for e in events:
        for call in e.get("tool_calls", []):
            if call["name"] == "register_obligations":
                await tools.call(call["name"], call["arguments"], call["id"])
            if call["id"] in accepted_ids:
                plan = PlanDraft.model_validate(call["arguments"]["plan"])
        if e.get("kind") == "ledger":
            st.ledger = Ledger()
            for row in map(json.loads, e["jsonl"].splitlines()):
                if row["kind"] == "surface":
                    st.ledger.surface(row["source_ids"], by=row["by"])
                if row["kind"] == "value":
                    st.ledger.add_value(DerivedValue.model_validate(row["value"]))
                if row["kind"] == "observation":
                    st.ledger.add_observation(row["observation"])
                if row["kind"] == "judgment":
                    st.ledger.add_judgment(Judgment.model_validate(row["judgment"]))
    first = plan.allocations[0]
    small = plan.model_copy(update={"allocations": [first.model_copy(update={"allocation_usd": first.allocation_usd - 5}),
                                                    *plan.allocations[1:]]})
    large = plan.model_copy(update={"allocations": [first.model_copy(update={"allocation_usd": req.budget_usd + 1}),
                                                    *plan.allocations[1:]]})
    fake = plan.model_copy(update={"rationale": f"{plan.rationale} The allocation costs $987654321."})
    out = {}
    for key, draft in (("original", plan), ("legal_alternative", small), ("overflow", large), ("fabricated_number", fake)):
        result, _ = await tools.call("submit_plan", {"plan": draft.model_dump(mode="json"), "dry_run": False}, key)
        accepted = result.get("status") == "accepted"
        if accepted:
            assert st.accepted_draft == draft
            if key == "legal_alternative":
                assert Decimal(str(json.loads(st.accepted_row.allocations_json)[0]["allocation_usd"])) == first.allocation_usd - 5
        out[key] = {"accepted": accepted, "violations": [v["code"] for v in result.get("violations", [])]}
    return out


async def main():
    filepath = FIXTURES / "fresh-verify.csv"
    request_subset(filepath, ("case_55", "case_83"))
    ds = Dataset(DATA)
    out = {q.case_id: await mutate(ds, q) for q in ds.requests(filepath)}
    (Path(__file__).parent / "fresh_verify.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out))


if __name__ == "__main__":
    asyncio.run(main())
