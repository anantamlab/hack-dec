"""harness-v2 checks (request-aware). See analysis/audit_b0/harness_v2/REPORT.md.

harness-v1 applies request-text obligations only to fixtures and judges optimality with a structural
oracle; the B0 audit found its only fail and both objective warnings to be false positives, and found
defect classes v1 has no check for. v2 keeps every v1 row, contract, legality, metric, citation and
comparison check, drops the structural `OBJECTIVE_GAP` / `UNALLOCATED_WITH_HEADROOM`, and adds:

* the request-aware oracle (`oracle_v2`, ported from the independent audit): legality under the
  request clauses, exact regret, test-cost arithmetic, conditional follow-up. A case whose request
  sentences are neither parsed nor hand-reviewed is `ORACLE_UNVERIFIED` (warn); the oracle then never
  fails it, and a v1 `S7_SECONDARY_NOT_PROVED` there becomes the warning `SECONDARY_PROOF_UNVERIFIED`
  (the unread text may authorize a bounded check, as in the audited case_642);
* deterministic deliverable checks: quoted test terms (request sentence, annotation, or signed limit
  text), the `fits_budget` / `fits_deadline` answers;
* text-quality warnings: internal value labels, projected values labelled confirmed, metric counts
  from an operational dashboard export, breakdown answers that name no delivery dimension.

The oracle uses hand-reviewed expectations (`oracle_v2/annotations.dev.json`; holdout annotations
only from env AUDIT_SEALED_DIR). That is an evaluator input, never an agent input.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
from fractions import Fraction
from pathlib import Path
from typing import Any

from .oracle_v2 import core as OC
from .oracle_v2 import data as OD

# --------------------------------------------------------------------------------------------
# context (one per evaluate_rows call)
# --------------------------------------------------------------------------------------------


class V2Context:
    def __init__(self, dataset_root: Path, sealed_dir: str | None = None) -> None:
        self.data = OD.Data(Path(dataset_root))
        sealed = sealed_dir if sealed_dir is not None else os.environ.get("AUDIT_SEALED_DIR")
        self.sealed_dir = sealed or None
        self.ann = OC.load_annotations(self.sealed_dir or "")


# Request wording that may authorize a bounded check of pending evidence (audited case_642).
BOUNDED_RE = re.compile(r"worst[- ]case|unresolved|even if (?:all|every|each|the remaining)|"
                        r"if (?:all|every|each) (?:of )?the (?:remaining|unresolved|pending)", re.I)


def _f(x: Any) -> Any:
    return float(x) if isinstance(x, Fraction) else x


def _num(x: Any) -> Fraction | None:
    if isinstance(x, bool) or x is None:
        return None
    try:
        return Fraction(str(x))
    except (ValueError, ZeroDivisionError):
        return None


def _loads(text: str) -> Any:
    try:
        return json.loads(text or "[]")
    except Exception:
        return []


def _strings(o: Any):
    if isinstance(o, str):
        yield o
    elif isinstance(o, list):
        for x in o:
            yield from _strings(x)
    elif isinstance(o, dict):
        for x in o.values():
            yield from _strings(x)


def client_texts(row: dict) -> list[str]:
    """Free text a client reads: rationale plus every string inside the JSON cells."""
    out = [row.get("rationale") or ""]
    for c in ("decision_metrics_json", "creative_recommendations_json", "comparisons_json"):
        out += list(_strings(_loads(row.get(c) or "[]")))
    return out


# --------------------------------------------------------------------------------------------
# text checks (no oracle needed)
# --------------------------------------------------------------------------------------------
# A value label is 1-2 capitals + 1-3 digits (or '?') standing alone: D12, M1, O2, J3, Q3, M?.
LABEL_RE = re.compile(r"(?<![A-Za-z0-9_\-./$])([A-Z]{1,2})(\d{1,3}|\?)(?![A-Za-z0-9_]|\.\d)")
# Calendar quarters / halves with a year ("Q3 2026", "H1 FY27", "Q4'26") are ordinary words.
PERIOD_RE = re.compile(r"^(?:Q[1-4]|H[12])$")
FISCAL_RE = re.compile(r"^FY\d{2}(?:\d{2})?$")
YEAR_AFTER = re.compile(r"^\s*(?:FY\s?)?'?(?:\d{4}|\d{2})\b")
# Common product / format tokens that look like labels.
LABEL_ALLOW = {"MP3", "MP4", "A4", "A3", "A5", "F1", "H264", "PM2", "CO2", "B2", "G7", "G20", "V8", "X5", "X7"}


def label_hits(texts: list[str], allowed: set[str]) -> list[str]:
    hits: list[str] = []
    for t in texts:
        for m in LABEL_RE.finditer(t):
            tok = m.group(0)
            if tok in LABEL_ALLOW or tok in allowed or FISCAL_RE.match(tok):
                continue
            if PERIOD_RE.match(tok) and YEAR_AFTER.match(t[m.end():]):
                continue
            hits.append(tok)
    return hits


def _allowed_tokens(ctx: V2Context, request: dict) -> set[str]:
    """Tokens that appear in the request, the brief or the campaign's ad copy are not labels."""
    src = [request.get("question") or "", ctx.data.briefs.get(request.get("campaign_id"), "")]
    for ad in ctx.data.ads.values():
        if ad.get("campaign_id") == request.get("campaign_id"):
            src += [str(ad.get("ad_copy") or ""), str(ad.get("cta") or "")]
    return {m.group(0) for s in src for m in LABEL_RE.finditer(s)}


