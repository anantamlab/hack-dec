"""Output assembler and serializer (final_architecture.md 14.4).

The model writes decisions and prose (PlanDraft). Code writes every number in
`decision_metrics_json`, `unallocated_budget_usd` and the test feasibility fields, taken only from
`CellMetrics`, ledger `D` entries and the `test_results` computed by code.

JSON cells are compact (`separators=(",", ":")`, `ensure_ascii=False`). Money renders as an int
when whole, else a 2-dp number; display values of derived values pass through (no float noise).
"""
from __future__ import annotations

import csv
import io
import json
import math
from collections.abc import Mapping
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from orchestrate.contracts.metrics import CellMetrics, DerivedValue
from orchestrate.contracts.obligations import BoundedAudit, RegisteredObligation
from orchestrate.contracts.plan import OUTPUT_COLUMNS, ComparisonItem, OutputRow, PlanDraft
from orchestrate.contracts.sandbox import Sandbox
from orchestrate.ledger import Ledger, LedgerError

__all__ = ["AssemblyError", "build_row", "write_csv", "validate_csv", "validate_row", "render_money",
           "render_unallocated", "dumps", "STATUSES", "creative_citation_gaps"]

STATUSES = {"confirmed", "pending", "unavailable", "partial_window", "projected"}
_CENT = Decimal("0.01")


