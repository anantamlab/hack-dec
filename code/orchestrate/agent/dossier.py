"""Deterministic case dossier: every visible row of the case, grouped by cell, with code-computed values.

Uses only Sandbox fields and CellMetrics, so it does not depend on gateway helper names.
Returns the text and the set of source ids it surfaced (the ledger records them as surfaced by "dossier").
"""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal

from ..contracts.metrics import CellMetrics, DerivedValue
from ..contracts.sandbox import Sandbox
from ..gateway import is_operational_export


def _money(x) -> str:
    if x is None:
        return "none"
    d = Decimal(str(x))
    return f"${d:,.2f}".replace(".00", "") if d == d.to_integral_value() else f"${d:,.2f}"


def _num(x) -> str:
    if x is None:
        return "null"
    if isinstance(x, float) and x.is_integer():
        return str(int(x))
    return str(x)


def _dv(v: DerivedValue | None) -> str:
    if v is None:
        return "n/a"
    unit = {"USD": " USD", "percent": "%", "count": ""}.get(v.unit, f" {v.unit}")
    val = "null" if v.display is None else f"{_num(v.display)}{unit}"
    extra = f", settles_on {v.settles_on}" if v.settles_on else ""
    note = f", note: {v.note}" if v.note else ""
    return f"{v.value_id or '?'} {v.name}={val} [{v.status}{extra}{note}]"


def _q(text: str | None) -> str:
    return "null" if text is None else '"' + " ".join(text.split()) + '"'


SCOPE_DIMENSIONS = ("country", "region", "audience", "platform", "channel", "device", "os", "language", "age_band")


def differing_dimensions(scopes) -> dict[str, dict[str, str]]:
    """Delivery dimensions whose values differ between the given scopes: {dimension: {scope_id: value}}."""
    out: dict[str, dict[str, str]] = {}
    for k in SCOPE_DIMENSIONS:
        vals = {s.scope_id: getattr(s, k) for s in scopes}
        if len(set(vals.values())) > 1:
            out[k] = {sid: ("none" if v is None else v) for sid, v in vals.items()}
    return out


