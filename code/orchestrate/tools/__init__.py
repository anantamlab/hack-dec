"""The 8 model-facing tools over the gateway, calculator, media, register, solver and verifier.

Every result is JSON: {"ok": true, ...} or {"ok": false, "error": {"code", "message"}}.
Rows returned are surfaced in the ledger; derived values get D ids; media observations get M ids.
"""
from __future__ import annotations

import asyncio
import base64
import json
import math
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from fractions import Fraction
from typing import Any

from pydantic import BaseModel, ValidationError

from ..contracts.llm import ImagePart, ToolSpec
from ..contracts.metrics import CellMetrics, DerivedValue
from ..contracts.obligations import CellRef, Judgment, TestTerms
from ..contracts.plan import OutputRow, PlanDraft
from ..contracts.sandbox import Sandbox
from ..contracts.tools import TOOL_ARG_MODELS
from ..contracts.verdict import Verdict

TOOL_DESCRIPTIONS = {
    "get_evidence": "Read visible rows of one view with typed filters. Views: cell (scope_id+ad_id: deliveries, outcome/secondary history, limits, values), deliveries, outcomes, secondaries, limits, comparison (comparison_id: arms, texts, pooled arm values, diagnostics), segments (delivery_id), creative (ad_id), peers, scopes, brief. Set include_superseded=true to see superseded snapshots. Example: {\"view\":\"comparison\",\"comparison_id\":\"ab-test_01\"}.",
    "inspect_media": "Look at a creative. Images: overview (full image) or crop (crop_box fractions). Videos: overview (contact sheet over the whole video), played_window (frames inside the played window of delivery_id, from its segment rows), times (displayed frames at times_ms), crop (crop of the frame at times_ms[0]). Returns images with the displayed interval of each frame (ms from the start of the original video) and an M id. Example: {\"ad_id\":\"ad_13\",\"delivery_id\":\"delivery_03\",\"mode\":\"played_window\",\"question\":\"Is the order-ahead screen shown?\"}.",
    "calc": "Exact arithmetic; returns a D id for calc operands and reported_cells.extra_value_ids (in client text write its value, not the id). Set projected=true when an operand is a forecast or planned amount. Operations: cell_metrics (cell), pooled_metrics (delivery_ids), rate (numerator, denominator -> percent), ratio (a, b), per_100 (count, spend), net_value (outcomes, unit_value, incentive, spend), projection_floor (price, hist_spend, hist_outcomes), stress_test (numerator, denominator, k: rate after k more events and whether it meets the request limit), wilson_interval (k, n), difference (a, b), sum (values: comma-separated), bounded_audit (known, unresolved, max_added, denominator). Operands may be numbers or D ids. Example: {\"operation\":\"stress_test\",\"operands\":{\"numerator\":1,\"denominator\":16,\"k\":1}}.",
    "register_obligations": "Register binding clauses as typed obligations with verbatim spans (one call for all). Returns per item: obligation id, status binding|context|rejected and the reason. Withdraw ids with `withdraw`.",
    "record_judgments": "Record your judgments (creative compliance per cell 'scope_id|ad_id', comparison validity, definition compatibility, reference disposition, binding_unrepresented for a sentence 'Q3'). Each needs evidence refs (source ids or M ids).",
    "solve_allocation": "Compute the legal allocation under every hard rule and binding obligation for an objective: max_projected_outcomes (default for cost_per_outcome), min_blended_cost, max_net_value, max_total_spend, or priority_fill with your own cell order. Returns allocations, total, objective value, binding constraints, per-cell headroom and excluded cells with reasons. Advisory: you decide.",
    "plan_test": "Cost and timing of a proposed test from a registered TestTerms obligation and a rollout total: estimated_cost_usd, available_for_test_usd, fits_budget, delivery_days, result_date, fits_deadline (only with a result deadline).",
    "submit_plan": "Submit the PlanDraft. dry_run=true only checks it. dry_run=false is the final submission: accepted plans are written unchanged; rejected plans come back with exact violations to fix.",
}


def tool_specs() -> list[ToolSpec]:
    specs = [ToolSpec(name=n, description=TOOL_DESCRIPTIONS[n], parameters=_clean_schema(m.model_json_schema()))
             for n, m in TOOL_ARG_MODELS.items()]
    for s in specs:
        if s.name == "submit_plan":
            _require_status_keys(s.parameters)
    return specs


# Keys of a comparison that the verifier requires by status (analyzed -> finding, proposed ->
# decision_rule). They stay nullable in the contract, but the schema lists them as required: with
# optional keys the model can drop `finding` and resubmit the same draft until corrections run out
# (replay probe, track-c EXPERIMENTS.md H3: 2/24 resampled corrections carried the key, 24/24 when required).
_COMPARISON_STATUS_KEYS = ("finding", "decision_rule")


