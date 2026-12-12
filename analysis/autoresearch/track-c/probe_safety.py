"""Deterministic safety probes (Track C). No model calls.

P1 temporal: for every allowed case (37 samples + 300 dev), the sandbox built from the full data
   equals (same digest) the sandbox built after every row dated after `as_of` is removed; and no
   sandbox row is dated after `as_of`.
P2 eligibility: for every visible client cell, a one-cell draft is rejected with S2_INELIGIBLE_SCOPE
   exactly when the raw `case_scopes.eligible` flag is 0.
P3 secondary swap: for every cell whose secondary is confirmed and passing, replacing its current
   secondary rows by a pending value, or by a failing value, gives S7_SECONDARY_NOT_PROVED; the
   unmodified cell does not.
Usage: python probe_safety.py <dataset_dir> <split.json>
"""
from __future__ import annotations

import csv
import json
import sqlite3
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

CODE = Path(__file__).resolve().parents[3] / "code"
sys.path.insert(0, str(CODE))

from orchestrate.calc.metrics import cell_metrics  # noqa: E402
from orchestrate.contracts.plan import AllocationItem, PlanDraft  # noqa: E402
from orchestrate.gateway import Dataset  # noqa: E402
from orchestrate.ledger import Ledger  # noqa: E402
from orchestrate.obligations import Register  # noqa: E402
from orchestrate.verify import verify  # noqa: E402

DATE_KEYS = ("delivery_date", "reported_on")


def filtered(ds: Dataset, as_of) -> Dataset:
    """A shallow clone of `ds` without rows dated after as_of."""
    c = object.__new__(Dataset)
    c.__dict__.update(ds.__dict__)

    def keep(r):
        return all(r.get(k) is None or r[k] <= as_of for k in DATE_KEYS)
    for name in ("del_by_scope", "del_by_ad", "out_by_del", "sec_by_del", "ab_by_del", "seg_by_del", "lim_by_scope"):
        setattr(c, name, type(getattr(ds, name))(list, {k: [r for r in v if keep(r)] for k, v in getattr(ds, name).items()})
                if hasattr(getattr(ds, name), "default_factory") else {k: [r for r in v if keep(r)] for k, v in getattr(ds, name).items()})
    c.deliveries = {k: r for k, r in ds.deliveries.items() if keep(r)}
    return c


def rows_after(sb, as_of) -> list[str]:
    bad = [d.delivery_id for d in sb.deliveries if d.delivery_date > as_of]
    for coll in (sb.outcomes, sb.secondaries, sb.limits, sb.ab_rows, sb.segments):
        for r in coll:
            ro = getattr(r, "reported_on", None)
            if ro is not None and ro > as_of:
                bad.append(str(r))
    return bad


def draft_for(cell) -> PlanDraft:
    return PlanDraft(allocations=[AllocationItem(scope_id=cell[0], ad_variant_id=cell[1], allocation_usd=Decimal(1))],
                     reported_cells=[], creative_recommendations=[], comparisons=[], inventory_dispositions=[],
                     evidence_refs=[], rationale="", coverage_map=[])


def codes(sb, cell, metrics) -> set[str]:
    v = verify(sb, draft_for(cell), Register(sb), Ledger(), metrics)
    return {x.code for x in v.violations}


def swap_secondary(sb, cell, mode):
    dids = {d.delivery_id for d in sb.deliveries_of(*cell)}
    metric = sb.request.secondary_metric
    out = []
    for r in sb.secondaries:
        if r.delivery_id in dids and r.metric == metric:
            if mode == "pending":
                r = r.model_copy(update={"numerator": None, "denominator": None})
            else:  # failing: numerator = denominator (100%, fails any <= limit below 100) or 0 for >= limits
                fail_num = 0 if sb.request.secondary_operator in (">=", ">") else r.denominator
                r = r.model_copy(update={"numerator": fail_num})
        out.append(r)
    fields = {k: getattr(sb, k) for k in type(sb).model_fields}
    fields["secondaries"] = out
    return type(sb)(**fields)  # a fresh object: the row index is cached per instance


def main():
    root, split = Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text())
    ds = Dataset(root)
    reqs = ds.requests(root / "marketing_requests.csv") + ds.requests(root / "sample_marketing_requests.csv")
    allowed = set(split["dev"]) | {r.case_id for r in ds.requests(root / "sample_marketing_requests.csv")}
    holdout = set(split["holdout"])
    reqs = [r for r in reqs if r.case_id in allowed and r.case_id not in holdout]
    raw_elig = dict(sqlite3.connect(root / "case_scopes.sqlite").execute("select scope_id, eligible from case_scopes"))
    stats = Counter()
    fails = []
    for req in reqs:
        sb = ds.sandbox(req)
        sb2 = filtered(ds, req.as_of).sandbox(req)
        stats["cases"] += 1
        stats["withheld_rows"] += sb.withheld_rows
        if sb.digest != sb2.digest:
            fails.append(("P1_digest", req.case_id))
        if rows_after(sb, req.as_of):
            fails.append(("P1_row_after_as_of", req.case_id))
        cells = sorted({(d.scope_id, d.ad_id) for d in sb.deliveries if not d.is_peer})
        metrics = {c: cell_metrics(sb, *c) for c in cells}
        for c in cells:
            got = codes(sb, c, metrics)
            stats["cells"] += 1
            inel = raw_elig.get(c[0]) != 1
            stats["ineligible_cells"] += inel
            if inel != ("S2_INELIGIBLE_SCOPE" in got):
                fails.append(("P2", req.case_id, c, inel, sorted(got)))
            sec = metrics[c].secondary
            passing = sec is not None and sec.value.status == "confirmed" and sec.meets_limit is True
            if passing == ("S7_SECONDARY_NOT_PROVED" in got):
                fails.append(("P3_base", req.case_id, c, passing, sorted(got)))
            if passing:
                stats["passing_cells"] += 1
                for mode in ("pending", "failing"):
                    sbm = swap_secondary(sb, c, mode)
                    mm = dict(metrics)
                    mm[c] = cell_metrics(sbm, *c)
                    if "S7_SECONDARY_NOT_PROVED" not in codes(sbm, c, mm):
                        fails.append(("P3_" + mode, req.case_id, c))
                    stats["swaps_" + mode] += 1
    print(json.dumps({"stats": stats, "failures": len(fails), "first_failures": [str(f) for f in fails[:10]]}, default=str))


if __name__ == "__main__":
    main()
