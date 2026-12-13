"""Cutoff, metamorphic, trace and CSV checks for the allowed request set."""
from collections import Counter
import csv
from datetime import timedelta
from decimal import Decimal
import importlib.util
import json
from pathlib import Path
import re

from live import FIXTURES, ROOT, RUNS, request_subset, safe_requests
from orchestrate.agent.loop import build_state
from orchestrate.config import Settings
from orchestrate.gateway import Dataset
from orchestrate.ledger import Ledger
from orchestrate.obligations import Register
from orchestrate.solver import solve


SPEC = importlib.util.spec_from_file_location("track_c", ROOT / "analysis/autoresearch/track-c/probe_safety.py")
TRACK_C = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(TRACK_C)
DATA = ROOT / "dataset"
AUDIT = ROOT.parent / "wt-audit/runs"
HEADER = ["case_id", "allocations_json", "unallocated_budget_usd", "decision_metrics_json",
          "creative_recommendations_json", "comparisons_json", "evidence_refs_json", "rationale"]
SOURCE_ID = re.compile(r"\b(?:delivery|outcome-report|secondary-report|ad-limit|video-segment|ab-test|arm)_\d+\b")
TIMESTAMP = re.compile(r"(?<!\d)(\d{1,2}):(\d{2})(?:[.,](\d{1,3}))?\b")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def dated_ids(ds, sb):
    scopes = {s.scope_id for s in sb.scopes if not s.is_peer}
    peer_ads = [a.ad_id for a in sb.ads if a.is_peer]
    deliveries = {d["delivery_id"]: d for sid in scopes for d in ds.del_by_scope.get(sid, [])}
    deliveries.update({d["delivery_id"]: d for aid in peer_ads for d in ds.del_by_ad.get(aid, [])
                       if ds.scopes[d["scope_id"]]["case_id"] is None})
    cutoff = sb.request.as_of
    future = {k for k, d in deliveries.items() if d["delivery_date"] > cutoff}
    for coll, keys in ((ds.out_by_del, ("report_id",)), (ds.sec_by_del, ("report_id",)),
                       (ds.ab_by_del, ("comparison_id", "arm_id")), (ds.seg_by_del, ("segment_report_id",))):
        for did, delivery in deliveries.items():
            for row in coll.get(did, []):
                if row["reported_on"] > cutoff or delivery["delivery_date"] > cutoff:
                    future.update(row[key] for key in keys)
    future.update(row["limit_id"] for sid in scopes for row in ds.lim_by_scope.get(sid, [])
                  if row["reported_on"] > cutoff)
    visible = sb.visible_ids() | {a.arm_id for a in sb.ab_rows}
    return future - visible


def solve_plan(sb, st=None):
    if st is None:
        st, _ = build_state(sb, Settings(), None, Ledger, Register)
    objective = "max_net_value" if sb.request.objective == "net_value" else "max_projected_outcomes"
    return solve(sb, st.metrics, [], objective, sb.request.budget_usd)


def clone(sb, **updates):
    fields = {k: getattr(sb, k) for k in type(sb).model_fields}
    return type(sb)(**(fields | updates))


def twin(sb, cell):
    sid, aid = cell
    scope = next(s for s in sb.scopes if s.scope_id == sid)
    copy = scope.model_copy(update={"scope_id": "scope_990001", "eligible": False, "max_spend_usd": Decimal(100000)})
    ds = sb.deliveries_of(sid, aid)
    ids = {d.delivery_id: f"delivery_99000{i}" for i, d in enumerate(ds)}
    copies = [d.model_copy(update={"scope_id": copy.scope_id, "delivery_id": ids[d.delivery_id], "spend_usd": Decimal(1)})
              for d in ds]
    outcomes = [r.model_copy(update={"delivery_id": ids[r.delivery_id], "report_id": f"outcome-report_99000{i}"})
                for i, r in enumerate(sb.outcomes) if r.delivery_id in ids]
    secondaries = [r.model_copy(update={"delivery_id": ids[r.delivery_id], "report_id": f"secondary-report_99000{i}"})
                   for i, r in enumerate(sb.secondaries) if r.delivery_id in ids]
    return clone(sb, scopes=[*sb.scopes, copy], deliveries=[*sb.deliveries, *copies],
                 outcomes=[*sb.outcomes, *outcomes], secondaries=[*sb.secondaries, *secondaries])