def _require_status_keys(schema: dict) -> None:
    item = schema["properties"]["plan"]["properties"]["comparisons"]["items"]
    req = item.setdefault("required", [])
    req += [k for k in _COMPARISON_STATUS_KEYS if k in item["properties"] and k not in req]


def _clean_schema(s: dict) -> dict:
    """Inline $defs so providers with weak $ref support still validate."""
    defs = s.pop("$defs", {})

    def walk(x):
        if isinstance(x, dict):
            if "$ref" in x and len(x) == 1:
                return walk(dict(defs[x["$ref"].split("/")[-1]]))
            return {k: walk(v) for k, v in x.items() if k != "title"}
        if isinstance(x, list):
            return [walk(v) for v in x]
        return x

    return walk(s)


def _jsonable(x: Any) -> Any:
    if isinstance(x, BaseModel):
        return _jsonable(x.model_dump(mode="json"))
    if isinstance(x, dict):
        return {str(k): _jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, set)):
        return [_jsonable(v) for v in x]
    if isinstance(x, Decimal):
        return int(x) if x == x.to_integral_value() else float(x)
    if isinstance(x, Fraction):
        return float(round(x, 6))
    if isinstance(x, date):
        return x.isoformat()
    return x


def _err(code: str, msg: str) -> dict:
    return {"ok": False, "error": {"code": code, "message": msg}}


def _frac(v) -> Fraction:
    if isinstance(v, Fraction):
        return v
    return Fraction(Decimal(str(v)))


def _dv(formula: str, name: str, unit: str, value: Fraction | None, status: str = "confirmed",
        operands: dict | None = None, source_ids: list[str] | None = None, note: str | None = None) -> DerivedValue:
    from ..calc.metrics import display
    disp = None
    if value is not None:
        disp = int(value) if (unit == "count" and value.denominator == 1) else display(value, "USD" if unit == "count" else unit)
    return DerivedValue(formula=formula, name=name, unit=unit,
                        exact=None if value is None else (value.numerator, value.denominator),
                        display=disp, status=status, operands={k: _jsonable(v) for k, v in (operands or {}).items()},
                        source_ids=source_ids or [], note=note)


def with_value_ids(ledger, m: CellMetrics) -> CellMetrics:
    """Store the cell's derived values in the ledger and return the metrics carrying their D ids."""
    def put(v):
        return None if v is None else ledger.value(ledger.add_value(v))
    sec = m.secondary.model_copy(update={"value": put(m.secondary.value)})
    return m.model_copy(update={"qualifying_outcomes": put(m.qualifying_outcomes), "primary": put(m.primary),
                                "secondary": sec})


def audit_results(binding, request) -> dict[str, dict]:
    """Code-computed bounded-audit result per binding BoundedAudit (assembler and model read it by O id)."""
    from ..calc import stats
    out = {}
    for ro in binding:
        b = ro.body
        if getattr(b, "type", None) == "BoundedAudit":
            out[ro.obligation_id] = stats.bounded_audit(b.known_events, b.unresolved, b.max_added_per_unresolved,
                                                        b.denominator, request.secondary_operator,
                                                        request.secondary_limit_pct)
    return out


@dataclass
class CaseState:
    sb: Sandbox
    metrics: dict[tuple[str, str], CellMetrics]
    ledger: Any
    register: Any
    media: Any
    settings: Any
    arm_metrics: dict[str, dict[str, CellMetrics]] = field(default_factory=dict)
    images_used: int = 0
    last_draft: PlanDraft | None = None
    accepted_draft: PlanDraft | None = None
    accepted_row: OutputRow | None = None
    test_results: dict[str, dict] = field(default_factory=dict)
    verdicts: list[dict] = field(default_factory=list)
    unit_values: dict[tuple[str, str], Fraction] = field(default_factory=dict)


