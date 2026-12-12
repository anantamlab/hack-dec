"""Track D test fixtures: a minimal read-only dataset loader, exact cell metrics, a ledger stub,
and the conversion of the 37 worked plans of `dataset/sample_output.csv` to `PlanDraft`.

Independent of Track A on purpose (plain sqlite3). Rules follow CONTRACTS.md section 4:
rows with reported_on > as_of are dropped; the current snapshot is the latest reported_on;
limit classes by effective_on against as_of.
"""
from __future__ import annotations

import csv
import json
import re
import sqlite3
from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

from orchestrate.contracts.metrics import CellMetrics, DerivedValue, SecondaryCheck
from orchestrate.contracts.obligations import Judgment
from orchestrate.contracts.plan import (
    AllocationItem, ComparisonItem, CoverageItem, CreativeRecommendation, EvidenceRef,
    InventoryDisposition, PlanDraft, ReportedCell,
)
from orchestrate.contracts.sandbox import (
    ABArmRow, Ad, Brief, Delivery, LimitRow, MediaRef, OutcomeRow, RequestRow, Sandbox, Scope,
    SecondaryRow, SegmentRow,
)

ROOT = Path(__file__).resolve().parents[2] / "dataset"


def _con(name: str) -> sqlite3.Connection:
    c = sqlite3.connect(f"file:{(ROOT / name).as_posix()}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    return c


@lru_cache(maxsize=1)
def _tables() -> dict[str, list[dict]]:
    out = {}
    for f, t in [("ads.sqlite", "ads"), ("case_scopes.sqlite", "case_scopes"),
                 ("delivery_report.sqlite", "delivery_report"), ("outcome_reports.sqlite", "outcome_reports"),
                 ("secondary_reports.sqlite", "secondary_reports"), ("ad_limits.sqlite", "ad_limits"),
                 ("ab_tests.sqlite", "ab_tests"), ("video_segment_metrics.sqlite", "video_segment_metrics")]:
        out[t] = [dict(r) for r in _con(f).execute(f"select * from {t}")]
    return out


def split_sentences(q: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z\"“‘(])", q.strip())
    return [p for p in parts if p]


def _d(s) -> date | None:
    return date.fromisoformat(s) if s else None


def _dec(x) -> Decimal | None:
    if x is None or x == "":
        return None
    return Decimal(str(x)).normalize() if Decimal(str(x)) != 0 else Decimal(0)


def load_requests(name: str = "sample_marketing_requests.csv") -> list[RequestRow]:
    rows = []
    with open(ROOT / name, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            rows.append(RequestRow(
                case_id=r["case_id"], campaign_id=r["campaign_id"], question=r["question"],
                as_of=_d(r["as_of"]), decision_deadline=_d(r["decision_deadline"]),
                budget_usd=_dec(r["budget_usd"]), objective=r["objective"], success_event=r["success_event"],
                outcome_value_usd=_dec(r["outcome_value_usd"]), incentive_cost_usd=_dec(r["incentive_cost_usd"]),
                secondary_metric=r["secondary_metric"], secondary_operator=r["secondary_operator"],
                secondary_limit_pct=_dec(r["secondary_limit_pct"]), sentences=split_sentences(r["question"])))
    return rows


@lru_cache(maxsize=64)
def _brief(campaign_id: str) -> Brief:
    for p in sorted((ROOT / "campaign_briefs").glob("*.md")):
        text = p.read_text(encoding="utf-8")
        if f"`{campaign_id}`" in text:
            return Brief(campaign_id=campaign_id, brand=p.stem, path=f"campaign_briefs/{p.name}", text=text,
                         total_budget_usd=None, testing_allowance_usd=None)
    raise KeyError(campaign_id)


def _snapshots(rows: list[dict], key) -> dict[str, str]:
    latest: dict = {}
    for r in rows:
        k = key(r)
        latest[k] = max(latest.get(k, ""), r["reported_on"])
    return {r["report_id"]: ("current" if r["reported_on"] == latest[key(r)] else "superseded") for r in rows}


def build_sandbox(req: RequestRow) -> Sandbox:
    t = _tables()
    asof = req.as_of.isoformat()
    client_scopes = [s for s in t["case_scopes"] if s["case_id"] == req.case_id]
    cs_ids = {s["scope_id"] for s in client_scopes}
    ads_by_id = {a["ad_id"]: a for a in t["ads"]}
    dels = [d for d in t["delivery_report"] if d["scope_id"] in cs_ids and d["delivery_date"] <= asof]
    peer_ads = [a for a in t["ads"] if a["campaign_id"] == req.campaign_id and a["ad_source"] == "peer"]
    peer_ids = {a["ad_id"] for a in peer_ads}
    peer_dels = [d for d in t["delivery_report"] if d["ad_id"] in peer_ids and d["delivery_date"] <= asof]
    all_dels = dels + peer_dels
    del_ids = {d["delivery_id"] for d in all_dels}
    scope_by_id = {s["scope_id"]: s for s in t["case_scopes"]}
    peer_scope_ids = {d["scope_id"] for d in peer_dels} - cs_ids
    client_ad_ids = sorted({d["ad_id"] for d in dels})

    scopes = [Scope(scope_id=s["scope_id"], case_id=s["case_id"], country=s["country"], region=s["region"],
                    audience=s["audience"], platform=s["platform"], channel=s["channel"], device=s["device"],
                    os=s["os"], language=s["language"], age_band=s["age_band"],
                    eligible=None if s["eligible"] is None else bool(s["eligible"]),
                    max_spend_usd=_dec(s["max_spend_usd"]), is_peer=s["case_id"] is None)
              for s in client_scopes + [scope_by_id[i] for i in sorted(peer_scope_ids)]]

    def ad(a):
        return Ad(ad_id=a["ad_id"], campaign_id=a["campaign_id"], ad_copy=a["ad_copy"], cta=a["cta"],
                  media=[MediaRef(path=a["media_path"], panel=0,
                                  kind="video" if a["media_path"].endswith(".mp4") else "image")]
                  if a["media_path"] else [],
                  ad_source=a["ad_source"], brand=a["brand"], is_peer=a["ad_source"] == "peer")

    ads = [ad(ads_by_id[i]) for i in client_ad_ids] + [ad(a) for a in peer_ads]
    deliveries = [Delivery(delivery_id=d["delivery_id"], scope_id=d["scope_id"], ad_id=d["ad_id"],
                           delivery_date=_d(d["delivery_date"]), impressions=d["impressions"], clicks=d["clicks"],
                           interactions=d["interactions"] or 0, video_starts=d["video_starts"],
                           spend_usd=_dec(d["spend_usd"]), is_peer=d["ad_id"] in peer_ids) for d in all_dels]
    orows = [r for r in t["outcome_reports"] if r["delivery_id"] in del_ids and r["reported_on"] <= asof]
    osnap = _snapshots(orows, lambda r: (r["delivery_id"], r["event"]))
    outcomes = [OutcomeRow(report_id=r["report_id"], delivery_id=r["delivery_id"], event=r["event"], stage=r["stage"],
                           count=r["count"], reported_on=_d(r["reported_on"]), settles_on=_d(r["settles_on"]),
                           measurement_definition=r["measurement_definition"], snapshot=osnap[r["report_id"]])
                for r in orows]
    srows = [r for r in t["secondary_reports"] if r["delivery_id"] in del_ids and r["reported_on"] <= asof]
    ssnap = _snapshots(srows, lambda r: (r["delivery_id"], r["metric"]))
    secondaries = [SecondaryRow(report_id=r["report_id"], delivery_id=r["delivery_id"], metric=r["metric"],
                                numerator=r["numerator"], denominator=r["denominator"], window_days=r["window_days"],
                                reported_on=_d(r["reported_on"]), settles_on=_d(r["settles_on"]),
                                snapshot=ssnap[r["report_id"]]) for r in srows]
    lrows = [r for r in t["ad_limits"] if r["scope_id"] in cs_ids and r["reported_on"] <= asof]
    best: dict = {}
    for r in lrows:
        if r["effective_on"] <= asof:
            k = (r["scope_id"], r["ad_id"])
            best[k] = max(best.get(k, ""), r["effective_on"])
    limits = []
    for r in lrows:
        if r["effective_on"] > asof:
            cls = "announced_not_effective"
        elif best[(r["scope_id"], r["ad_id"])] == r["effective_on"]:
            cls = "in_force"
        else:
            cls = "superseded"
        limits.append(LimitRow(limit_id=r["limit_id"], scope_id=r["scope_id"], ad_id=r["ad_id"],
                               max_spend_usd=_dec(r["max_spend_usd"]), remaining_capacity=r["remaining_capacity"],
                               effective_on=_d(r["effective_on"]), reported_on=_d(r["reported_on"]),
                               reason=r["reason"], limit_class=cls))
    client_del_ids = {d["delivery_id"] for d in dels}
    comp_ids = {r["comparison_id"] for r in t["ab_tests"] if r["delivery_id"] in client_del_ids and r["reported_on"] <= asof}
    ab_rows = [ABArmRow(comparison_id=r["comparison_id"], arm_id=r["arm_id"], delivery_id=r["delivery_id"],
                        assignment_method=r["assignment_method"], changed_element=r["changed_element"],
                        held_fixed=r["held_fixed"], reported_on=_d(r["reported_on"]))
               for r in t["ab_tests"] if r["comparison_id"] in comp_ids and r["reported_on"] <= asof]
    segments = [SegmentRow(segment_report_id=r["segment_report_id"], delivery_id=r["delivery_id"],
                           start_ms=r["segment_start_ms"], end_ms=r["segment_end_ms"],
                           playbacks_at_start=r["playbacks_at_start"], playbacks_at_end=r["playbacks_at_end"],
                           cta_clicks=r["cta_clicks"] or 0, reported_on=_d(r["reported_on"]))
                for r in t["video_segment_metrics"] if r["delivery_id"] in del_ids and r["reported_on"] <= asof]
    return Sandbox(request=req, brief=_brief(req.campaign_id), scopes=scopes, ads=ads, deliveries=deliveries,
                   outcomes=outcomes, secondaries=secondaries, limits=limits, ab_rows=ab_rows, segments=segments,
                   digest="test")


def future_row_ids(req: RequestRow) -> list[str]:
    """Dataset ids of outcome/secondary rows of this case reported after as_of (for CITATION_NOT_VISIBLE)."""
    t = _tables()
    asof = req.as_of.isoformat()
    cs = {s["scope_id"] for s in t["case_scopes"] if s["case_id"] == req.case_id}
    dids = {d["delivery_id"] for d in t["delivery_report"] if d["scope_id"] in cs}
    return [r["report_id"] for tb in ("outcome_reports", "secondary_reports") for r in t[tb]
            if r["delivery_id"] in dids and r["reported_on"] > asof]


# ---------- exact metrics ----------

def _disp(x: Fraction | None, unit: str):
    if x is None:
        return None
    if unit == "count":
        return int(x)
    return float((Decimal(x.numerator) / Decimal(x.denominator)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _dv(formula, name, unit, x: Fraction | None, status, sources, **ops) -> DerivedValue:
    return DerivedValue(formula=formula, name=name, unit=unit,
                        exact=None if x is None else (x.numerator, x.denominator),
                        display=_disp(x, unit), status=status, source_ids=sources, operands=ops)


def pooled(sb: Sandbox, delivery_ids: list[str], scope_id=None, ad_id=None) -> CellMetrics:
    req = sb.request
    dels = [d for d in sb.deliveries if d.delivery_id in delivery_ids]
    spend = sum((d.spend_usd for d in dels), Decimal(0))
    count, pend, miss, srcs = 0, False, False, []
    num = den = 0
    spend_, sp, sm, ssrc = 0, False, False, []
    for d in dels:
        o = [r for r in sb.outcomes if r.delivery_id == d.delivery_id and r.event == req.success_event
             and r.stage == "outcome" and r.snapshot == "current"]
        if not o:
            miss = True
        for r in o:
            srcs.append(r.report_id)
            if r.count is None:
                pend = True
            else:
                count += r.count
        s = [r for r in sb.secondaries if r.delivery_id == d.delivery_id and r.metric == req.secondary_metric
             and r.snapshot == "current"]
        if not s:
            sm = True
        for r in s:
            ssrc.append(r.report_id)
            if r.numerator is None:
                sp = True
            else:
                num += r.numerator
                den += r.denominator or 0
    qstatus = "unavailable" if not dels else "pending" if pend else "unavailable" if miss else "confirmed"
    q = _dv("count", "qualifying_outcomes", "count", Fraction(count) if qstatus == "confirmed" else None, qstatus, srcs)
    fspend = Fraction(spend)
    if req.objective == "cost_per_outcome":
        x = fspend / count if qstatus == "confirmed" and count else None
        st = qstatus if qstatus != "confirmed" else ("confirmed" if count else "unavailable")
        prim = _dv("cost_per_outcome", "cost_per_outcome", "USD", x, st, srcs)
    elif req.objective == "max_confirmed_outcomes":
        prim = _dv("count", "max_confirmed_outcomes", "count", Fraction(count) if qstatus == "confirmed" else None, qstatus, srcs)
    else:
        v = Fraction(req.outcome_value_usd or 0) - Fraction(req.incentive_cost_usd or 0)
        prim = _dv("net_value", "net_value", "USD", count * v - fspend if qstatus == "confirmed" else None, qstatus, srcs)
    sst = "unavailable" if not dels or (not ssrc) else "pending" if sp else "unavailable" if (sm or den == 0) else "confirmed"
    rate = Fraction(100 * num, den) if sst == "confirmed" else None
    meets = None
    if sst == "confirmed":
        lim = Fraction(req.secondary_limit_pct)
        meets = (100 * num <= lim * den) if req.secondary_operator == "<=" else (100 * num >= lim * den)
    sec = SecondaryCheck(value=_dv("secondary_rate", req.secondary_metric, "percent", rate, sst, ssrc),
                         numerator=num if sst == "confirmed" else None, denominator=den if sst == "confirmed" else None,
                         operator=req.secondary_operator, limit=req.secondary_limit_pct, meets_limit=meets)
    sc = next((s for s in sb.scopes if s.scope_id == scope_id), None)
    lim = next((l for l in sb.limits if l.scope_id == scope_id and l.ad_id == ad_id and l.limit_class == "in_force"), None)
    return CellMetrics(scope_id=scope_id, ad_id=ad_id, delivery_ids=[d.delivery_id for d in dels], spend_usd=spend,
                       qualifying_outcomes=q, primary=prim, secondary=sec,
                       eligible=sc.eligible if sc else None, scope_cap_usd=sc.max_spend_usd if sc else None,
                       in_force_limit_id=lim.limit_id if lim else None,
                       in_force_limit_usd=lim.max_spend_usd if lim else None,
                       remaining_capacity=lim.remaining_capacity if lim else None)


def all_metrics(sb: Sandbox) -> dict[tuple[str, str], CellMetrics]:
    cells = sorted({(d.scope_id, d.ad_id) for d in sb.deliveries if not d.is_peer})
    return {c: pooled(sb, [d.delivery_id for d in sb.deliveries if (d.scope_id, d.ad_id) == c], *c) for c in cells}


# ---------- ledger stub ----------

class StubLedger:
    def __init__(self, surfaced=(), values=None, judgments=()):
        self._s = set(surfaced)
        self._v = dict(values or {})
        self._j = list(judgments)
        for i, j in enumerate(self._j, 1):
            if not j.judgment_id:
                self._j[i - 1] = j.model_copy(update={"judgment_id": f"J{i}"})

    def surfaced(self) -> set[str]:
        return set(self._s)

    def value(self, value_id: str) -> DerivedValue:
        return self._v[value_id]

    def values(self) -> dict[str, DerivedValue]:
        return dict(self._v)

    def judgments(self) -> list[Judgment]:
        return list(self._j)

    def add_judgment(self, j: Judgment) -> str:
        jid = f"J{len(self._j) + 1}"
        self._j.append(j.model_copy(update={"judgment_id": jid}))
        return jid


def all_source_ids(sb: Sandbox) -> set[str]:
    ids = {sb.request.case_id, sb.request.campaign_id}
    ids |= {s.scope_id for s in sb.scopes} | {a.ad_id for a in sb.ads} | {d.delivery_id for d in sb.deliveries}
    ids |= {r.report_id for r in sb.outcomes} | {r.report_id for r in sb.secondaries}
    ids |= {l.limit_id for l in sb.limits} | {r.comparison_id for r in sb.ab_rows}
    ids |= {s.segment_report_id for s in sb.segments}
    return ids


def derived_values(sb: Sandbox, metrics) -> dict[str, DerivedValue]:
    """D values a model would compute with `calc`: cell metrics, comparison arms, per-delivery figures."""
    out: list[DerivedValue] = []
    for m in metrics.values():
        out += [m.primary, m.secondary.value, m.qualifying_outcomes]
    arms = defaultdict(list)
    for r in sb.ab_rows:
        arms[(r.comparison_id, r.arm_id)].append(r.delivery_id)
    for dids in list(arms.values()) + [[d.delivery_id] for d in sb.deliveries]:
        m = pooled(sb, dids)
        out += [m.primary, m.secondary.value, m.qualifying_outcomes,
                _dv("sum", "spend_usd", "USD", Fraction(m.spend_usd), "confirmed", [])]
    return {f"D{i}": v.model_copy(update={"value_id": f"D{i}"}) for i, v in enumerate(out, 1)}


# ---------- worked plans ----------

def worked_rows() -> dict[str, dict]:
    with open(ROOT / "sample_output.csv", encoding="utf-8", newline="") as f:
        return {r["case_id"]: r for r in csv.DictReader(f)}


def worked_plan(sb: Sandbox, row: dict) -> PlanDraft:
    allocs = json.loads(row["allocations_json"])
    funded = {(a["scope"]["scope_id"], a["ad_variant_id"]) for a in allocs}
    cells = []
    seen = set()
    for m in json.loads(row["decision_metrics_json"]):
        c = (m["scope"]["scope_id"], m["ad_variant_id"])
        if c in seen:
            continue
        seen.add(c)
        cells.append(ReportedCell(ad_variant_id=c[1], scope_id=c[0], role="funded" if c in funded else "considered"))
    comps = json.loads(row["comparisons_json"])
    used = {c["comparison_id"] for c in comps if c["status"] == "analyzed"}
    all_comps = sorted({r.comparison_id for r in sb.ab_rows})
    creatives = []
    for c in json.loads(row["creative_recommendations_json"]):
        sids = c.get("source_ids") or ([c["source_id"]] if c.get("source_id") else [])
        creatives.append(CreativeRecommendation(ad_variant_id=c.get("ad_variant_id"), element=c["element"],
                                                proposed_change=c["proposed_change"], reference=c.get("reference"),
                                                reason=c.get("reason", ""), source_ids=sids))
    return PlanDraft(
        allocations=[AllocationItem(ad_variant_id=a["ad_variant_id"], scope_id=a["scope"]["scope_id"],
                                    allocation_usd=Decimal(str(a["allocation_usd"]))) for a in allocs],
        reported_cells=cells,
        creative_recommendations=creatives,
        comparisons=[ComparisonItem(status=c["status"], comparison_id=c.get("comparison_id"), arms=c["arms"],
                                    varied=c["varied"], held_fixed=c["held_fixed"], finding=c.get("finding"),
                                    decision_rule=c.get("decision_rule")) for c in comps],
        inventory_dispositions=[InventoryDisposition(item=i, disposition="used" if i in used else "excluded",
                                                     reason="worked plan") for i in sorted(set(all_comps) | used)],
        evidence_refs=[EvidenceRef(source_id=e["source_id"], detail=e["detail"]) for e in json.loads(row["evidence_refs_json"])],
        rationale=row["rationale"],
        coverage_map=[CoverageItem(unit=f"Q{i}", maps_to=["context"]) for i in range(1, len(sb.request.sentences) + 1)],
    )


def plan_cited_ids(p: PlanDraft) -> set[str]:
    return {e.source_id for e in p.evidence_refs} | {s for c in p.creative_recommendations for s in c.source_ids}