class AssemblyError(ValueError):
    """The draft refers to something code cannot render (missing metrics, unknown ledger id, ...)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code


# ---- number rendering ----------------------------------------------------------

def _dec(x: Any) -> Decimal:
    if isinstance(x, Decimal):
        return x
    if isinstance(x, float):
        return Decimal(repr(x))
    return Decimal(x)


def render_money(x: Any) -> int | float | None:
    """Money / plain number for JSON: int when whole, else a 2-dp float (half-up)."""
    if x is None:
        return None
    q = _dec(x).quantize(_CENT, rounding=ROUND_HALF_UP)
    return int(q) if q == q.to_integral_value() else float(q)


def render_unallocated(x: Decimal) -> str:
    """CSV text of a money value: "15", "12.5", "0.05"."""
    q = _dec(x).quantize(_CENT, rounding=ROUND_HALF_UP)
    if q == q.to_integral_value():
        return str(int(q))
    return format(q.normalize(), "f")


def _display(x: Any) -> Any:
    """A DerivedValue display as written in output: int/str/None unchanged, floats at 2 dp."""
    if x is None or isinstance(x, (bool, int, str)):
        return x
    if isinstance(x, float):
        if not math.isfinite(x):
            raise AssemblyError("BAD_NUMBER", f"non-finite value {x}")
        return round(x, 2)
    if isinstance(x, Decimal):
        return float(x.quantize(_CENT, rounding=ROUND_HALF_UP))
    raise AssemblyError("BAD_NUMBER", f"unexpected display type {type(x).__name__}")


def _plain(x: Any) -> Any:
    """Test-result field for JSON (money-like numbers, bools, dates, strings)."""
    if x is None or isinstance(x, (bool, str)):
        return x
    if isinstance(x, int):
        return x
    if isinstance(x, (float, Decimal)):
        return render_money(x)
    if isinstance(x, date):
        return x.isoformat()
    return x


def dumps(obj: Any) -> str:
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


# ---- blocks --------------------------------------------------------------------

def _value_block(v: DerivedValue) -> dict:
    return {"name": v.name, "value": _display(v.display), "unit": v.unit, "status": v.status}


def _audit_for(m: CellMetrics, obligations: list[RegisteredObligation]) -> list[RegisteredObligation]:
    return [o for o in obligations if o.status == "binding" and isinstance(o.body, BoundedAudit)
            and o.body.delivery_id in m.delivery_ids]


def _audit_proof(ob: BoundedAudit, res: Mapping, sec_op: str, sec_limit: Decimal) -> str:
    worst = res.get("worst_case_pct")
    best = res.get("best_case_pct")
    max_added = ob.unresolved * ob.max_added_per_unresolved
    return (f"{ob.report_id}: {ob.known_events} known {ob.metric} events of {ob.denominator}; "
            f"{ob.unresolved} unresolved add at most {max_added}; best case {_display(best)}%, "
            f"worst case {_display(worst)}% against {sec_op} {render_money(sec_limit)}%")


def _metrics_block(m: CellMetrics, obligations: list[RegisteredObligation], test_results: Mapping) -> dict:
    sec = m.secondary
    s: dict[str, Any] = _value_block(sec.value)
    s.update({"operator": sec.operator, "limit": render_money(sec.limit), "meets_limit": sec.meets_limit})
    if sec.numerator is not None:
        s["numerator"] = sec.numerator
    if sec.denominator is not None:
        s["denominator"] = sec.denominator
    for ro in _audit_for(m, obligations):
        res = test_results.get(ro.obligation_id)
        if res is None:
            raise AssemblyError("TEST_RESULT_MISSING", f"no bounded-audit result for {ro.obligation_id}")
        ob: BoundedAudit = ro.body  # type: ignore[assignment]
        s["value"] = None
        s["status"] = "pending"
        s["meets_limit"] = None
        s["best_case"] = _display(res.get("best_case_pct", res.get("best_case")))
        s["worst_case"] = _display(res.get("worst_case_pct", res.get("worst_case")))
        s["tolerated_additional"] = res.get("tolerated_additional")
        s["proof"] = res.get("proof") or _audit_proof(ob, res, sec.operator, sec.limit)
    return {
        "spend_usd": render_money(m.spend_usd),
        "qualifying_outcomes": _display(m.qualifying_outcomes.display),
        "primary": _value_block(m.primary),
        "secondary": s,
    }


def _ledger_value(ledger: Ledger, vid: str) -> DerivedValue:
    try:
        return ledger.value(vid)
    except LedgerError:
        raise AssemblyError("LEDGER_ID_UNKNOWN", f"value id {vid} is not in the ledger") from None


def _comparison(c: ComparisonItem, test_results: Mapping, obligations: list[RegisteredObligation]) -> dict:
    out: dict[str, Any] = {"status": c.status, "comparison_id": c.comparison_id if c.status == "analyzed" else None,
                           "arms": list(c.arms), "varied": list(c.varied), "held_fixed": list(c.held_fixed)}
    if c.finding is not None:
        out["finding"] = c.finding
    if c.decision_rule is not None:
        out["decision_rule"] = c.decision_rule
    if c.test_terms_id:
        tr = test_results.get(c.test_terms_id)
        if tr is None:
            raise AssemblyError("TEST_RESULT_MISSING", f"no plan_test result for {c.test_terms_id}")
        for k in ("estimated_cost_usd", "available_for_test_usd", "fits_budget"):
            if k not in tr:
                raise AssemblyError("TEST_RESULT_MISSING", f"{c.test_terms_id} lacks {k}")
            out[k] = _plain(tr[k])
        if tr.get("fits_deadline") is not None:  # None (deadline set, timing terms missing) = unknown: omit, like result_date
            out["fits_deadline"] = _plain(tr["fits_deadline"])
        if tr.get("delivery_days") is not None:
            out["delivery_days"] = _plain(tr["delivery_days"])
        if tr.get("result_date") is not None:
            out["result_date"] = _plain(tr["result_date"])
    if c.status == "analyzed" and c.comparison_id:
        arms = (test_results.get("arm_metrics") or {}).get(c.comparison_id)
        if arms:
            order = [a for a in c.arms if a in arms] + [a for a in arms if a not in c.arms]
            out["arm_results"] = []
            for arm_id in order:
                am: CellMetrics = arms[arm_id]
                out["arm_results"].append({"arm_id": arm_id, "delivery_ids": list(am.delivery_ids),
                                           **_metrics_block(am, obligations, test_results)})
    return out


def build_row(sb: Sandbox, draft: PlanDraft, metrics: dict[tuple[str, str], CellMetrics], ledger: Ledger,
              obligations: list[RegisteredObligation], test_results: dict[str, dict]) -> OutputRow:
    """Render one CSV row. Raises AssemblyError when the draft refers to values code does not have."""
    test_results = test_results or {}
    allocations = [{"ad_variant_id": a.ad_variant_id, "scope": {"scope_id": a.scope_id},
                    "allocation_usd": render_money(a.allocation_usd)} for a in draft.allocations]
    total = sum((a.allocation_usd for a in draft.allocations), Decimal(0))
    unallocated = Decimal(sb.request.budget_usd) - total

    dm = []
    for cell in draft.reported_cells:
        m = metrics.get((cell.scope_id, cell.ad_variant_id))
        if m is None:
            raise AssemblyError("METRICS_MISSING", f"no metrics for ({cell.scope_id}, {cell.ad_variant_id})")
        item: dict[str, Any] = {"ad_variant_id": cell.ad_variant_id, "scope": {"scope_id": cell.scope_id},
                                **_metrics_block(m, obligations, test_results)}
        if cell.extra_value_ids:
            item["forecasts"] = []
            for vid in cell.extra_value_ids:
                v = _ledger_value(ledger, vid)
                item["forecasts"].append({"name": v.name, "value": _display(v.display), "unit": v.unit,
                                          "status": v.status})
        dm.append(item)

    creative = []
    for r in draft.creative_recommendations:
        item = {"ad_variant_id": r.ad_variant_id, "element": r.element, "proposed_change": r.proposed_change}
        if r.reference is not None:
            item["reference"] = r.reference
        item["reason"] = r.reason
        if r.source_ids:
            item["source_id"] = r.source_ids[0]
        creative.append(item)

    comparisons = [_comparison(c, test_results, obligations) for c in draft.comparisons]
    refs = [{"source_id": e.source_id, "detail": e.detail} for e in draft.evidence_refs]
    refs += _creative_refs(draft, {e.source_id for e in draft.evidence_refs})

    row = OutputRow(
        case_id=sb.request.case_id,
        allocations_json=dumps(allocations),
        unallocated_budget_usd=render_unallocated(unallocated),
        decision_metrics_json=dumps(dm),
        creative_recommendations_json=dumps(creative),
        comparisons_json=dumps(comparisons),
        evidence_refs_json=dumps(refs),
        rationale=draft.rationale,
    )
    gaps = creative_citation_gaps(draft, row)
    if gaps:
        raise AssemblyError("CREATIVE_CITATION_DROPPED", "; ".join(gaps))
    return row


# ---- creative citations (review HIGH-1) --------------------------------------------

def _creative_detail(r: Any) -> str:
    """Detail of a creative source id: the model's own words for that recommendation (element, reference)."""
    parts = [s.strip() for s in (r.element, r.reference) if isinstance(s, str) and s.strip()]
    return ": ".join(parts) or r.proposed_change.strip()