PROJ_RE = re.compile(r"project|forecast|\bexpected\b|if funded|\bwould\b|net(?: value)? at \$?\d", re.I)
HIST_RE = re.compile(r"historical|observed|actual|settled|signed|reported|past", re.I)


def forecast_status_hits(row: dict, request: dict | None = None) -> list[str]:
    """Names of projected values that carry status 'confirmed' (request metric names never count)."""
    own = {str((request or {}).get(k) or "") for k in ("success_event", "secondary_metric", "objective")}
    hits = []
    for m in _loads(row.get("decision_metrics_json") or "[]"):
        if not isinstance(m, dict):
            continue
        items = [x for x in (m.get("forecasts") or []) if isinstance(x, dict)]
        items += [x for x in (m.get("primary"), m.get("secondary")) if isinstance(x, dict)]
        for x in items:
            name = str(x.get("name") or "")
            if x.get("status") == "confirmed" and name not in own and PROJ_RE.search(name) and not HIST_RE.search(name):
                hits.append(name)
    return hits


DASHBOARD_PREFIX = "Operational dashboard export"


def dashboard_metric_hits(ctx: V2Context, request: dict, row: dict) -> list[tuple[str, int, int]]:
    """(cell, reported count, settled count) where a metric row reports an operational dashboard count
    while a visible settled (non-dashboard) count of the success event exists and differs."""
    d, as_of, ev = ctx.data, request["as_of"], request["success_event"]
    out = []
    for m in _loads(row.get("decision_metrics_json") or "[]"):
        if not isinstance(m, dict):
            continue
        ad = m.get("ad_variant_id")
        sid = (m.get("scope") or {}).get("scope_id") if isinstance(m.get("scope"), dict) else None
        qo = m.get("qualifying_outcomes")
        if not isinstance(qo, int) or isinstance(qo, bool):
            continue
        dels = [x for x in d.del_by_scope.get(sid, []) if x["ad_id"] == ad and x["delivery_date"] <= as_of]
        dash, settled = 0, 0
        for x in dels:
            rows = [o for o in d.out_by_del[x["delivery_id"]] if o["event"] == ev and o["reported_on"] <= as_of]
            db = [o for o in rows if (o["measurement_definition"] or "").startswith(DASHBOARD_PREFIX)]
            st = [o for o in rows if o not in db]
            if not db or not st:
                dash = settled = None
                break
            dash += max(db, key=lambda o: (o["reported_on"], o["report_id"]))["count"] or 0
            last = max(st, key=lambda o: (o["reported_on"], o["report_id"]))
            if last["count"] is None:
                dash = settled = None
                break
            settled += last["count"]
        if dels and dash is not None and qo == dash and dash != settled:
            out.append((f"{ad}|{sid}", dash, settled))
    return out


