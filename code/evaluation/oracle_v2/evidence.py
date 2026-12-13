"""Visible-evidence reconstruction at as_of (raw data only).

A cell is (ad_id, scope_id) for a client ad delivered in a scope of the case.
Rules (problem statement + output_json.md):
- a row is visible when reported_on <= as_of (deliveries: delivery_date <= as_of);
- latest visible snapshot per (delivery, event) / (delivery, metric) wins (by reported_on);
- count NULL in the latest visible row -> pending; no visible row -> unavailable;
- the ad limit in force is the row with the latest effective_on among rows with
  effective_on <= as_of and reported_on <= as_of.
"""
from fractions import Fraction

# An outcome row whose measurement_definition starts with this text is an operational dashboard
# export (rolling count with duplicates and pending checks), not a settled count. Shared with the
# harness (evaluation.data, harness-v2.1) and evaluation.v2 (METRIC_SOURCE_DASHBOARD).
DASHBOARD_PREFIX = "Operational dashboard export"


def is_dashboard_export(row) -> bool:
    return (row.get("measurement_definition") or "").startswith(DASHBOARD_PREFIX)


def latest(rows, as_of):
    vis = [r for r in rows if r["reported_on"] <= as_of]
    if not vis:
        return None
    return max(vis, key=lambda r: (r["reported_on"], r.get("report_id", "")))


def limit_in_force(rows, as_of):
    vis = [r for r in rows if r["effective_on"] <= as_of and r["reported_on"] <= as_of]
    if not vis:
        return None
    return max(vis, key=lambda r: (r["effective_on"], r["reported_on"]))


def sec_pass(rate, op, lim):
    if rate is None:
        return None
    if op == "<=":
        return rate <= lim
    if op == ">=":
        return rate >= lim
    raise ValueError(op)


def delivery_evidence(data, d, req):
    as_of = req["as_of"]
    did = d["delivery_id"]
    ev = req["success_event"]
    # An "Operational dashboard export" row is not a settled count; the requests that contain one
    # (case_164, case_323) say the latest signed reconciliation replaces earlier signed snapshots
    # and the dashboard only explains demand.  It is never used as the outcome count.
    orow = latest([o for o in data.out_by_del[did] if o["event"] == ev and not is_dashboard_export(o)], as_of)
    if orow is None:
        o_status, o_count = "unavailable", None
    elif orow["count"] is None:
        o_status, o_count = "pending", None
    else:
        o_status, o_count = "confirmed", orow["count"]
    srow = latest([s for s in data.sec_by_del[did] if s["metric"] == req["secondary_metric"]], as_of)
    lim = Fraction(req["secondary_limit_pct"]) if req["secondary_limit_pct"] else None
    if srow is None:
        s_status, num, den, rate = "unavailable", None, None, None
    elif srow["numerator"] is None:
        s_status, num, den, rate = "pending", None, srow["denominator"], None
    elif not srow["denominator"]:
        s_status, num, den, rate = "unavailable", srow["numerator"], srow["denominator"], None
    else:
        s_status, num, den = "confirmed", srow["numerator"], srow["denominator"]
        rate = Fraction(num * 100, den)
    return {
        "delivery_id": did, "spend": Fraction(str(d["spend_usd"])),
        "o_status": o_status, "outcomes": o_count, "o_row": orow["report_id"] if orow else None,
        "o_def": orow["measurement_definition"] if orow else None,
        "s_status": s_status, "num": num, "den": den, "rate": rate,
        "s_row": srow["report_id"] if srow else None,
        "s_pass": sec_pass(rate, req["secondary_operator"], lim) if lim is not None else None,
        "all_outcome_rows": [o["report_id"] for o in data.out_by_del[did] if o["event"] == ev],
    }


def case_evidence(data, cid, req=None):
    req = req or data.req(cid)
    as_of = req["as_of"]
    cells = {}
    scopes = {}
    for s in data.scopes_by_case[cid]:
        scopes[s["scope_id"]] = s
        for d in data.del_by_scope[s["scope_id"]]:
            if d["delivery_date"] > as_of:
                continue
            ad = data.ads[d["ad_id"]]
            if ad["ad_source"] != "campaign" or ad["campaign_id"] != req["campaign_id"]:
                continue
            key = (d["ad_id"], s["scope_id"])
            c = cells.setdefault(key, {"ad_id": d["ad_id"], "scope_id": s["scope_id"],
                                       "eligible": s["eligible"] == 1,
                                       "scope_cap": s["max_spend_usd"], "deliveries": []})
            c["deliveries"].append(delivery_evidence(data, d, req))
    for key, c in cells.items():
        lrow = limit_in_force(data.lim_by_key[(key[1], key[0])], as_of)
        c["limit_row"] = lrow
        c["limit_id"] = lrow["limit_id"] if lrow else None
        c["ad_limit"] = lrow["max_spend_usd"] if lrow else None
        c["limit_reason"] = lrow["reason"] if lrow else None
        c["all_limit_rows"] = data.lim_by_key[(key[1], key[0])]
        ds = c["deliveries"]
        c["spend"] = sum(x["spend"] for x in ds)
        if len(ds) == 1:
            x = ds[0]
            c.update(o_status=x["o_status"], outcomes=x["outcomes"], s_status=x["s_status"],
                     num=x["num"], den=x["den"], rate=x["rate"], s_pass=x["s_pass"])
        else:
            # pooled: only when every delivery is confirmed (else status of the weakest)
            os_ = {x["o_status"] for x in ds}
            ss_ = {x["s_status"] for x in ds}
            c["pooled"] = True
            c["o_status"] = "confirmed" if os_ == {"confirmed"} else ("pending" if "pending" in os_ else "unavailable")
            c["outcomes"] = sum(x["outcomes"] for x in ds) if c["o_status"] == "confirmed" else None
            c["s_status"] = "confirmed" if ss_ == {"confirmed"} else ("pending" if "pending" in ss_ else "unavailable")
            if c["s_status"] == "confirmed":
                c["num"] = sum(x["num"] for x in ds)
                c["den"] = sum(x["den"] for x in ds)
                c["rate"] = Fraction(c["num"] * 100, c["den"]) if c["den"] else None
                lim = Fraction(req["secondary_limit_pct"])
                c["s_pass"] = sec_pass(c["rate"], req["secondary_operator"], lim)
                c["s_pass_each"] = [x["s_pass"] for x in ds]
            else:
                c["num"] = c["den"] = c["rate"] = None
                c["s_pass"] = None
        c["cpo"] = (c["spend"] / c["outcomes"]) if c["outcomes"] else None
        c["opd"] = (Fraction(c["outcomes"]) / c["spend"]) if c["outcomes"] is not None and c["spend"] else None
    return {"cells": cells, "scopes": scopes, "req": req}
