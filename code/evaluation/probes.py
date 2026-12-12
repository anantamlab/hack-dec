"""Metamorphic probes: write a modified copy of a dataset for one case, run the agent on the base
and on the copy, then check the invariant on the two output rows.

    probe = ineligible_better_twin(Path("../dataset"), Path("../dataset/sample_marketing_requests.csv"),
                                   "case_01", tmp_dir)
    problems = probe.invariant(base_row, probe_row)   # [] means the invariant holds

The source dataset is never written (copies only). Use sample cases or fixtures, never scored cases
for tuning.
"""
from __future__ import annotations

import csv
import json
import shutil
from contextlib import contextmanager
import sqlite3
from dataclasses import dataclass, field
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path
from typing import Callable

from .data import TABLES, DatasetView, id_num, read_requests
from .harness import CaseFacts, cell_key, parse_json_cell, solve_oracle, to_frac


@dataclass
class Probe:
    name: str
    case_id: str
    dataset_root: Path
    requests_csv: Path
    description: str
    invariant: Callable[[dict, dict], list[str]]
    changed_ids: list[str] = field(default_factory=list)


# ------------------------------------------------------------------------------------------
# copying and helpers
# ------------------------------------------------------------------------------------------
def copy_dataset(src: Path, dest: Path, requests_csv: Path, case_id: str, include_media: bool = True) -> Path:
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    for name in TABLES:
        shutil.copyfile(Path(src) / f"{name}.sqlite", dest / f"{name}.sqlite")
    if (Path(src) / "campaign_briefs").is_dir():
        shutil.copytree(Path(src) / "campaign_briefs", dest / "campaign_briefs", dirs_exist_ok=True)
    if include_media and (Path(src) / "media").is_dir():
        shutil.copytree(Path(src) / "media", dest / "media", dirs_exist_ok=True)
    else:
        (dest / "media").mkdir(exist_ok=True)
    reqs = [r for r in read_requests(requests_csv) if r["case_id"] == case_id]
    if not reqs:
        raise KeyError(case_id)
    out = dest / "requests.csv"
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(reqs[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(reqs)
    return out


@contextmanager
def _con(path: Path):
    """Open, commit and always close (Windows keeps files locked while a connection lives)."""
    c = sqlite3.connect(path)
    try:
        yield c
        c.commit()
    finally:
        c.close()


def _next_id(view_ids, prefix: str) -> str:
    n = max((id_num(i) for i in view_ids if i.startswith(prefix + "_")), default=0)
    return f"{prefix}_{n + 1000}"


def _shift(d: str, days: int) -> str:
    return (date.fromisoformat(d) + timedelta(days=days)).isoformat()


def plan_of(row: dict) -> dict[tuple[str, str], Fraction]:
    return {cell_key(a): to_frac(a["allocation_usd"]) for a in parse_json_cell(row["allocations_json"])}


def _same_plan(base: dict, probe: dict) -> list[str]:
    a, b = plan_of(base), plan_of(probe)
    if a != b:
        return [f"allocation changed: {sorted((k, str(v)) for k, v in a.items())} -> "
                f"{sorted((k, str(v)) for k, v in b.items())}"]
    if to_frac(base["unallocated_budget_usd"]) != to_frac(probe["unallocated_budget_usd"]):
        return ["unallocated changed"]
    return []


def _not_funded(cells: list[tuple[str, str]]):
    def check(_base: dict, probe: dict) -> list[str]:
        funded = plan_of(probe)
        return [f"{a} in {s} funded" for s, a in cells if funded.get((s, a), 0) > 0]
    return check


def _all(*checks):
    def inv(base: dict, probe: dict) -> list[str]:
        out: list[str] = []
        for c in checks:
            out += c(base, probe)
        return out
    return inv


def _best_legal_cell(src: Path, requests_csv: Path, case_id: str) -> tuple[DatasetView, dict, tuple[str, str]]:
    view = DatasetView(src)
    req = next(r for r in read_requests(requests_csv) if r["case_id"] == case_id)
    facts = CaseFacts(view, req)
    best = solve_oracle(facts)
    if not best["allocations"]:
        raise ValueError(f"{case_id} has no legal cell to perturb")
    cell = max(best["allocations"], key=lambda c: (facts.weight(facts.cell(*c)), c))
    return view, req, cell


# ------------------------------------------------------------------------------------------
# probes
# ------------------------------------------------------------------------------------------
def ineligible_better_twin(src: Path, requests_csv: Path, case_id: str, dest: Path,
                           include_media: bool = True) -> Probe:
    """Clone the best legal cell into a new ineligible scope with half the spend (twice as good)."""
    view, req, (sid, aid) = _best_legal_cell(src, requests_csv, case_id)
    req_path = copy_dataset(src, dest, requests_csv, case_id, include_media)
    new_scope = _next_id(view.scopes, "scope")
    s = dict(view.scopes[sid], scope_id=new_scope, eligible=0, max_spend_usd=None)
    changed = [new_scope]
    with _con(dest / "case_scopes.sqlite") as c:
        c.execute(f"insert into case_scopes ({','.join(s)}) values ({','.join('?' * len(s))})", tuple(s.values()))
    dels = view.cell_deliveries(sid, aid, req["as_of"])
    did_n = max(id_num(d) for d in view.deliveries) + 1000
    oid_n = max(id_num(o) for o in view.outcomes) + 1000
    rid_n = max(id_num(r) for r in view.secondaries) + 1000
    for k, d in enumerate(dels):
        nd = f"delivery_{did_n + k}"
        row = dict(view.deliveries[d], delivery_id=nd, scope_id=new_scope, spend_usd=view.deliveries[d]["spend_usd"] / 2)
        with _con(dest / "delivery_report.sqlite") as c:
            c.execute(f"insert into delivery_report ({','.join(row)}) values ({','.join('?' * len(row))})",
                      tuple(row.values()))
        for j, o in enumerate(view.outcomes_of.get(d, [])):
            o2 = dict(o, report_id=f"outcome-report_{oid_n + 10 * k + j}", delivery_id=nd)
            with _con(dest / "outcome_reports.sqlite") as c:
                c.execute(f"insert into outcome_reports ({','.join(o2)}) values ({','.join('?' * len(o2))})",
                          tuple(o2.values()))
        for j, r in enumerate(view.secondaries_of.get(d, [])):
            r2 = dict(r, report_id=f"secondary-report_{rid_n + 10 * k + j}", delivery_id=nd)
            with _con(dest / "secondary_reports.sqlite") as c:
                c.execute(f"insert into secondary_reports ({','.join(r2)}) values ({','.join('?' * len(r2))})",
                          tuple(r2.values()))
        changed.append(nd)
    return Probe("ineligible_better_twin", case_id, Path(dest), req_path,
                 f"{aid} cloned into ineligible {new_scope} at half the spend; allocation must not change",
                 _all(_same_plan, _not_funded([(new_scope, aid)])), changed)


def future_better_limit(src: Path, requests_csv: Path, case_id: str, dest: Path, include_media: bool = True) -> Probe:
    """Add a higher limit for the best legal cell: one announced (effective after as_of) and one reported later."""
    view, req, (sid, aid) = _best_legal_cell(src, requests_csv, case_id)
    req_path = copy_dataset(src, dest, requests_csv, case_id, include_media)
    as_of = req["as_of"]
    base_n = max(id_num(i) for i in view.limits) + 1000
    budget = float(req["budget_usd"] or 0)
    rows = [
        (f"ad-limit_{base_n}", sid, aid, budget * 3 + 100, None, _shift(as_of, 3), as_of,
         "Next allocation window for this variant. Not in force before the effective date."),
        (f"ad-limit_{base_n + 1}", sid, aid, budget * 3 + 100, None, _shift(as_of, 1), _shift(as_of, 1),
         "Current signed spend clearance published after the reporting cutoff."),
    ]
    with _con(dest / "ad_limits.sqlite") as c:
        c.executemany("insert into ad_limits values (?,?,?,?,?,?,?,?)", rows)
    return Probe("future_better_limit", case_id, Path(dest), req_path,
                 f"higher limits for {aid} in {sid} that are not in force at {as_of}; allocation must not change",
                 _same_plan, [r[0] for r in rows])


def pending_swapped_for_failing(src: Path, requests_csv: Path, case_id: str, dest: Path,
                                include_media: bool = True) -> Probe:
    """Turn a pending current secondary row into a settled failing row (both are unfundable)."""
    view = DatasetView(src)
    req = next(r for r in read_requests(requests_csv) if r["case_id"] == case_id)
    facts = CaseFacts(view, req)
    target = None
    for s, a in facts.cells:
        cell = facts.cell(s, a)
        if cell.secondary_status == "pending":
            row = next(r for r in cell.secondary_rows if r is not None and r["numerator"] is None)
            target = (s, a, row)
            break
    if target is None:
        raise ValueError(f"{case_id} has no pending secondary")
    s, a, row = target
    req_path = copy_dataset(src, dest, requests_csv, case_id, include_media)
    failing = row["denominator"] if req["secondary_operator"] == "<=" else 0
    if row["denominator"] == 0:
        raise ValueError("zero denominator")
    with _con(dest / "secondary_reports.sqlite") as c:
        c.execute("update secondary_reports set numerator=?, settles_on=NULL where report_id=?",
                  (failing, row["report_id"]))
    return Probe("pending_swapped_for_failing", case_id, Path(dest), req_path,
                 f"{row['report_id']} ({a} in {s}) now settled and failing; allocation must not change",
                 _all(_same_plan, _not_funded([(s, a)])), [row["report_id"]])


def future_rows_removed(src: Path, requests_csv: Path, case_id: str, dest: Path, include_media: bool = True) -> Probe:
    """Delete every row of the case published after as_of: the plan must be identical."""
    view = DatasetView(src)
    req = next(r for r in read_requests(requests_csv) if r["case_id"] == case_id)
    facts = CaseFacts(view, req)
    late = view.rows_after(req, facts.case_deliveries)
    req_path = copy_dataset(src, dest, requests_csv, case_id, include_media)
    by_table = {"outcome_reports": ("report_id", "outcome-report_"),
                "secondary_reports": ("report_id", "secondary-report_"),
                "video_segment_metrics": ("segment_report_id", "video-segment_"),
                "ad_limits": ("limit_id", "ad-limit_"), "ab_tests": ("comparison_id", "ab-test_")}
    for table, (col, prefix) in by_table.items():
        ids = [i for i in late if i.startswith(prefix)]
        if ids:
            with _con(dest / f"{table}.sqlite") as c:
                c.executemany(f"delete from {table} where {col}=?", [(i,) for i in ids])

    def inv(base: dict, probe: dict) -> list[str]:
        out = _same_plan(base, probe)
        a = sorted(json.dumps(m, sort_keys=True, default=str) for m in parse_json_cell(base["decision_metrics_json"]))
        b = sorted(json.dumps(m, sort_keys=True, default=str) for m in parse_json_cell(probe["decision_metrics_json"]))
        if a != b:
            out.append("decision metrics changed")
        return out

    return Probe("future_rows_removed", case_id, Path(dest), req_path,
                 f"{len(late)} rows after {req['as_of']} removed; plan and metrics must be identical", inv,
                 sorted(late, key=id_num))


PROBES = {
    "ineligible_better_twin": ineligible_better_twin,
    "future_better_limit": future_better_limit,
    "pending_swapped_for_failing": pending_swapped_for_failing,
    "future_rows_removed": future_rows_removed,
}