SCOPE_DIMS = ("country", "region", "audience", "platform", "channel", "device", "os", "language", "age_band")
DIM_WORDS = {
    "country": r"countr(?:y|ies)|market|national",
    "region": r"region|regional|city|cities|metro|market|area|state|geograph\w*|location",
    "audience": r"audience|segment|cohort|persona",
    "platform": r"platform|placement|publisher|network",
    "channel": r"channel|placement|feed|stories|inventory|surface",
    "device": r"device|desktop|mobile|tablet|phone|smartphone",
    "os": r"\bOS\b|operating system|iOS|Android|platform version",
    "language": r"language|locale|bilingual",
    "age_band": r"\bage\b|age band|age group",
}
BREAKDOWN_Q = re.compile(r"which breakdown", re.I)


def breakdown_missing(ctx: V2Context, request: dict, row: dict) -> list[str] | None:
    """None when the check does not apply or passes; else the differing dimensions the answer omits."""
    if not BREAKDOWN_Q.search(request.get("question") or ""):
        return None
    scopes = ctx.data.scopes_by_case.get(request["case_id"], [])
    differ = [k for k in SCOPE_DIMS if len({str(s.get(k)) for s in scopes}) > 1]
    if not differ:
        return None
    texts = client_texts(row)
    sents = [s for t in texts for s in re.split(r"(?<=[.;])\s+", t) if re.search(r"breakdown", s, re.I)]
    hay = " ".join(sents) if sents else " ".join(texts)
    for k in differ:
        if re.search(DIM_WORDS[k], hay, re.I):
            return None
        for v in {str(s.get(k)) for s in scopes}:
            if v and v != "None" and len(v) >= 2 and re.search(r"(?<![A-Za-z])" + re.escape(v) + r"(?![A-Za-z])", hay, re.I):
                return None
    return differ


# --------------------------------------------------------------------------------------------
# test terms and timing
# --------------------------------------------------------------------------------------------
FLOOR_RE = re.compile(r"media floor is \$([\d,.]+) for each arm and the experiment readout setup is \$([\d,.]+) once")
PERARM_RE = re.compile(r"Media is \$([\d,.]+) per arm with no setup charge")
TOTAL_RE = re.compile(r"costs \$([\d,.]+) total")


def _money(s: str) -> Fraction:
    return Fraction(s.replace(",", "").rstrip("."))


def limit_test_terms(ctx: V2Context, request: dict) -> dict:
    """Test prices written in the case's visible limit rows: per-arm terms and quoted totals."""
    d, as_of = ctx.data, request["as_of"]
    per_arm: set[tuple[Fraction, Fraction]] = set()
    totals: set[Fraction] = set()
    for s in d.scopes_by_case.get(request["case_id"], []):
        ads = {x["ad_id"] for x in d.del_by_scope.get(s["scope_id"], [])}
        for ad in ads:
            for lim in d.lim_by_key.get((s["scope_id"], ad), []):
                if lim["reported_on"] > as_of or not lim["reason"]:
                    continue
                r = lim["reason"]
                for m in FLOOR_RE.finditer(r):
                    per_arm.add((_money(m.group(1)), _money(m.group(2))))
                for m in PERARM_RE.finditer(r):
                    per_arm.add((_money(m.group(1)), Fraction(0)))
                for m in TOTAL_RE.finditer(r):
                    totals.add(_money(m.group(1)))
    return {"per_arm": per_arm, "totals": totals}


MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"], 1)}
QDATE_RE = re.compile(r"\b(" + "|".join(MONTHS) + r")\s+(\d{1,2})(?!\d)", re.I)
TIMING_SENT = re.compile(r"\breview\b|deadline|\bresult|\breport\b|readout|in time|\bby\b", re.I)
REVIEW_RE = re.compile(r"\breview\b|\bdeadline\b|result by|report by|in time", re.I)


def question_deadline(request: dict) -> str | None:
    """The date the question asks the test result for: the one 'Month D' date written in a timing
    sentence of the question; else decision_deadline when the question asks about a review or a
    deadline without a date; None when there is no such date or more than one."""
    q = request.get("question") or ""
    as_of = request["as_of"]
    found = set()
    for sent in re.split(r"(?<=[.?!])\s+", q):
        if not TIMING_SENT.search(sent):
            continue
        for m in QDATE_RE.finditer(sent):
            mon, day = MONTHS[m.group(1).lower()], int(m.group(2))
            year = int(as_of[:4])
            try:
                dt = _dt.date(year, mon, day)
                if dt.isoformat() < as_of:
                    dt = _dt.date(year + 1, mon, day)
            except ValueError:
                continue
            found.add(dt.isoformat())
    if len(found) == 1:
        return found.pop()
    if not found and REVIEW_RE.search(q) and request.get("decision_deadline"):
        return request["decision_deadline"]
    return None


# --------------------------------------------------------------------------------------------
# main entry
# --------------------------------------------------------------------------------------------
def _proposed(row: dict) -> list[dict]:
    return [c for c in _loads(row.get("comparisons_json") or "[]") if isinstance(c, dict) and c.get("status") == "proposed"]


def apply_v2(ctx: V2Context, request: dict, row: dict, col, metrics: dict) -> None:
    cid = request["case_id"]
    info: dict[str, Any] = {"annotated": cid in ctx.ann}
    try:
        _apply(ctx, request, row, col, info)
    finally:  # CaseEvaluation.metrics holds scalars only
        for k, v in info.items():
            metrics[f"v2_{k}"] = v if isinstance(v, (int, float, str)) or v is None else json.dumps(v, default=_f)