def build_dossier(sb: Sandbox, metrics: dict[tuple[str, str], CellMetrics],
                  legality: dict[tuple[str, str], str] | None = None,
                  media_info: dict[str, list[dict]] | None = None,
                  arm_metrics: dict[str, dict[str, CellMetrics]] | None = None) -> tuple[str, set[str]]:
    r = sb.request
    surfaced: set[str] = {r.case_id, sb.brief.campaign_id}
    out: list[str] = []
    w = out.append

    w(f"# CASE {r.case_id}  (as_of {r.as_of}, decision_deadline {r.decision_deadline or 'none'})")
    w(f"## Request fields [source_id {r.case_id}]")
    w(f"campaign_id {r.campaign_id} | budget_usd {_money(r.budget_usd)} | objective {r.objective} | "
      f"success_event {r.success_event} | secondary {r.secondary_metric} {r.secondary_operator} {_num(float(r.secondary_limit_pct))}% | "
      f"outcome_value_usd {_money(r.outcome_value_usd)} | incentive_cost_usd {_money(r.incentive_cost_usd)}")
    w("## Request sentences (coverage units)")
    for i, s in enumerate(r.sentences or [r.question], 1):
        w(f"Q{i}: {s}")
    w(f"## Brief [source_id {sb.brief.campaign_id}]")
    w(sb.brief.text.strip())

    client_scopes = [s for s in sb.scopes if not s.is_peer]
    w("## Client scopes of this case")
    for s in sorted(client_scopes, key=lambda s: s.scope_id):
        surfaced.add(s.scope_id)
        cap = "no cap recorded (no ceiling)" if s.max_spend_usd is None else _money(s.max_spend_usd)
        w(f"{s.scope_id} | {s.country}/{s.region} | audience {_q(s.audience)} | {s.platform}/{s.channel} | "
          f"{s.device}/{s.os} | lang {s.language} | age {s.age_band} | eligible {'YES' if s.eligible else 'NO'} | scope cap {cap}")
    differ = differing_dimensions(client_scopes)
    if differ:
        w("Delivery dimensions that differ between these scopes: " + "; ".join(
            f"{k} (" + ", ".join(f"{sid} {v}" for sid, v in sorted(vals.items())) + ")" for k, vals in differ.items()))

    ads = {a.ad_id: a for a in sb.ads}
    deliv_by_cell: dict[tuple[str, str], list] = defaultdict(list)
    for d in sb.deliveries:
        deliv_by_cell[(d.scope_id, d.ad_id)].append(d)
    outs_by_del: dict[str, list] = defaultdict(list)
    for o in sb.outcomes:
        outs_by_del[o.delivery_id].append(o)
    secs_by_del: dict[str, list] = defaultdict(list)
    for s in sb.secondaries:
        secs_by_del[s.delivery_id].append(s)
    lims_by_cell: dict[tuple[str, str], list] = defaultdict(list)
    for lim in sb.limits:
        lims_by_cell[(lim.scope_id, lim.ad_id)].append(lim)
    segs_by_del: dict[str, list] = defaultdict(list)
    for g in sb.segments:
        segs_by_del[g.delivery_id].append(g)
    peer_scope_ids = {s.scope_id for s in sb.scopes if s.is_peer}

    w("## Cells (scope x ad) with visible rows and code-computed values")
    client_cells = sorted(k for k in deliv_by_cell if k[0] not in peer_scope_ids)
    for cell in client_cells:
        sid, aid = cell
        surfaced.update(cell)
        m = metrics.get(cell)
        dims = ", ".join(str(vals[sid]) for vals in differ.values() if sid in vals)
        w(f"### {sid} x {aid}" + (f" ({dims})" if dims else ""))
        for d in sorted(deliv_by_cell[cell], key=lambda d: (d.delivery_date, d.delivery_id)):
            surfaced.add(d.delivery_id)
            vs = f" video_starts {d.video_starts}" if d.video_starts is not None else ""
            w(f"- {d.delivery_id} on {d.delivery_date}: spend {_money(d.spend_usd)}, impressions {d.impressions}, "
              f"clicks {d.clicks}, interactions {d.interactions}{vs}")
            for o in sorted(outs_by_del[d.delivery_id], key=lambda o: (o.event, o.reported_on)):
                surfaced.add(o.report_id)
                cnt = "PENDING (null)" if o.count is None else str(o.count)
                st = f" settles_on {o.settles_on}" if o.settles_on else ""
                df = f" definition {_q(o.measurement_definition)}" if o.measurement_definition else ""
                role = o.snapshot
                if role == "superseded" and is_operational_export(o.measurement_definition):
                    role = "superseded: operational export, not a settled count"
                w(f"  - {o.report_id} [{role}] {o.stage} {o.event} = {cnt} reported {o.reported_on}{st}{df}")
            for s in sorted(secs_by_del[d.delivery_id], key=lambda s: (s.metric, s.reported_on)):
                surfaced.add(s.report_id)
                val = "PENDING (null)" if s.numerator is None else f"{s.numerator}/{s.denominator}"
                st = f" settles_on {s.settles_on}" if s.settles_on else ""
                w(f"  - {s.report_id} [{s.snapshot}] secondary {s.metric} = {val} window {s.window_days}d reported {s.reported_on}{st}")
            for g in sorted(segs_by_del[d.delivery_id], key=lambda g: g.start_ms):
                surfaced.add(g.segment_report_id)
                w(f"  - {g.segment_report_id} video segment {g.start_ms}-{g.end_ms} ms ({_mmss(g.start_ms)}-{_mmss(g.end_ms)}): "
                  f"playbacks {g.playbacks_at_start}->{g.playbacks_at_end}, cta_clicks {g.cta_clicks}, reported {g.reported_on}")
        for lim in sorted(lims_by_cell.get(cell, []), key=lambda x: (x.effective_on, x.limit_id)):
            surfaced.add(lim.limit_id)
            rc = f", remaining_capacity {lim.remaining_capacity}" if lim.remaining_capacity is not None else ""
            w(f"- LIMIT {lim.limit_id} [{lim.limit_class}] max {_money(lim.max_spend_usd)}{rc}, effective {lim.effective_on}, "
              f"reported {lim.reported_on}, reason {_q(lim.reason)}")
        if m is not None:
            w(f"- VALUES spend {_money(m.spend_usd)}; {_dv(m.qualifying_outcomes)}; {_dv(m.primary)}; {_dv(m.secondary.value)}"
              f" ({_num(m.secondary.numerator)}/{_num(m.secondary.denominator)}) vs {m.secondary.operator} {_num(float(m.secondary.limit))}%"
              f" -> meets_limit {m.secondary.meets_limit}")
        if legality and cell in legality:
            w(f"- STRUCTURAL CHECK (code, before text clauses): {legality[cell]}")

    if sb.ab_rows:
        w("## Completed comparisons visible at the cutoff (each needs an inventory disposition)")
        by_cmp: dict[str, list] = defaultdict(list)
        for row in sb.ab_rows:
            by_cmp[row.comparison_id].append(row)
        for cid in sorted(by_cmp):
            surfaced.add(cid)
            w(f"### {cid}")
            for row in sorted(by_cmp[cid], key=lambda x: (x.arm_id, x.delivery_id)):
                d = next((d for d in sb.deliveries if d.delivery_id == row.delivery_id), None)
                where = f" ({d.scope_id} x {d.ad_id})" if d else ""
                w(f"- {row.arm_id} delivery {row.delivery_id}{where}, reported {row.reported_on}")
                w(f"  assignment: {_q(row.assignment_method)}")
                w(f"  changed: {_q(row.changed_element)}")
                w(f"  held fixed: {_q(row.held_fixed)}")
            for arm_id, am in sorted((arm_metrics or {}).get(cid, {}).items()):
                w(f"- ARM VALUES {arm_id}: spend {_money(am.spend_usd)}; {_dv(am.qualifying_outcomes)}; {_dv(am.primary)}; "
                  f"{_dv(am.secondary.value)} ({_num(am.secondary.numerator)}/{_num(am.secondary.denominator)}) -> meets_limit {am.secondary.meets_limit}")

    w("## Creatives")
    for a in sorted((a for a in sb.ads if not a.is_peer), key=lambda a: a.ad_id):
        surfaced.add(a.ad_id)
        w(f"### {a.ad_id} ({a.brand})")
        w(f"copy: {_q(a.ad_copy)}")
        w(f"cta: {_q(a.cta)}")
        for mi in (media_info or {}).get(a.ad_id, []) or [{"path": m.path, "kind": m.kind, "panel": m.panel} for m in a.media]:
            dur = f", {mi['duration_ms']} ms" if mi.get("duration_ms") else ""
            w(f"media panel {mi.get('panel', 0)}: {mi.get('kind')} {mi.get('path')}{dur}")
        if not a.media:
            w("media: none (text only)")

    peers = [a for a in sb.ads if a.is_peer]
    if peers:
        w("## Peer ads (never fundable; ideas always allowed; benchmark only when comparable)")
        for a in sorted(peers, key=lambda a: a.ad_id):
            surfaced.add(a.ad_id)
            w(f"### {a.ad_id} ({a.brand}) copy {_q(a.ad_copy)} cta {_q(a.cta)} media {[m.path for m in a.media]}")
            for (sid, aid), dl in sorted(deliv_by_cell.items()):
                if aid != a.ad_id:
                    continue
                sc = next((s for s in sb.scopes if s.scope_id == sid), None)
                surfaced.add(sid)
                if sc:
                    w(f"- peer scope {sid}: {sc.country}/{sc.region} audience {_q(sc.audience)} {sc.platform}/{sc.channel} lang {sc.language}")
                for d in dl:
                    surfaced.add(d.delivery_id)
                    w(f"- {d.delivery_id} on {d.delivery_date}: spend {_money(d.spend_usd)}, impressions {d.impressions}, clicks {d.clicks}")
                    for o in outs_by_del[d.delivery_id]:
                        surfaced.add(o.report_id)
                        w(f"  - {o.report_id} [{o.snapshot}] {o.stage} {o.event} = {_num(o.count)} reported {o.reported_on} definition {_q(o.measurement_definition)}")
                    for s in secs_by_del[d.delivery_id]:
                        surfaced.add(s.report_id)
                        w(f"  - {s.report_id} [{s.snapshot}] {s.metric} = {_num(s.numerator)}/{_num(s.denominator)} window {s.window_days}d")
    return "\n".join(out), surfaced


def _mmss(ms: int) -> str:
    s, rem = divmod(int(ms), 1000)
    return f"{s // 60:02d}:{s % 60:02d}.{rem:03d}"