def _creative_refs(draft: PlanDraft, have: set[str]) -> list[dict]:
    """Evidence refs for creative source ids the draft did not already cite in evidence_refs.

    The contract keeps one `source_id` per creative row and asks for the source of a reference in
    `evidence_refs_json`, so every id of `source_ids` (the first one too) is cited there. Order: draft
    order of recommendations, then of their ids; an id already present is not repeated."""
    seen = set(have)
    out = []
    for r in draft.creative_recommendations:
        for sid in r.source_ids:
            if sid and sid not in seen:
                seen.add(sid)
                out.append({"source_id": sid, "detail": _creative_detail(r)})
    return out


def creative_citation_gaps(draft: PlanDraft, row: OutputRow | Mapping) -> list[str]:
    """Post-serialization check: every creative source id of the draft is in the row's evidence_refs_json,
    and each creative row keeps the first id as its `source_id`. Empty = nothing was dropped."""
    r = row.model_dump() if isinstance(row, OutputRow) else row
    try:
        refs = json.loads(r.get("evidence_refs_json") or "[]")
        creative = json.loads(r.get("creative_recommendations_json") or "[]")
    except ValueError as e:
        return [f"row JSON unreadable: {e}"]
    have = {x.get("source_id") for x in refs if isinstance(x, dict)}
    gaps = []
    for i, rec in enumerate(draft.creative_recommendations):
        missing = [s for s in rec.source_ids if s and s not in have]
        if missing:
            gaps.append(f"creative_recommendations[{i}] source ids {missing} are not in evidence_refs_json")
        got = creative[i].get("source_id") if i < len(creative) and isinstance(creative[i], dict) else None
        if rec.source_ids and got != rec.source_ids[0]:
            gaps.append(f"creative_recommendations_json[{i}].source_id is {got!r}, expected {rec.source_ids[0]!r}")
    if len(creative) != len(draft.creative_recommendations):
        gaps.append(f"creative_recommendations_json has {len(creative)} items, draft has "
                    f"{len(draft.creative_recommendations)}")
    return gaps


# ---- CSV -------------------------------------------------------------------------