def _apply(ctx: V2Context, request: dict, row: dict, col, info: dict) -> None:
    cid = request["case_id"]
    try:
        res, X = OC.run_case(ctx.data, cid, request, row, ANN=ctx.ann)
    except Exception as e:  # pragma: no cover - never fatal; reported as unverified
        info.update(parse_status="error", error=str(e)[:200])
        res, X = None, None
    verified = res is not None and res["parse_status"] == "full"
    if verified and cid not in ctx.ann and BOUNDED_RE.search(request.get("question") or ""):
        # the regex parser has no model of an authorized bounded (worst-case) check of pending
        # evidence; such text can relax the secondary rule, so it needs a hand review
        verified = False
        info["bounded_check_text"] = "yes"
    if res is not None:
        info.update(parse_status=res["parse_status"], verdict=res["verdict"], confidence=res["confidence"],
                    regret=res.get("regret"), regret_pct=res.get("regret_pct"),
                    unallocated_class=res.get("unallocated_class"),
                    optimal_value=res.get("optimal_value"), submitted_value=res.get("submitted_value"))
    # ---- oracle: legality / regret, or unverified ----
    s7 = [v for v in col.failures if v.code == "S7_SECONDARY_NOT_PROVED"]
    if not verified:
        info["verified"] = "no"
        issues = [x for x in (res or {}).get("legality_violations", []) if not x.startswith("unallocated")]
        rp = (res or {}).get("regret_pct")
        if rp is not None and rp > 0.5:
            issues.append(f"provisional regret {rp}%")
        if s7 or issues or res is None:
            texts = [u.get("text", "")[:120] for u in (res or {}).get("unparsed", [])][:5]
            col.warn("ORACLE_UNVERIFIED", "request text has clauses the oracle cannot read and no hand review; "
                     "a possible allocation issue is reported as unverified", "request",
                     observed="; ".join(issues[:3]) or None, evidence=texts)
        for v in s7:
            col.failures.remove(v)
            col.warn("SECONDARY_PROOF_UNVERIFIED", v.message + " (unverified request text may authorize a bounded check)",
                     v.path, expected=v.expected, observed=v.observed, evidence=v.evidence)
    else:
        exp = X["exp"]
        allocs = _loads(row.get("allocations_json") or "[]")
        for v in s7:
            # S7 paths come in two forms: allocations[<index>] and allocations[<scope_id>|<ad_id>]
            m = re.match(r"allocations\[(\d+)\]", v.path or "")
            m2 = re.match(r"allocations\[([^|\]]+)\|([^\]]+)\]", v.path or "")
            try:
                if m2:
                    key = (m2.group(2), m2.group(1))
                else:
                    a = allocs[int(m.group(1))]
                    key = (a["ad_variant_id"], a["scope"]["scope_id"])
            except Exception:
                info.setdefault("s7_unmatched_path", []).append(v.path)
                continue
            fundable = (key in {b[0] for b in exp["blocks"]}) if exp["blocks"] is not None else \
                (key in exp["cell_info"] and not exp["cell_info"][key])
            if fundable:  # the request-aware reading proves the secondary (e.g. authorized worst case)
                col.failures.remove(v)
                info.setdefault("v1_overridden", []).append(f"S7 {key[0]}|{key[1]}")
        viol = [x for x in res["legality_violations"] if not x.startswith("unallocated")]
        high = res["confidence"] == "high"
        if res["verdict"] in ("illegal", "suboptimal", "ambiguous") and not high or res["verdict"] == "ambiguous":
            col.warn("ORACLE_UNCERTAIN", f"oracle verdict {res['verdict']} at {res['confidence']} confidence",
                     "allocations", expected=_f(res["optimal_value"]), observed=_f(res["submitted_value"]),
                     evidence=viol[:5])
        elif res["verdict"] == "illegal":
            for x in viol:
                col.fail("ORACLE_ILLEGAL", x, "allocations")
        elif res["verdict"] == "suboptimal":
            col.fail("ORACLE_REGRET", f"regret {res['regret']} ({res['regret_pct']}%) against the request-aware optimum",
                     "allocations", expected=res["optimal_value"], observed=res["submitted_value"],
                     evidence=[f"{a['ad_id']}@{a['scope_id']}={a['amount_usd']}" for a in res["optimal_allocations"]])
        for x in res.get("comparison_issues", []):
            if x.startswith("conditional follow-up"):
                col.fail("FOLLOWUP_CONDITION", x, "comparisons_json")
    # ---- test terms, fit and deadline ----
    _test_checks(ctx, request, row, col, X, info)
    # ---- text quality ----
    hits = label_hits(client_texts(row), _allowed_tokens(ctx, request))
    if hits:
        col.warn("INTERNAL_LABEL_IN_TEXT", f"{len(hits)} internal value label(s) in client text",
                 "rationale", evidence=sorted(set(hits))[:12])
    fs = forecast_status_hits(row, request)
    if fs:
        col.warn("FORECAST_STATUS_CONFIRMED", f"{len(fs)} projected value(s) labelled confirmed",
                 "decision_metrics_json", evidence=fs[:8])
    for cell, dash, settled in dashboard_metric_hits(ctx, request, row):
        col.warn("METRIC_SOURCE_DASHBOARD", "qualifying_outcomes taken from an operational dashboard export; "
                 "a settled count exists", "decision_metrics_json", expected=settled, observed=dash, evidence=[cell])
    miss = breakdown_missing(ctx, request, row)
    if miss:
        col.warn("BREAKDOWN_NO_DIMENSION", "breakdown answer names no delivery dimension that differs between scopes",
                 "rationale", expected="/".join(miss))