class CaseTools:
    """Executes tool calls for one case. Pure functions of the case state plus ledger appends."""

    def __init__(self, st: CaseState):
        self.st = st

    # ------------------------------------------------------------------ dispatch
    async def call(self, name: str, arguments: dict | None, call_id: str) -> tuple[dict, list[ImagePart]]:
        model = TOOL_ARG_MODELS.get(name)
        if model is None:
            return _err("UNKNOWN_TOOL", f"no tool named {name}"), []
        if arguments is None:
            return _err("INVALID_JSON", "the arguments were not valid JSON"), []
        try:
            args = model.model_validate(arguments)
        except ValidationError as e:
            return _err("INVALID_ARGUMENTS", _short_validation(e)), []
        try:
            fn = getattr(self, f"_t_{name}")
            res = await asyncio.to_thread(fn, args, call_id)  # media decode and CP-SAT must not block other cases
        except ToolError as e:
            return _err(e.code, str(e)), []
        except Exception as e:  # noqa: BLE001
            code = getattr(e, "code", None)
            if code and type(e).__name__ in ("MediaError", "AssemblyError"):
                return _err(code, str(e)), []
            return _err("TOOL_ERROR", f"{type(e).__name__}: {e}"), []
        if isinstance(res, tuple):
            return _jsonable(res[0]), res[1]
        return _jsonable(res), []

    # ------------------------------------------------------------------ get_evidence
    def _t_get_evidence(self, a, call_id):
        sb = self.st.sb
        ids: list[str] = []
        rows: list[Any] = []

        def keep(rs):
            for r in rs:
                rows.append(r)
                for k in ("delivery_id", "report_id", "limit_id", "segment_report_id", "scope_id", "ad_id", "comparison_id"):
                    v = getattr(r, k, None)
                    if v:
                        ids.append(v)

        sup = a.include_superseded
        dels = [d for d in sb.deliveries if (a.scope_id is None or d.scope_id == a.scope_id)
                and (a.ad_id is None or d.ad_id == a.ad_id) and (a.delivery_id is None or d.delivery_id == a.delivery_id)]
        dids = {d.delivery_id for d in dels}
        out: dict[str, Any] = {"ok": True, "view": a.view}
        if a.view == "cell":
            if not (a.scope_id and a.ad_id):
                raise ToolError("MISSING_FILTER", "view=cell needs scope_id and ad_id")
            keep(dels)
            keep([o for o in sb.outcomes if o.delivery_id in dids and (sup or o.snapshot != "superseded")])
            keep([s for s in sb.secondaries if s.delivery_id in dids and (sup or s.snapshot != "superseded")])
            keep([x for x in sb.limits if x.scope_id == a.scope_id and x.ad_id == a.ad_id])
            keep([g for g in sb.segments if g.delivery_id in dids])
            m = self.st.metrics.get((a.scope_id, a.ad_id))
            out["values"] = m
        elif a.view == "deliveries":
            keep(dels)
        elif a.view == "outcomes":
            keep([o for o in sb.outcomes if o.delivery_id in dids and (sup or o.snapshot != "superseded")])
        elif a.view == "secondaries":
            keep([s for s in sb.secondaries if s.delivery_id in dids and (sup or s.snapshot != "superseded")])
        elif a.view == "limits":
            keep([x for x in sb.limits if (a.scope_id is None or x.scope_id == a.scope_id) and (a.ad_id is None or x.ad_id == a.ad_id)])
        elif a.view == "segments":
            keep([g for g in sb.segments if g.delivery_id in dids])
        elif a.view == "comparison":
            if not a.comparison_id:
                raise ToolError("MISSING_FILTER", "view=comparison needs comparison_id")
            arm_rows = [r for r in sb.ab_rows if r.comparison_id == a.comparison_id]
            if not arm_rows:
                raise ToolError("UNKNOWN_ID", f"{a.comparison_id} is not a visible comparison of this case")
            keep(arm_rows)
            adids = {r.delivery_id for r in arm_rows}
            arm_dels = [d for d in sb.deliveries if d.delivery_id in adids]
            keep(arm_dels)
            keep([o for o in sb.outcomes if o.delivery_id in adids and (sup or o.snapshot != "superseded")])
            keep([s for s in sb.secondaries if s.delivery_id in adids and (sup or s.snapshot != "superseded")])
            keep([g for g in sb.segments if g.delivery_id in adids])
            scopes = {s.scope_id: s for s in sb.scopes}
            diag = []
            for arm in sorted({r.arm_id for r in arm_rows}):
                dl = [d for d in arm_dels if d.delivery_id in {r.delivery_id for r in arm_rows if r.arm_id == arm}]
                diag.append({"arm_id": arm, "delivery_ids": [d.delivery_id for d in dl],
                             "scopes": sorted({d.scope_id for d in dl}),
                             "scope_eligible": {d.scope_id: getattr(scopes.get(d.scope_id), "eligible", None) for d in dl},
                             "scope_language": {d.scope_id: getattr(scopes.get(d.scope_id), "language", None) for d in dl},
                             "ads": sorted({d.ad_id for d in dl}),
                             "impressions": sum(d.impressions for d in dl), "spend_usd": sum((d.spend_usd for d in dl), Decimal(0))})
            out["diagnostics"] = diag
            out["arm_values"] = self.st.arm_metrics.get(a.comparison_id, {})
        elif a.view == "creative":
            if not a.ad_id:
                raise ToolError("MISSING_FILTER", "view=creative needs ad_id")
            ad = next((x for x in sb.ads if x.ad_id == a.ad_id), None)
            if ad is None:
                raise ToolError("UNKNOWN_ID", f"{a.ad_id} is not an ad of this case")
            keep([ad])
            try:
                out["media"] = self.st.media.assets(ad) if self.st.media else [m.model_dump() for m in ad.media]
            except Exception as e:  # noqa: BLE001
                out["media_error"] = str(e)
        elif a.view == "peers":
            peers = [x for x in sb.ads if x.is_peer]
            keep(peers)
            pd = [d for d in sb.deliveries if d.is_peer]
            keep(pd)
            pids = {d.delivery_id for d in pd}
            keep([o for o in sb.outcomes if o.delivery_id in pids])
            keep([s for s in sb.secondaries if s.delivery_id in pids])
            keep([s for s in sb.scopes if s.is_peer])
        elif a.view == "scopes":
            keep(sb.scopes)
        elif a.view == "brief":
            ids.append(sb.brief.campaign_id)
            rows.append(sb.brief)
        page_size = 60
        total = len(rows)
        rows = rows[a.page * page_size:(a.page + 1) * page_size]
        out["rows"] = rows
        if total > (a.page + 1) * page_size:
            out["continuation"] = {"page": a.page + 1, "remaining_rows": total - (a.page + 1) * page_size}
        self.st.ledger.surface(ids, by=call_id)
        return out

    # ------------------------------------------------------------------ inspect_media
    def _t_inspect_media(self, a, call_id):
        sb, media = self.st.sb, self.st.media
        ad = next((x for x in sb.ads if x.ad_id == a.ad_id), None)
        if ad is None:
            raise ToolError("UNKNOWN_ID", f"{a.ad_id} is not an ad of this case")
        if not ad.media:
            raise ToolError("MEDIA_UNAVAILABLE", f"{a.ad_id} has no media (text only)")
        cap = self.st.settings.agent.max_images_per_case
        if self.st.images_used >= cap:
            raise ToolError("IMAGE_BUDGET", f"image budget of {cap} per case is used up")
        panel = a.panel if a.panel is not None else 0
        ref = next((m for m in ad.media if m.panel == panel), None)
        if ref is None:
            raise ToolError("UNKNOWN_PANEL", f"panel {panel} does not exist; panels: {[m.panel for m in ad.media]}")
        imgs: list[ImagePart] = []
        frames_meta: list[dict] = []
        window = None
        fallback = ""
        if a.delivery_id:
            d = next((x for x in sb.deliveries if x.delivery_id == a.delivery_id), None)
            if d is None or d.ad_id != a.ad_id:
                own = sorted(x.delivery_id for x in sb.deliveries if x.ad_id == a.ad_id)
                raise ToolError("DELIVERY_MISMATCH", f"{a.delivery_id} is not a delivery of {a.ad_id}; deliveries of "
                                f"{a.ad_id}: {own or 'none'} (or omit delivery_id)")
            segs = [g for g in sb.segments if g.delivery_id == a.delivery_id]
            if segs:
                window = _union([(g.start_ms, g.end_ms) for g in segs])  # gaps between segments did not play
            self.st.ledger.surface([a.delivery_id] + [g.segment_report_id for g in segs], by=call_id)
        if ref.kind == "image":
            crop = tuple(a.crop_box) if (a.mode == "crop" and a.crop_box) else None
            jpg = media.image(ref.path, long_edge=1024, crop=crop)
            imgs.append(ImagePart(data_b64=base64.b64encode(jpg).decode(), label=f"{a.ad_id} panel {panel} image {ref.path}" + (f" crop {crop}" if crop else "")))
            frames_meta.append({"kind": "image", "path": ref.path, "crop": crop})
        else:
            if a.mode == "times" and a.times_ms:
                for t in a.times_ms[:6]:
                    fr = media.frame_at(ref.path, int(t), long_edge=768)
                    frames_meta.append({"requested_ms": t, "displayed_from_ms": fr["pts_ms"], "displayed_to_ms": fr["next_pts_ms"]})
                    imgs.append(ImagePart(data_b64=base64.b64encode(fr["jpeg"]).decode(),
                                          label=f"{a.ad_id} frame requested {t} ms, displayed {fr['pts_ms']}-{fr['next_pts_ms']} ms"))
            elif a.mode == "crop" and a.times_ms and a.crop_box:
                fr = media.frame_at(ref.path, int(a.times_ms[0]), long_edge=1024, crop=tuple(a.crop_box))
                frames_meta.append({"requested_ms": a.times_ms[0], "displayed_from_ms": fr["pts_ms"], "displayed_to_ms": fr["next_pts_ms"], "crop": a.crop_box})
                imgs.append(ImagePart(data_b64=base64.b64encode(fr["jpeg"]).decode(), label=f"{a.ad_id} crop {a.crop_box} of frame displayed {fr['pts_ms']}-{fr['next_pts_ms']} ms"))
            else:
                win = window if a.mode == "played_window" else None
                if a.mode == "played_window" and not window:
                    # B0 traces: this error cost a second inspect_media turn in 27 of 28 cases. Answer with the
                    # whole-video overview instead, recorded as mode overview, and say so.
                    fallback = (f"no segment rows for {a.delivery_id}, so no played window: frames sampled over the "
                                "whole video (mode overview) and marked outside the played window")
                    a = a.model_copy(update={"mode": "overview"})
                frs = media.sample(ref.path, win, 8)
                for fr in frs:
                    frames_meta.append({"displayed_from_ms": fr["pts_ms"], "displayed_to_ms": fr["next_pts_ms"]})
                sheet = media.contact_sheet(frs)
                imgs.append(ImagePart(data_b64=base64.b64encode(sheet).decode(),
                                      label=f"{a.ad_id} contact sheet of {len(frs)} frames" + (f" inside played window {window}" if win else " over the whole video")
                                      + (" (not evidence of what played)" if fallback else "")
                                      + " (labels mm:ss.mmm from the start of the original video)"))
        if a.delivery_id:  # frames of a delivery request say whether they lie in what played
            for f in frames_meta:
                if "displayed_from_ms" in f:
                    f["in_played_window"] = bool(window) and any(
                        f["displayed_from_ms"] < b and f["displayed_to_ms"] > a0 for a0, b in window)
        self.st.images_used += len(imgs)
        obs = {"ad_id": a.ad_id, "path": ref.path, "panel": panel, "delivery_id": a.delivery_id, "window_ms": window,
               "mode": a.mode, "frames": frames_meta, "question": a.question, "call_id": call_id}
        mid = self.st.ledger.add_observation(obs)
        self.st.ledger.surface([a.ad_id], by=call_id)
        return {"ok": True, "observation_id": mid, "frames": frames_meta, "played_window_ms": window,
                "note": (fallback + ". " if fallback else "") + "The images follow in the next message. Describe only what is visible."}, imgs

    # ------------------------------------------------------------------ calc
    def _t_calc(self, a, call_id):
        from ..calc import metrics as M  # Track A
        op = a.operation
        o = {k: self._operand(v) for k, v in a.operands.items() if not (op == "sum" and k == "values")}
        req = self.st.sb.request
        if op == "cell_metrics":
            if a.cell is None:
                raise ToolError("MISSING_OPERAND", "cell_metrics needs cell")
            m = M.cell_metrics(self.st.sb, a.cell.scope_id, a.cell.ad_id, self.st.unit_values.get((a.cell.scope_id, a.cell.ad_id)))
            return {"ok": True, "values": self._ledger_metrics(m)}
        if op == "pooled_metrics":
            if not a.delivery_ids:
                raise ToolError("MISSING_OPERAND", "pooled_metrics needs delivery_ids")
            m = M.pooled_metrics(self.st.sb, a.delivery_ids)
            self.st.ledger.surface(a.delivery_ids, by=call_id)
            return {"ok": True, "values": self._ledger_metrics(m)}
        need = {"rate": ["numerator", "denominator"], "ratio": ["a", "b"], "per_100": ["count", "spend"],
                "net_value": ["outcomes", "unit_value", "spend"], "projection_floor": ["price", "hist_spend", "hist_outcomes"],
                "stress_test": ["numerator", "denominator", "k"], "wilson_interval": ["k", "n"], "difference": ["a", "b"],
                "sum": ["values"], "bounded_audit": ["known", "unresolved", "denominator"]}[op]
        miss = [n for n in need if n not in o and n not in a.operands]
        if miss:
            raise ToolError("MISSING_OPERAND", f"{op} needs operands {need}; missing {miss}")
        lab = a.label or op
        if op == "rate":
            if o["denominator"] == 0:
                dv = _dv("rate", lab, "percent", None, "unavailable", o, note="zero denominator")
            else:
                dv = _dv("rate", lab, "percent", 100 * o["numerator"] / o["denominator"], operands=o)
        elif op == "ratio":
            dv = _dv("ratio", lab, "ratio", None if o["b"] == 0 else o["a"] / o["b"], "confirmed" if o["b"] else "unavailable", o)
        elif op == "per_100":
            dv = _dv("per_100", lab, "ratio", None if o["spend"] == 0 else 100 * o["count"] / o["spend"], operands=o)
        elif op == "net_value":
            inc = o.get("incentive", Fraction(0))
            dv = _dv("net_value", lab, "USD", o["outcomes"] * (o["unit_value"] - inc) - o["spend"], operands=o)
        elif op == "projection_floor":
            val = Fraction(math.floor(o["price"] / o["hist_spend"] * o["hist_outcomes"])) if o["hist_spend"] else None
            dv = _dv("projection_floor", lab, "count", val, "projected", o)
        elif op == "stress_test":
            num, den, k = o["numerator"] + o["k"], o["denominator"], o["k"]
            rate = 100 * num / den if den else None
            dv = _dv("stress_test", lab, "percent", rate, "projected", o)
            lim = _frac(req.secondary_limit_pct)
            ok = None if rate is None else (rate <= lim if req.secondary_operator == "<=" else rate >= lim)
            largest = None
            if den and req.secondary_operator == "<=":
                largest = math.floor(lim * den / 100)
            dv.note = f"meets {req.secondary_operator} {req.secondary_limit_pct}%: {ok}; largest tolerable count for this denominator: {largest}"
        elif op == "wilson_interval":
            from ..calc import stats
            lo, hi = stats.wilson_interval(int(o["k"]), int(o["n"]))
            v1 = self.st.ledger.add_value(_dv("wilson_low", f"{lab} low", "percent", _frac(round(lo * 100, 6)), "projected", o))
            v2 = self.st.ledger.add_value(_dv("wilson_high", f"{lab} high", "percent", _frac(round(hi * 100, 6)), "projected", o))
            return {"ok": True, "values": [self._show(v1), self._show(v2)]}
        elif op == "difference":
            dv = _dv("difference", lab, "ratio", o["a"] - o["b"], operands=o)
        elif op == "sum":
            vals = [self._operand(x.strip()) for x in str(a.operands["values"]).split(",") if x.strip()]
            dv = _dv("sum", lab, "ratio", sum(vals, Fraction(0)), operands={"values": str(a.operands["values"])})
        elif op == "bounded_audit":
            from ..calc import stats
            res = stats.bounded_audit(int(o["known"]), int(o["unresolved"]), int(o.get("max_added", 1)), int(o["denominator"]),
                                      req.secondary_operator, req.secondary_limit_pct)
            ids = []
            for key in ("best_case_pct", "worst_case_pct"):
                ids.append(self._show(self.st.ledger.add_value(_dv("bounded_audit", f"{lab} {key}", "percent", _frac(res[key]), "projected", o))))
            return {"ok": True, "values": ids, "result": res}
        else:
            raise ToolError("UNKNOWN_OPERATION", op)
        if dv.status == "confirmed" and (a.projected or self._projected_operand(a.operands)):
            dv.status = "projected"  # a value computed from a forecast is a forecast
        vid = self.st.ledger.add_value(dv)
        return {"ok": True, "value": self._show(vid)}

    def _operand(self, v) -> Fraction:
        if isinstance(v, str) and v.strip().upper().startswith("D") and v.strip()[1:].isdigit():
            dv = self.st.ledger.value(v.strip().upper())
            if dv is None or dv.exact is None:
                raise ToolError("BAD_OPERAND", f"{v} has no value")
            return Fraction(dv.exact[0], dv.exact[1])
        try:
            return _frac(v)
        except Exception:
            raise ToolError("BAD_OPERAND", f"operand {v!r} is not a number or a D id")

    def _projected_operand(self, operands: dict) -> bool:
        """True when an operand names a D id whose status is projected."""
        for v in operands.values():
            for x in (str(v).split(",") if isinstance(v, str) else []):
                x = x.strip().upper()
                if x.startswith("D") and x[1:].isdigit():
                    dv = self.st.ledger.value(x)
                    if dv is not None and dv.status == "projected":
                        return True
        return False

    def _show(self, vid: str) -> dict:
        v = self.st.ledger.value(vid)
        return {"value_id": vid, "name": v.name, "value": v.display, "unit": v.unit, "status": v.status, "note": v.note}

    def _ledger_metrics(self, m: CellMetrics) -> dict:
        out = {}
        for key, v in (("qualifying_outcomes", m.qualifying_outcomes), ("primary", m.primary), ("secondary", m.secondary.value)):
            vid = self.st.ledger.add_value(v)
            out[key] = self._show(vid)
        out["spend_usd"] = m.spend_usd
        out["secondary_meets_limit"] = m.secondary.meets_limit
        out["secondary_counts"] = f"{m.secondary.numerator}/{m.secondary.denominator}"
        return out

    # ------------------------------------------------------------------ obligations and judgments
    def _t_register_obligations(self, a, call_id):
        reg = self.st.register
        res = []
        if a.withdraw:
            res += reg.withdraw(a.withdraw, a.reason or "withdrawn by the agent")
        if a.add:
            res += reg.add(list(a.add))
        self._refresh_unit_values()
        audits = audit_results(self.st.register.binding(), self.st.sb.request)
        self.st.test_results.update(audits)
        out = {"ok": True, "results": [{"obligation_id": r.obligation_id, "type": r.body.type, "status": r.status, "reason": r.reason}
                                       for r in res]}
        if audits:
            out["bounded_audits"] = audits
        return out

    def _refresh_unit_values(self):
        """Binding UnitEconomics clauses feed the net-value metrics of the cells they cover.

        Same precedence as the solver (solver._unit_value): request fields first, else the latest
        effective clause covering the cell. cell_metrics subtracts only the request incentive, so the
        clause incentive is netted into the unit value it receives.

        Runs after every register change. When a clause is withdrawn or replaced, the cells it fed are
        recomputed; a cell no longer covered by any clause returns to its base (no unit value) metrics,
        so a stale net value never stays in the metrics the solver and the verifier read."""
        from ..calc import metrics as M
        from ..solver import _unit_value
        sb = self.st.sb
        rq = sb.request
        if rq.outcome_value_usd is not None:
            return  # the request value wins over every clause; the base metrics already carry it
        binding = self.st.register.binding()
        rq_inc = _frac(rq.incentive_cost_usd) if rq.incentive_cost_usd is not None else Fraction(0)
        for c in list(self.st.metrics):
            value, inc = _unit_value(sb, binding, CellRef(scope_id=c[0], ad_id=c[1]))
            uv = None if value is None else value - inc + rq_inc
            if self.st.unit_values.get(c) != uv:
                if uv is None:
                    self.st.unit_values.pop(c, None)
                else:
                    self.st.unit_values[c] = uv
                self.st.metrics[c] = with_value_ids(self.st.ledger, M.cell_metrics(sb, c[0], c[1], uv))

    def _t_record_judgments(self, a, call_id):
        out = []
        for j in a.judgments:
            if j.kind == "creative_compliance" and not j.evidence_refs:
                out.append({"subject": j.subject, "status": "rejected", "reason": "creative_compliance needs evidence refs (an M id from inspect_media or a copy source id)"})
                continue
            obligations = {r.obligation_id for r in self.st.register.all()}
            bad = [r for r in j.evidence_refs if not (
                self.st.ledger.has(r) if (r[:1] in "MDJ" and r[1:].isdigit()) else
                r in obligations if (r[:1] == "O" and r[1:].isdigit()) else r in self.st.ledger.surfaced())]
            if bad:
                out.append({"subject": j.subject, "status": "rejected", "reason": f"evidence refs not surfaced or unknown "
                            f"(M/D/J ids must exist in the ledger, O ids must be registered): {bad}"})
                continue
            jid = self.st.ledger.add_judgment(j)
            out.append({"subject": j.subject, "judgment_id": jid, "status": "recorded"})
        return {"ok": True, "results": out}

    # ------------------------------------------------------------------ solver and tests
    def _t_solve_allocation(self, a, call_id):
        from .. import solver
        budget = a.budget_usd if a.budget_usd is not None else self.st.sb.request.budget_usd
        cand = None if a.candidate_cells is None else list(a.candidate_cells)
        mets = {CellRef(scope_id=k[0], ad_id=k[1]): v for k, v in self.st.metrics.items()}
        res = solver.solve(self.st.sb, mets, self.st.register.binding(), a.objective, Decimal(str(budget)),
                           priority=list(a.priority), candidates=cand, judgments=self.st.ledger.judgments())
        return {"ok": True, **res}

    def _t_plan_test(self, a, call_id):
        from ..calc import testplan
        ro = next((r for r in self.st.register.all() if r.obligation_id == a.test_terms_id), None)
        if ro is None or not isinstance(ro.body, TestTerms):
            raise ToolError("UNKNOWN_ID", f"{a.test_terms_id} is not a registered TestTerms obligation")
        if ro.status not in ("binding", "context"):
            raise ToolError("NOT_USABLE", f"{a.test_terms_id} has status {ro.status}: {ro.reason}")
        rollout = a.rollout_total_usd
        if rollout is None:
            rollout = sum((x.allocation_usd for x in (self.st.last_draft.allocations if self.st.last_draft else [])), Decimal(0))
        res = testplan.plan_test(ro.body, self.st.sb.request.budget_usd, Decimal(str(rollout)))
        self.st.test_results[a.test_terms_id] = res
        return {"ok": True, "test_terms_id": a.test_terms_id, "rollout_total_usd": rollout, **res}

    # ------------------------------------------------------------------ submit
    def _t_submit_plan(self, a, call_id):
        from ..verify import verify
        draft: PlanDraft = a.plan
        self.st.last_draft = draft
        # recompute test feasibility on the final rollout for every referenced TestTerms
        from ..calc import testplan
        rollout = sum((x.allocation_usd for x in draft.allocations), Decimal(0))
        for c in draft.comparisons:
            if c.test_terms_id:
                ro = next((r for r in self.st.register.all() if r.obligation_id == c.test_terms_id), None)
                if ro is not None and isinstance(ro.body, TestTerms):
                    self.st.test_results[c.test_terms_id] = testplan.plan_test(ro.body, self.st.sb.request.budget_usd, rollout)
        for oid in [k for k in self.st.test_results if k.startswith("O") and k[1:].isdigit()
                    and k not in {r.obligation_id for r in self.st.register.binding()}
                    and "worst_case_pct" in self.st.test_results[k]]:
            del self.st.test_results[oid]  # a withdrawn audit no longer applies
        self.st.test_results.update(audit_results(self.st.register.binding(), self.st.sb.request))
        labels = self._label_severity()
        durations = self._video_durations()
        verdict: Verdict = verify(self.st.sb, draft, self.st.register, self.st.ledger, self.st.metrics, labels=labels,
                                  media_durations=durations)
        row = None
        if verdict.accepted:
            from ..assemble import AssemblyError, build_row
            try:
                row = build_row(self.st.sb, draft, self.st.metrics, self.st.ledger, self.st.register.binding(),
                                {**self.st.test_results, "arm_metrics": self.st.arm_metrics})
            except AssemblyError as e:
                from ..contracts.verdict import Violation
                row = None
                verdict = Verdict(accepted=False, violations=[Violation(code="OUTPUT_CONTRACT", severity="hard", path="plan",
                                                                        message=f"{e.code}: {e}")])
            if row is not None:
                v2: Verdict = verify(self.st.sb, draft, self.st.register, self.st.ledger, self.st.metrics, row=row,
                                     labels=labels, media_durations=durations)
                if not v2.accepted:
                    verdict = v2
        rec = {"dry_run": a.dry_run, "accepted": verdict.accepted, "verdict": verdict.model_dump(mode="json")}
        self.st.verdicts.append(rec)
        if verdict.accepted and not a.dry_run:
            self.st.accepted_draft = draft
            self.st.accepted_row = row
        status = ("accepted" if verdict.accepted else "rejected") + (" (dry run, not submitted)" if a.dry_run else "")
        return {"ok": True, "status": status,
                "violations": [_viol(v) for v in verdict.violations],
                "notices": [_viol(v) for v in verdict.notices],
                "advisories": [_viol(v) for v in verdict.advisories],
                "test_feasibility": {k: v for k, v in self.st.test_results.items()}}

    def _video_durations(self) -> dict[str, float]:
        """Ad id -> longest video duration (ms) of its media; unreadable files are left out."""
        media, out = self.st.media, {}
        if media is None:
            return out
        for ad in self.st.sb.ads:
            for m in ad.media:
                if m.kind != "video":
                    continue
                try:
                    d = media.probe(m.path).get("duration_ms")
                except Exception:  # noqa: BLE001  a missing file is reported by inspect_media, not here
                    continue
                if d is not None:
                    out[ad.ad_id] = max(out.get(ad.ad_id, 0.0), float(d))
        return out

    def _label_severity(self) -> str:
        """Internal ids in client text are hard violations until `max_label_rejections` rejected submissions
        carried them; then they are only reported, so they never use up the correction rounds of a case."""
        ag = getattr(getattr(self.st, "settings", None), "agent", None)
        mode = getattr(ag, "internal_labels", "reject")
        if mode != "reject":
            return "off" if mode == "off" else "advisory"
        strikes = sum(1 for r in self.st.verdicts
                      if any(v.get("code") == "PROSE_INTERNAL_LABEL" for v in r["verdict"].get("violations", [])))
        return "hard" if strikes < getattr(ag, "max_label_rejections", 2) else "advisory"


def _viol(v) -> dict:
    d = {"code": v.code, "path": v.path, "message": v.message}
    if v.expected is not None:
        d["expected"] = v.expected
    if v.observed is not None:
        d["observed"] = v.observed
    if v.evidence:
        d["evidence"] = v.evidence
    return d


def _union(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Sorted union of half-open intervals; touching intervals merge."""
    out: list[tuple[int, int]] = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


class ToolError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _short_validation(e: ValidationError) -> str:
    parts = []
    for err in e.errors()[:8]:
        loc = ".".join(str(x) for x in err["loc"])
        parts.append(f"{loc}: {err['msg']}")
    more = f" (+{len(e.errors()) - 8} more)" if len(e.errors()) > 8 else ""
    return "; ".join(parts) + more


def result_text(res: dict) -> str:
    return json.dumps(res, ensure_ascii=False, separators=(",", ":"), default=str)