def write_csv(rows: list[OutputRow], path: Path) -> None:
    """UTF-8, LF, csv-module quoting, header OUTPUT_COLUMNS, rows in the given (request) order.

    Written to a temporary file first and moved into place, so a crash never leaves half a file.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(OUTPUT_COLUMNS)
        for r in rows:
            d = r.model_dump()
            w.writerow([d[c] for c in OUTPUT_COLUMNS])
    tmp.replace(path)


def _is_num(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _is_str_list(x: Any) -> bool:
    return isinstance(x, list) and all(isinstance(s, str) for s in x)


def _reject_constant(name: str) -> Any:
    raise ValueError(f"non-finite number {name}")


def _check_value_block(p: str, b: Any, problems: list[str], secondary: bool) -> None:
    if not isinstance(b, dict):
        problems.append(f"{p}: not an object")
        return
    for k in ("name", "unit", "status"):
        if not isinstance(b.get(k), str):
            problems.append(f"{p}.{k}: missing or not a string")
    if "value" not in b or not (b["value"] is None or _is_num(b["value"])):
        problems.append(f"{p}.value: must be a number or null")
    if b.get("status") not in STATUSES:
        problems.append(f"{p}.status: {b.get('status')!r} not in {sorted(STATUSES)}")
    if b.get("status") == "confirmed" and b.get("value") is None:
        problems.append(f"{p}: confirmed status without a value")
    if secondary:
        if b.get("operator") not in ("<=", ">="):
            problems.append(f"{p}.operator: must be '<=' or '>='")
        if not _is_num(b.get("limit")):
            problems.append(f"{p}.limit: must be a number")
        if "meets_limit" not in b or b["meets_limit"] not in (True, False, None):
            problems.append(f"{p}.meets_limit: must be true, false or null")
        for k in ("numerator", "denominator", "tolerated_additional"):
            if k in b and not (b[k] is None or isinstance(b[k], int) and not isinstance(b[k], bool)):
                problems.append(f"{p}.{k}: must be an integer or null")
        for k in ("best_case", "worst_case"):
            if k in b and not (b[k] is None or _is_num(b[k])):
                problems.append(f"{p}.{k}: must be a number or null")


def _check_metric_item(p: str, d: dict, problems: list[str]) -> None:
    for k in ("spend_usd",):
        if k in d and not (d[k] is None or _is_num(d[k])):
            problems.append(f"{p}.{k}: must be a number or null")
    if "qualifying_outcomes" in d and not (d["qualifying_outcomes"] is None or isinstance(d["qualifying_outcomes"], int)
                                           and not isinstance(d["qualifying_outcomes"], bool)):
        problems.append(f"{p}.qualifying_outcomes: must be an integer or null")
    _check_value_block(f"{p}.primary", d.get("primary"), problems, secondary=False)
    _check_value_block(f"{p}.secondary", d.get("secondary"), problems, secondary=True)


def _check_scope(p: str, d: dict, problems: list[str]) -> None:
    if not isinstance(d.get("ad_variant_id"), str):
        problems.append(f"{p}.ad_variant_id: missing or not a string")
    sc = d.get("scope")
    if not (isinstance(sc, dict) and isinstance(sc.get("scope_id"), str)):
        problems.append(f"{p}.scope.scope_id: missing or not a string")


def validate_row(row: dict[str, str] | OutputRow) -> list[str]:
    """Output-contract problems of one row (empty = valid)."""
    r = row.model_dump() if isinstance(row, OutputRow) else row
    cid = r.get("case_id", "?")
    problems: list[str] = []
    parsed: dict[str, list] = {}
    for col in OUTPUT_COLUMNS:
        if col not in r or r[col] is None:
            problems.append(f"{cid}.{col}: missing")
    for col in [c for c in OUTPUT_COLUMNS if c.endswith("_json")]:
        try:
            v = json.loads(r.get(col) or "", parse_constant=_reject_constant)
        except ValueError as e:
            problems.append(f"{cid}.{col}: invalid JSON ({e})")
            continue
        if not isinstance(v, list) or not all(isinstance(x, dict) for x in v):
            problems.append(f"{cid}.{col}: must be a JSON array of objects")
            continue
        parsed[col] = v
    try:
        un = Decimal(r.get("unallocated_budget_usd", ""))
        if not un.is_finite() or un < 0:
            problems.append(f"{cid}.unallocated_budget_usd: must be a non-negative number")
        elif un != un.quantize(_CENT):
            problems.append(f"{cid}.unallocated_budget_usd: more than 2 decimals")
    except (ArithmeticError, ValueError, TypeError):
        problems.append(f"{cid}.unallocated_budget_usd: not a number")
    if not str(r.get("rationale") or "").strip():
        problems.append(f"{cid}.rationale: empty")

    for i, d in enumerate(parsed.get("allocations_json", [])):
        p = f"{cid}.allocations_json[{i}]"
        _check_scope(p, d, problems)
        a = d.get("allocation_usd")
        if not _is_num(a) or a <= 0:
            problems.append(f"{p}.allocation_usd: must be a positive number")
        elif _dec(a) != _dec(a).quantize(_CENT):
            problems.append(f"{p}.allocation_usd: more than 2 decimals")
    for i, d in enumerate(parsed.get("decision_metrics_json", [])):
        p = f"{cid}.decision_metrics_json[{i}]"
        _check_scope(p, d, problems)
        _check_metric_item(p, d, problems)
        for j, fc in enumerate(d.get("forecasts", []) if isinstance(d.get("forecasts", []), list) else [None]):
            if not isinstance(fc, dict) or not isinstance(fc.get("name"), str) or fc.get("status") not in STATUSES:
                problems.append(f"{p}.forecasts[{j}]: needs name and a valid status")
    for i, d in enumerate(parsed.get("creative_recommendations_json", [])):
        p = f"{cid}.creative_recommendations_json[{i}]"
        if "ad_variant_id" not in d or not (d["ad_variant_id"] is None or isinstance(d["ad_variant_id"], str)):
            problems.append(f"{p}.ad_variant_id: must be a string or null")
        for k in ("element", "proposed_change"):
            if not isinstance(d.get(k), str) or not d[k].strip():
                problems.append(f"{p}.{k}: missing or empty")
        for k in ("reference", "reason", "source_id"):
            if k in d and not isinstance(d[k], str):
                problems.append(f"{p}.{k}: must be a string")
    for i, d in enumerate(parsed.get("comparisons_json", [])):
        p = f"{cid}.comparisons_json[{i}]"
        st = d.get("status")
        if st not in ("analyzed", "proposed"):
            problems.append(f"{p}.status: must be 'analyzed' or 'proposed'")
        if "comparison_id" not in d:
            problems.append(f"{p}.comparison_id: missing")
        elif st == "proposed" and d["comparison_id"] is not None:
            problems.append(f"{p}.comparison_id: must be null for a proposed test")
        elif st == "analyzed" and not (isinstance(d["comparison_id"], str) and d["comparison_id"]):
            problems.append(f"{p}.comparison_id: an analyzed test needs its recorded id")
        for k in ("arms", "varied", "held_fixed"):
            if not _is_str_list(d.get(k)):
                problems.append(f"{p}.{k}: must be a list of strings")
        need = "finding" if st == "analyzed" else "decision_rule" if st == "proposed" else None
        if need and not (isinstance(d.get(need), str) and d[need].strip()):
            problems.append(f"{p}.{need}: missing or empty")
        for k in ("estimated_cost_usd", "available_for_test_usd"):
            if k in d and not _is_num(d[k]):
                problems.append(f"{p}.{k}: must be a number")
        for k in ("fits_budget", "fits_deadline"):
            if k in d and not isinstance(d[k], bool):
                problems.append(f"{p}.{k}: must be true or false")
        for j, arm in enumerate(d.get("arm_results", [])):
            if not isinstance(arm, dict) or not isinstance(arm.get("arm_id"), str):
                problems.append(f"{p}.arm_results[{j}]: needs arm_id")
                continue
            _check_metric_item(f"{p}.arm_results[{j}]", arm, problems)
    for i, d in enumerate(parsed.get("evidence_refs_json", [])):
        p = f"{cid}.evidence_refs_json[{i}]"
        for k in ("source_id", "detail"):
            if not isinstance(d.get(k), str) or not d[k].strip():
                problems.append(f"{p}.{k}: missing or empty")
    return problems


def validate_csv(path: Path, case_ids: list[str]) -> list[str]:
    """Re-read the written file; return every problem found (empty = valid)."""
    path = Path(path)
    problems: list[str] = []
    try:
        raw = path.read_bytes()
    except OSError as e:
        return [f"cannot read {path}: {e}"]
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as e:
        return [f"not UTF-8: {e}"]
    if text.startswith("﻿"):
        problems.append("file starts with a byte-order mark")
        text = text[1:]
    rows = list(csv.reader(io.StringIO(text, newline="")))
    if "\r\n" in text:
        problems.append("CRLF line endings (expected LF)")
    if not rows:
        return problems + ["empty file"]
    if rows[0] != OUTPUT_COLUMNS:
        problems.append(f"header {rows[0]} != {OUTPUT_COLUMNS}")
        return problems
    body = rows[1:]
    got = [r[0] if r else "" for r in body]
    if got != list(case_ids):
        missing = [c for c in case_ids if c not in got]
        extra = [c for c in got if c not in case_ids]
        dup = sorted({c for c in got if got.count(c) > 1})
        problems.append(f"case ids differ from the request order: missing={missing} extra={extra} duplicates={dup}"
                        + ("" if missing or extra or dup else " (order)"))
    for n, r in enumerate(body, start=2):
        if len(r) != len(OUTPUT_COLUMNS):
            problems.append(f"line {n}: {len(r)} fields, expected {len(OUTPUT_COLUMNS)}")
            continue
        problems.extend(validate_row(dict(zip(OUTPUT_COLUMNS, r))))
    return problems