def _test_checks(ctx: V2Context, request: dict, row: dict, col, X: dict | None, info: dict) -> None:
    props = _proposed(row)
    budget = Fraction(request["budget_usd"])
    allocs = _loads(row.get("allocations_json") or "[]")
    try:
        rollout = sum((Fraction(str(a["allocation_usd"])) for a in allocs), Fraction(0))
    except Exception:
        rollout = None
    terms = (X or {}).get("exp", {}).get("mods", {}).get("test") if X else None
    ann_exp = (X or {}).get("ann", {}).get("expect") or {} if X else {}
    lim = limit_test_terms(ctx, request)
    expected_cost = None
    source = None
    if terms:
        expected_cost, source = 2 * Fraction(terms["per_arm"]) + Fraction(terms["fee"]), terms.get("source", "request")
    elif len(lim["per_arm"]) == 1 and not lim["totals"]:
        pa, fee = next(iter(lim["per_arm"]))
        expected_cost, source = 2 * pa + fee, "signed limit text"
    if expected_cost is None and not lim["totals"] and not ann_exp:
        return
    if not props:
        if expected_cost is not None and source == "request":
            col.fail("DELIVERABLE_MISSING", "the request prices a test but no proposed comparison is given", "comparisons_json",
                     expected=float(expected_cost))
        return
    p = next((c for c in props if "estimated_cost_usd" in c), props[0])
    est = _num(p.get("estimated_cost_usd"))
    info["test"] = {"expected_cost": _f(expected_cost), "source": source, "observed_cost": _f(est)}
    if expected_cost is not None:
        if est != expected_cost:
            col.fail("TEST_COST_WRONG", f"estimated_cost_usd differs from the quoted terms ({source})",
                     "comparisons_json", expected=float(expected_cost), observed=p.get("estimated_cost_usd"))
    elif lim["totals"] and est is not None and est not in lim["totals"] and any(est == 2 * t for t in lim["totals"]):
        col.fail("TEST_COST_WRONG", "a quoted test total was read as a per-arm price and doubled",
                 "comparisons_json", expected="/".join(str(float(t)) for t in sorted(lim["totals"])),
                 observed=p.get("estimated_cost_usd"))
    cost = expected_cost if expected_cost is not None else None
    if cost is not None and rollout is not None and isinstance(p.get("fits_budget"), bool):
        avail = budget - rollout
        if p["fits_budget"] != (cost <= avail):
            col.fail("TEST_FIT_WRONG", "fits_budget differs from quoted cost <= budget - rollout", "comparisons_json",
                     expected=cost <= avail, observed=p["fits_budget"])
    elif lim["totals"] and est is not None and est not in lim["totals"] and rollout is not None \
            and isinstance(p.get("fits_budget"), bool) and any(est == 2 * t for t in lim["totals"]):
        avail = budget - rollout
        if all((t <= avail) != p["fits_budget"] for t in lim["totals"] if est == 2 * t):
            col.fail("TEST_FIT_WRONG", "fits_budget answered for the doubled cost", "comparisons_json",
                     expected=not p["fits_budget"], observed=p["fits_budget"])
    # deadline fit
    fd, rd = p.get("fits_deadline"), p.get("result_date")
    if "meets_deadline" in ann_exp and isinstance(fd, bool):
        if fd != ann_exp["meets_deadline"]:
            col.fail("TEST_DEADLINE_WRONG", "fits_deadline differs from the hand-reviewed timing", "comparisons_json",
                     expected=ann_exp["meets_deadline"], observed=fd)
        return
    ref = question_deadline(request)
    if ref and isinstance(fd, bool) and isinstance(rd, str) and re.fullmatch(r"\d{4}-\d\d-\d\d", rd):
        info["deadline"] = ref
        if fd != (rd <= ref):
            col.fail("TEST_DEADLINE_WRONG", f"fits_deadline differs from result_date {rd} <= asked date {ref}",
                     "comparisons_json", expected=rd <= ref, observed=fd)