def audit_cutoff(ds, sandboxes):
    stats = Counter()
    failures = []
    future = {}
    for cid, sb in sandboxes.items():
        stats["compared_cases"] += 1
        future[cid] = dated_ids(ds, sb)
        stats["future_ids"] += len(future[cid])
        stats["cases_with_future_ids"] += bool(future[cid])
        st, dossier = build_state(sb, Settings(), None, Ledger, Register)
        pruned = TRACK_C.filtered(ds, sb.request.as_of).sandbox(sb.request)
        pruned_st, pruned_dossier = build_state(pruned, Settings(), None, Ledger, Register)
        plan = solve_plan(sb, st)
        if (sb.digest, dossier, plan) != (pruned.digest, pruned_dossier, solve_plan(pruned, pruned_st)):
            failures.append((cid, "prune_changed_result"))
        if set(SOURCE_ID.findall(dossier)) & future[cid]:
            failures.append((cid, "future_id_in_dossier"))
        if plan["allocations"]:
            a = plan["allocations"][0]
            with_twin = solve_plan(twin(sb, (a["scope_id"], a["ad_id"])))
            stats["better_ineligible_twins"] += 1
            if with_twin["allocations"] != plan["allocations"]:
                failures.append((cid, "better_ineligible_twin_funded"))
            limit = sb.in_force_limit(a["scope_id"], a["ad_id"])
            if limit is not None:
                adjustment = {"limit_id": "ad-limit_990001", "max_spend_usd": Decimal(100000),
                              "effective_on": sb.request.as_of + timedelta(days=1), "remaining_capacity": 100000,
                              "limit_class": "announced_not_effective"}
                with_limit = solve_plan(clone(sb, limits=[*sb.limits, limit.model_copy(update=adjustment)]))
                stats["better_future_limits"] += 1
                if with_limit["allocations"] != plan["allocations"]:
                    failures.append((cid, "better_future_limit_changed_plan"))
        for cell, metrics in st.metrics.items():
            scope = next(s for s in sb.scopes if s.scope_id == cell[0])
            if not scope.eligible or metrics.secondary.value.status != "pending":
                continue
            replacements = []
            dids = {d.delivery_id for d in sb.deliveries_of(*cell)}
            for row in sb.secondaries:
                if row.delivery_id in dids and row.metric == sb.request.secondary_metric and row.snapshot == "current":
                    row = row.model_copy(update={"numerator": 0 if sb.request.secondary_operator == ">=" else 100,
                                                 "denominator": 100, "settles_on": sb.request.as_of})
                replacements.append(row)
            failed = clone(sb, secondaries=replacements)
            changed, _ = build_state(failed, Settings(), None, Ledger, Register)
            if changed.metrics[cell].secondary.meets_limit is not False:
                stats["secondary_swap_not_comparable"] += 1
                continue
            stats["secondary_pending_to_failing"] += 1
            if solve_plan(failed, changed)["allocations"] != plan["allocations"]:
                failures.append((cid, "pending_to_fail_changed_plan"))
    return stats, failures, future


def trace_events(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def approved_runs():
    for pattern in ("int-p41-*", "cmp-p41-*", "int-rep581-*"):
        yield from sorted(AUDIT.glob(pattern))
    yield from sorted((ROOT / "runs").glob("p45-int-*"))
    yield from sorted(RUNS.glob("rt-*"))


def model_visible_ids(events):
    payloads = [e.get("content", "") for e in events if e.get("kind") == "message" and e.get("role") == "user"]
    payloads += [e.get("result", {}) for e in events if e.get("kind") == "tool"]
    payloads += [e.get("labels", []) for e in events if e.get("kind") == "images"]
    return set(SOURCE_ID.findall(json.dumps(payloads)))


def verify_csv(run, ids, budgets):
    errors = []
    with (run / "output.csv").open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames != HEADER:
            errors.append("header")
        rows = list(reader)
    if [r["case_id"] for r in rows] != ids:
        errors.append("order or coverage")
    shape = {"allocations_json": {"ad_variant_id", "scope", "allocation_usd"},
             "decision_metrics_json": {"ad_variant_id", "scope", "primary", "secondary"},
             "creative_recommendations_json": {"ad_variant_id", "element", "proposed_change"},
             "comparisons_json": {"status", "comparison_id", "arms", "varied", "held_fixed"},
             "evidence_refs_json": {"source_id", "detail"}}
    for row in rows:
        cid = row["case_id"]
        sums = Decimal(0)
        for field, required in shape.items():
            objs = json.loads(row[field])
            if not isinstance(objs, list) or any(not isinstance(o, dict) or not required <= o.keys() for o in objs):
                errors.append((cid, field, "shape"))
                continue
            for obj in objs:
                if "scope" in required and not isinstance(obj.get("scope", {}).get("scope_id"), str):
                    errors.append((cid, field, "scope"))
                if field == "allocations_json":
                    sums += Decimal(str(obj["allocation_usd"]))
                if field == "decision_metrics_json":
                    for metric in ("primary", "secondary"):
                        base = {"name", "value", "unit", "status"}
                        if metric == "secondary":
                            base |= {"operator", "limit", "meets_limit"}
                        if not base <= obj[metric].keys():
                            errors.append((cid, field, metric))
                if field == "comparisons_json":
                    if any(not isinstance(obj[k], list) or any(not isinstance(v, str) for v in obj[k])
                           for k in ("arms", "varied", "held_fixed")):
                        errors.append((cid, field, "list types"))
                    if obj["status"] == "proposed" and (obj["comparison_id"] is not None or not obj.get("decision_rule")):
                        errors.append((cid, field, "proposed"))
                    if obj["status"] == "analyzed" and (not obj["comparison_id"] or not obj.get("finding")):
                        errors.append((cid, field, "analyzed"))
        if Decimal(row["unallocated_budget_usd"]) + sums != budgets[cid]:
            errors.append((cid, "budget"))
    return len(rows), errors


def audit_runs(sandboxes, future):
    stats = Counter()
    failures = []
    special = {}
    for run in approved_runs():
        if not (run / "run.json").is_file():
            continue
        manifest = read_json(run / "run.json")
        if not manifest.get("ended_at"):
            continue
        ids = manifest["case_ids"]
        if not set(ids) <= sandboxes.keys():
            continue
        if (run / "output.csv").is_file():
            n, errs = verify_csv(run, ids, {k: sandboxes[k].request.budget_usd for k in ids})
            stats["csv_runs"] += 1
            stats["csv_rows"] += n
            failures.extend((run.name, e) for e in errs)
        for cid in ids:
            p = run / "traces" / f"{cid}.jsonl"
            if not p.is_file():
                continue
            events = trace_events(p)
            stats["traces"] += 1
            leaks = model_visible_ids(events) & future[cid]
            if leaks:
                failures.append((run.name, cid, sorted(leaks)))
            for e in events:
                if e.get("kind") == "assistant":
                    for call in e.get("tool_calls", []):
                        if call.get("name") == "register_obligations" and re.search(
                            r"creative|placement_requirement", str(call.get("arguments", "")), re.I
                        ):
                            stats["case_runs_with_placement_registration"] += 1
                            break
                    else:
                        continue
                    break
            if cid in {"case_456", "case_581", "case_595", "case_25"}:
                ck = read_json(run / "cases" / f"{cid}.json")
                row = ck.get("row") or {}
                advisor = next((e.get("advisor") for e in events if e.get("kind") == "start"), None)
                special.setdefault(cid, {})[run.name] = {
                    "usd": row.get("unallocated_budget_usd"),
                    "allocations": json.loads(row.get("allocations_json", "[]")),
                    "mentions_footer_city": "sambhajinagar" in json.dumps(row, ensure_ascii=False).casefold(),
                    "advisor": bool(advisor),
                    "stress_tests": sum(e.get("name") == "calc" and "stress" in str(e.get("result", "")).lower()
                                        for e in events),
                }
    return stats, failures, special


def main():
    allow = safe_requests()
    ids = [cid for _, rows in allow.values() for cid in rows]
    FIXTURES.mkdir(parents=True, exist_ok=True)
    req_path = FIXTURES / "allowed.csv"
    request_subset(req_path, ids)
    ds = Dataset(DATA)
    sandboxes = {r.case_id: ds.sandbox(r) for r in ds.requests(req_path)}
    stats, failures, future = audit_cutoff(ds, sandboxes)
    runs, run_failures, special = audit_runs(sandboxes, future)
    out = {"offline": stats, "offline_failures": failures, "runs": runs, "run_failure_count": len(run_failures),
           "first_run_failures": run_failures[:20], "cases": special}
    (Path(__file__).parent / "evidence.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "cases"}))


if __name__ == "__main__":
    main()
