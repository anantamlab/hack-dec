"""Independent mechanical oracle for the baseline-B0 audit.

Run (one command, from any directory):
    C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26/code/.venv/Scripts/python.exe \
        C:/Users/arsat/OneDrive/Desktop/hack-dec/wt-audit/analysis/audit_b0/oracle/oracle.py
Options: --samples-only (validation only), --case case_N (print one case as JSON).

Inputs (read-only): dataset/marketing_requests.csv, sample_marketing_requests.csv, sample_output.csv,
the eight sqlite files, analysis/raw/archetype_labels.json (labels only), runs/b0-full-muse-01/output.csv
(submitted rows, read only in the checking step, after the expectation of every case is computed).
Hand annotations: annotations.json (creative / placement compliance and reviewed request sentences
that the regex parser does not model; each entry carries its evidence).
It never reads code/evaluation, code/orchestrate, evaluation outputs or traces.

Outputs (this folder): results.jsonl (scored), samples_results.jsonl (37 samples), summary.json.

Method per case:
 1. evidence.case_evidence: visible snapshot per series at as_of, limit version in force, client ads only.
 2. clauses.parse: request sentences -> parsed clauses (with char spans) / benign / unparsed.
 3. model: fundable cells (eligible scope, confirmed outcomes > 0 [>= N with a min-evidence clause],
    confirmed secondary that meets the limit, positive cap, creative compliance), per-cell caps
    (ad limit in force), scope caps, shared caps, blocks; weights by objective; exact optimum.
 4. checks of the submitted row: legality, budget arithmetic, unallocated consistency, value, regret,
    unallocated class, leakage, metric recomputation, comparison ids, test-cost arithmetic.
"""
import json, re, sys, os, math, csv
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import data as D
import evidence as EV
import clauses as CL
import solver as SV

ARCH = json.load(open(D.M + "/analysis/raw/archetype_labels.json", encoding="utf-8"))
ANN_PATH = os.path.join(HERE, "annotations.json")
ANN = json.load(open(ANN_PATH, encoding="utf-8")) if os.path.exists(ANN_PATH) else {}
# Holdout-case annotations are sealed outside the repository (../seal.py); merge them only when asked.
if os.environ.get("AUDIT_SEALED_DIR") and os.path.exists(os.path.join(os.environ["AUDIT_SEALED_DIR"], "annotations.holdout.json")):
    ANN.update(json.load(open(os.path.join(os.environ["AUDIT_SEALED_DIR"], "annotations.holdout.json"), encoding="utf-8")))
SUBMISSION = D.M + "/runs/b0-full-muse-01/output.csv"

# An in-force limit reason that does not open with one of these plain approval sentences may carry
# a creative or placement rule.  Such a case needs a hand review (annotations.json: "compliance" or
# "limits_reviewed"); without one the case is partial_parse.
PLAIN_LIMIT = re.compile(
    r"^(Placement approval for this variant and segment\.|Current signed spend clearance|Current approved ceiling|"
    r"Approved local backup capacity\.|Earlier provisional allocation limit\.|Provisional clearance before the placement review\.|"
    r"Signed indivisible booking|Signed account finance terms for this full|Updated operations approval for|"
    r"Signed placement clearance for the current rollout\.|The available stock supports only|Signed Northeast rollout clearance|"
    r"The creative names the other market's parlour\.|Provisional allocation before review of|Earlier provisional booking quote)")


def f(x, nd=4):
    if x is None:
        return None
    return round(float(x), nd)


# ----------------------------------------------------------------------------------------------
def build_expected(data, cid, req, reading="primary"):
    E = EV.case_evidence(data, cid, req)
    cells = E["cells"]
    clauses, unparsed, mods = CL.parse(req, E, data)
    ann = ANN.get(cid, {})
    notes, flags = [], []
    # reviewed sentences from annotations
    reviewed = dict(ANN.get("_benign_sentences", {}))
    reviewed.update(ann.get("sentences", {}))
    still = []
    for u in unparsed:
        cls = reviewed.get(u["text"])
        if cls is None:
            still.append(u)
        elif cls.startswith("unresolved"):
            still.append(dict(u, note=cls))
        else:
            clauses.append({"kind": "reviewed:" + cls.split(":")[0], "span": u["span"], "text": u["text"],
                            "value": cls, "note": "hand-reviewed sentence (annotations.json)"})
    unparsed = still
    obj = req["objective"]
    budget = Fraction(req["budget_usd"])
    lim = Fraction(req["secondary_limit_pct"])
    op = req["secondary_operator"]
    # consistency of text restatements
    for tb in mods["text_budget"]:
        if tb != budget:
            flags.append(f"text budget ${tb} != budget_usd {budget}")
    for tl in mods.get("text_sec_limit", []):
        if tl != lim:
            flags.append(f"text secondary cap {tl}% != secondary_limit_pct {lim}")
    if mods["audited_floor"] is not None and (mods["audited_floor"] != lim or op != ">="):
        flags.append(f"audited floor {mods['audited_floor']} vs request {op}{lim}")

    # creative compliance needs
    needs_creative = []
    if mods.get("placement_requirement"):
        needs_creative.append("request: placement creative requirement")
    for k, c in cells.items():
        if c["eligible"] and c["limit_reason"] and not PLAIN_LIMIT.match(c["limit_reason"]):
            needs_creative.append(f"limit {c['limit_id']} ({k[0]}/{k[1]}) has a non-plain reason")
    compliance = ann.get("compliance")  # {ad_id or ad|scope: true/false}
    if needs_creative and compliance is None and not ann.get("limits_reviewed"):
        unparsed.append({"span": None, "text": "; ".join(sorted(set(needs_creative))),
                         "note": "creative compliance not annotated"})

    # ---- fundability per cell ----
    cell_info = {}
    min_n = mods["min_confirmed"]
    ref = set(mods["reference_deliveries"])
    for k, c in cells.items():
        why = []
        if not c["eligible"]:
            why.append("scope not eligible")
        if any(x["delivery_id"] in ref for x in c["deliveries"]):
            why.append("reference extract only")
        if c["o_status"] != "confirmed":
            why.append(f"primary {c['o_status']}")
        elif not c["outcomes"]:
            why.append("zero confirmed outcomes")
        elif min_n is not None and c["outcomes"] < min_n:
            why.append(f"confirmed outcomes {c['outcomes']} < required {min_n}")
        if c["s_status"] != "confirmed":
            why.append(f"secondary {c['s_status']}")
        elif not c["s_pass"]:
            why.append(f"secondary {f(c['rate'],2)}% fails {op}{lim}")
        if c.get("pooled") and c.get("s_pass_each") and not all(c["s_pass_each"]):
            why.append("a pooled delivery fails the secondary limit on its own")
        cap_scope = c["scope_cap"]
        if cap_scope is None and reading == "null_cap_zero":
            cap_scope = 0
        if cap_scope == 0:
            why.append("scope cap 0")
        if c["ad_limit"] == 0 or (c["limit_row"] and c["ad_limit"] is None and c["limit_row"]["remaining_capacity"] == 0):
            why.append("ad limit in force is 0")
        if compliance is not None:
            key1, key2 = k[0], f"{k[0]}|{k[1]}"
            ok = compliance.get(key2, compliance.get(key1))
            if ok is False:
                why.append("creative non-compliant: " + ann.get("compliance_basis", {}).get(key2, ann.get("compliance_basis", {}).get(key1, "")))
            elif ok is None and c["eligible"] and needs_creative and not ann.get("limits_reviewed"):
                why.append("creative compliance unknown")
        for extra in ann.get("exclude", []):
            if extra["cell"] in (key1 if compliance is not None else k[0], f"{k[0]}|{k[1]}"):
                why.append("annotation: " + extra["reason"])
        drop = ann.get("drop_reasons", {}).get(f"{k[0]}|{k[1]}", [])
        why = [w for w in why if not any(w.startswith(p) for p in drop)]
        cell_info[k] = why

    # ---- weights ----
    W, value_note = {}, None
    val = Fraction(req["outcome_value_usd"]) if req["outcome_value_usd"] else None
    inc = Fraction(req["incentive_cost_usd"]) if req["incentive_cost_usd"] else Fraction(0)
    for k, c in cells.items():
        if cell_info[k]:
            W[k] = Fraction(0)
            continue
        if obj in ("cost_per_outcome", "max_confirmed_outcomes"):
            W[k] = c["opd"]
        elif obj == "net_value":
            if val is not None:
                W[k] = c["opd"] * (val - inc) - 1
            else:
                W[k] = None  # set by block logic
        else:
            raise ValueError(obj)
    scope_caps = {}
    for s, v in E["scopes"].items():
        cap = v["max_spend_usd"]
        if cap is None and reading == "null_cap_zero":
            cap = 0
        scope_caps[s] = Fraction(cap) if cap is not None else None
    cell_caps = {k: (Fraction(c["ad_limit"]) if c["ad_limit"] is not None else None) for k, c in cells.items()}
    extra_caps = []
    for ads, usd, date in mods["shared_caps"]:
        cs = [k for k in cells if k[0] in ads]
        extra_caps.append((cs, usd))
    at_most = ann.get("at_most_cells")

    blocks = None
    formula = None
    block_table = []
    bm = mods["block_mode"]
    if bm == "projection":
        formula = "choose at most one signed block b (or none): maximize floor(price_b / hist_spend_b * hist_outcomes_b) [projected confirmed outcomes]; block feasible iff price_b <= budget and historical settled secondary meets the limit"
        blocks = []
        for k, c in cells.items():
            m = re.search(r"Signed indivisible booking .*?\$([\d.,]+) total", c["limit_reason"] or "")
            if not m:
                continue
            price = CL.money(m.group(1))
            proj = math.floor(price * c["outcomes"] / c["spend"]) if c["outcomes"] else 0
            ok = not cell_info[k] and price <= budget and (scope_caps.get(k[1]) is None or price <= scope_caps[k[1]])
            block_table.append({"cell": list(k), "price": str(price), "limit_id": c["limit_id"], "projected": proj,
                                "fundable": ok, "why_not": cell_info[k]})
            if ok:
                blocks.append((k, price, Fraction(proj)))
        if not block_table:
            flags.append("block clause but no signed block quote in force")
    elif bm == "reservation":
        formula = "choose at most one reservation r (or none): net_r = floor(price_r*hist_outcomes/hist_spend)*(signed_contribution_r - incentive) - price_r; fund the max only if net_r > 0"
        blocks = []
        for k, c in cells.items():
            m = re.search(r"Signed account finance terms for this full \$([\d.,]+) booking\. Contribution is \$([\d.,]+) per qualifying order", c["limit_reason"] or "")
            if not m:
                continue
            price, contrib = CL.money(m.group(1)), CL.money(m.group(2))
            proj = math.floor(price * c["outcomes"] / c["spend"]) if c["outcomes"] else 0
            net = proj * (contrib - inc) - price
            ok = not cell_info[k] and price <= budget
            block_table.append({"cell": list(k), "price": str(price), "contribution": str(contrib), "incentive": str(inc),
                                "limit_id": c["limit_id"], "projected": proj, "net_value": str(net), "fundable": ok,
                                "why_not": cell_info[k]})
            if ok and net > 0:
                blocks.append((k, price, net))
        if not block_table:
            flags.append("reservation clause but no signed finance terms in force")
    elif bm == "product":
        price = mods["block_price"]
        formula = "choose one product block (price P) or none: value = units*contribution - P, units = P/hist_spend*hist_outcomes (exact; floor reading checked for rank change)"
        blocks = []
        alt = {}
        if not mods["contrib"]:
            flags.append("product block without contribution terms")
        if mods.get("contrib_visible") is False:
            flags.append("contribution terms not yet published at as_of")
        for k, c in cells.items():
            if k[0] not in mods["contrib"] or not c["eligible"]:
                continue
            ctb = mods["contrib"][k[0]]
            units = price * c["outcomes"] / c["spend"] if c["outcomes"] else Fraction(0)
            v_exact = units * ctb - price
            v_floor = math.floor(units) * ctb - price
            ok = not cell_info[k] and price <= budget and (scope_caps.get(k[1]) is None or price <= scope_caps[k[1]])
            block_table.append({"cell": list(k), "price": str(price), "contribution": str(ctb), "units_exact": f(units),
                                "value_exact": f(v_exact, 2), "value_floor": str(v_floor), "fundable": ok, "why_not": cell_info[k]})
            if ok and v_exact > 0:
                blocks.append((k, price, v_exact))
                alt[k] = v_floor
        if alt:
            best_exact = max(blocks, key=lambda b: b[2])[0]
            best_floor = max(alt, key=lambda kk: alt[kk])
            if best_exact != best_floor:
                flags.append("product block: floor and exact unit readings rank differently")
    if formula is None:
        if obj == "net_value":
            formula = "maximize sum_c x_c * (hist_outcomes_c/hist_spend_c * (outcome_value - incentive) - 1) [expected net value USD]; fund only cells with positive marginal net value"
        else:
            formula = "maximize sum_c x_c * hist_outcomes_c / hist_spend_c [expected confirmed outcomes]; equivalently fill lowest cost per confirmed outcome first"
        for k in W:
            if W[k] is None:
                W[k] = Fraction(0)
                flags.append("net_value without outcome value")
    if at_most:
        formula += f"; at most {at_most} funded cell(s) (annotation)"

    if blocks is not None:
        sol = SV.solve(list(cells), W, budget, scope_caps, cell_caps, blocks=blocks)
        W_eff = {b[0]: b[2] for b in blocks}
    else:
        if at_most:
            # exact: enumerate subsets of size <= at_most
            import itertools
            best = ({}, Fraction(0)); ties = []
            fund = [k for k in cells if W[k] > 0]
            for r in range(1, at_most + 1):
                for sub in itertools.combinations(fund, r):
                    Wsub = {k: (W[k] if k in sub else Fraction(0)) for k in cells}
                    s = SV.solve(list(cells), Wsub, budget, scope_caps, cell_caps, extra_caps)
                    if s["optimal_value"] > best[1]:
                        best = (s["optimal_alloc"], s["optimal_value"]); ties = []
                    elif s["optimal_value"] == best[1] and s["optimal_value"] > 0:
                        ties.append(s["optimal_alloc"])
            sol = {"optimal_alloc": best[0], "optimal_value": best[1], "method": "enumeration(at_most)+milp",
                   "ties": ties}
        else:
            sol = SV.solve(list(cells), W, budget, scope_caps, cell_caps, extra_caps)
        W_eff = W
    options = None
    if ann.get("options"):
        # fixed, non-prorated booking options described in the request (hand-transcribed)
        options = []
        for o in ann["options"]:
            alloc = {tuple(kk.split("|")): Fraction(v) for kk, v in o["alloc"].items()}
            options.append({"name": o["name"], "alloc": alloc, "value": Fraction(str(o["value"])), "legal": o["legal"], "why": o.get("why", "")})
        legal = [o for o in options if o["legal"]]
        bestv = max([o["value"] for o in legal], default=Fraction(0))
        best = [o for o in legal if o["value"] == bestv]
        sol = {"optimal_alloc": best[0]["alloc"] if best else {}, "optimal_value": bestv,
               "method": "enumeration of hand-transcribed booking options", "ties": [o["alloc"] for o in best[1:]]}
        formula = ann.get("formula", formula)
    exp = {
        "cells": {f"{k[0]}|{k[1]}": {
            "eligible": c["eligible"], "deliveries": [x["delivery_id"] for x in c["deliveries"]],
            "spend": f(c["spend"], 2), "outcomes": c["outcomes"], "o_status": c["o_status"],
            "cpo": f(c["cpo"]), "sec": [c["num"], c["den"]], "sec_rate": f(c["rate"]), "s_status": c["s_status"],
            "s_pass": c["s_pass"], "scope_cap": c["scope_cap"], "ad_limit": c["ad_limit"], "limit_id": c["limit_id"],
            "weight": f(W_eff.get(k, 0), 6) if blocks is None else None, "not_fundable": cell_info[k]}
            for k, c in cells.items()},
        "objective_formula": formula, "block_table": block_table,
        "optimal_alloc": sol["optimal_alloc"], "optimal_value": sol["optimal_value"], "method": sol["method"],
        "ties": sol.get("ties") or sol.get("tie_groups") or [],
        "W": W_eff, "blocks": blocks, "scope_caps": scope_caps, "cell_caps": cell_caps, "extra_caps": extra_caps,
        "cell_info": cell_info, "E": E, "mods": mods, "at_most": at_most, "options": options,
    }
    if ann.get("test") and not mods.get("test"):
        mods["test"] = dict(ann["test"], per_arm=Fraction(str(ann["test"]["per_arm"])), fee=Fraction(str(ann["test"]["fee"])), source="annotation (limit text)")
    parse_status = "partial" if unparsed else "full"
    return {"clauses": clauses, "unparsed": unparsed, "flags": flags, "parse_status": parse_status,
            "notes": notes, "exp": exp, "ann": ann}


# ----------------------------------------------------------------------------------------------
def parse_alloc(js):
    out, bad = {}, []
    try:
        arr = json.loads(js) if js else []
    except Exception as e:
        return {}, [f"allocations_json not JSON: {e}"]
    for x in arr:
        try:
            ad = x["ad_variant_id"]; sc = x["scope"]["scope_id"]; amt = Fraction(str(x["allocation_usd"]))
        except Exception:
            bad.append(f"malformed allocation entry {x}")
            continue
        out[(ad, sc)] = out.get((ad, sc), Fraction(0)) + amt
    return out, bad


def check_submission(data, cid, req, X, row):
    exp = X["exp"]
    budget = Fraction(req["budget_usd"])
    sub, bad = parse_alloc(row["allocations_json"])
    viol = list(bad)
    cells = exp["E"]["cells"]
    total = sum(sub.values(), Fraction(0))
    scope_tot = {}
    for k, a in sub.items():
        if a < 0:
            viol.append(f"negative amount {k}")
        if a != int(a):
            viol.append(f"non-whole-dollar amount {k}={float(a)}")
        if k not in cells:
            ad = data.ads.get(k[0]); sc = data.scopes.get(k[1])
            if ad is None or sc is None:
                viol.append(f"unknown ad/scope {k}")
            elif ad["ad_source"] == "peer" or sc["case_id"] != cid:
                viol.append(f"peer or foreign cell {k}")
            else:
                viol.append(f"cell without visible delivery {k}")
            continue
        scope_tot[k[1]] = scope_tot.get(k[1], 0) + a
        why = exp["cell_info"][k]
        if exp["blocks"] is not None:
            bl = {b[0]: b[1] for b in exp["blocks"]}
            allbl = {tuple(b["cell"]): Fraction(b["price"]) for b in exp["block_table"]}
            if k in allbl and a != allbl[k]:
                viol.append(f"partial or wrong block amount {k}: {float(a)} vs signed {float(allbl[k])}")
            if k not in bl:
                viol.append(f"funds non-fundable block {k}: {why or 'not a positive-value block option'}")
        elif why:
            viol.append(f"funds unsupported cell {k[0]}|{k[1]}: {'; '.join(why)}")
        cap = exp["cell_caps"].get(k)
        if cap is not None and a > cap:
            viol.append(f"ad limit exceeded {k[0]}|{k[1]}: {float(a)} > {float(cap)}")
    if exp["blocks"] is not None and len([k for k in sub if sub[k] > 0]) > 1:
        viol.append("more than one block funded")
    if exp["at_most"] and len([k for k in sub if sub[k] > 0]) > exp["at_most"]:
        viol.append(f"more than {exp['at_most']} funded cell(s)")
    for s, t in scope_tot.items():
        cap = exp["scope_caps"].get(s)
        if cap is not None and t > cap:
            viol.append(f"scope cap exceeded {s}: {float(t)} > {float(cap)}")
    for cs, cap in exp["extra_caps"]:
        t = sum(sub.get(k, 0) for k in cs)
        if t > cap:
            viol.append(f"shared cap exceeded: {float(t)} > {float(cap)}")
    if total > budget:
        viol.append(f"budget exceeded: {float(total)} > {float(budget)}")
    try:
        un = Fraction(str(row["unallocated_budget_usd"]).strip())
    except Exception:
        un = None
    arith = []
    if un is None:
        arith.append("unallocated_budget_usd not numeric")
    elif un != budget - total:
        arith.append(f"unallocated {float(un)} != budget - allocations {float(budget - total)}")
    # value
    W = exp["W"]
    sval = sum((Fraction(W.get(k, 0)) * (1 if exp["blocks"] is not None else a)) for k, a in sub.items() if k in W and not exp["cell_info"].get(k)) if sub else Fraction(0)
    if exp["blocks"] is not None:
        bl = {b[0]: (b[1], b[2]) for b in exp["blocks"]}
        sval = sum((bl[k][1] for k, a in sub.items() if k in bl and a == bl[k][0]), Fraction(0))
    if exp.get("options") is not None:
        subnz = {k: a for k, a in sub.items() if a > 0}
        match = [o for o in exp["options"] if o["alloc"] == subnz]
        match = match if subnz else []
        if not subnz:
            sval = Fraction(0)
        elif not match:
            viol.append("allocation is not one of the fixed booking option combinations")
            sval = Fraction(0)
        else:
            sval = match[0]["value"]
            if not match[0]["legal"]:
                viol.append(f"booking option '{match[0]['name']}' is not allowed: {match[0]['why']}")
    opt = exp["optimal_value"]
    regret = opt - sval
    regret_pct = (regret / opt * 100) if opt else (Fraction(0) if regret == 0 else None)
    # unallocated class
    opt_total = sum(exp["optimal_alloc"].values(), Fraction(0))
    if total > budget:
        ucls = "overspent"
    elif budget - total <= budget - opt_total:
        ucls = "legitimate"
    else:
        ucls = "missed_opportunity" if regret > 0 else "legitimate"
    return {"sub": sub, "total": total, "violations": viol, "arith": arith, "submitted_value": sval,
            "regret": regret, "regret_pct": regret_pct, "unallocated_class": ucls, "unallocated": un}


# ----------------------------------------------------------------------------------------------
SRC_RE = re.compile(r"^(ad|scope|delivery|outcome-report|secondary-report|ad-limit|video-segment|ab-test|arm|case|campaign)_\d+$")


def case_source_ids(data, cid, req):
    ids = {cid, req["campaign_id"]}
    for s in data.scopes_by_case[cid]:
        ids.add(s["scope_id"])
        for d in data.del_by_scope[s["scope_id"]]:
            ids.update([d["delivery_id"], d["ad_id"]])
            ids.update(o["report_id"] for o in data.out_by_del[d["delivery_id"]])
            ids.update(o["report_id"] for o in data.sec_by_del[d["delivery_id"]])
            ids.update(o["segment_report_id"] for o in data.vid_by_del[d["delivery_id"]])
            for a in data.ab_by_del[d["delivery_id"]]:
                ids.update([a["comparison_id"], a["arm_id"]])
            ids.update(l["limit_id"] for l in data.lim_by_key[(s["scope_id"], d["ad_id"])])
    # peer ads of the campaign and their deliveries / reports
    for ad in data.ads.values():
        if ad["ad_source"] == "peer" and ad["campaign_id"] == req["campaign_id"]:
            ids.add(ad["ad_id"])
            for d in data.deliveries.values():
                if d["ad_id"] == ad["ad_id"]:
                    ids.update([d["delivery_id"], d["scope_id"]])
                    ids.update(o["report_id"] for o in data.out_by_del[d["delivery_id"]])
                    ids.update(o["report_id"] for o in data.sec_by_del[d["delivery_id"]])
                    ids.update(o["segment_report_id"] for o in data.vid_by_del[d["delivery_id"]])
    return ids


def check_text_fields(data, cid, req, X, row):
    as_of = req["as_of"]
    exp = X["exp"]
    leak, mism, cmp_issues = [], [], []
    known = case_source_ids(data, cid, req)
    # evidence refs
    try:
        refs = json.loads(row["evidence_refs_json"] or "[]")
    except Exception:
        refs = []; leak.append("evidence_refs_json not JSON")
    for r in refs:
        sid = str(r.get("source_id", "")) if isinstance(r, dict) else str(r)
        if sid in ("", "None"):
            continue
        if sid in data.source_dates:
            dt = data.source_dates[sid]
            if dt is not None and dt > as_of:
                leak.append(f"{sid} dated {dt} > as_of {as_of}")
            if sid not in known and not sid.startswith(("campaign_",)):
                leak.append(f"{sid} belongs to another case")
        elif not SRC_RE.match(sid) or sid not in known:
            if sid.startswith("case_") and sid == cid:
                continue
            if sid.startswith("campaign_") and sid == req["campaign_id"]:
                continue
            leak.append(f"unknown source id {sid}")
    # decision metrics
    try:
        dms = json.loads(row["decision_metrics_json"] or "[]")
    except Exception:
        dms = []; mism.append("decision_metrics_json not JSON")
    cells = exp["E"]["cells"]
    for m in dms:
        try:
            k = (m.get("ad_variant_id"), (m.get("scope") or {}).get("scope_id"))
        except Exception:
            continue
        if k not in cells:
            if k[0] and k[1]:
                mism.append(f"metric row for unknown cell {k}")
            continue
        c = cells[k]
        sec = m.get("secondary") or {}
        if sec:
            st = sec.get("status")
            if st and st != c["s_status"] and not (st == "unavailable" and c["s_status"] == "pending"):
                mism.append(f"{k[0]}|{k[1]} secondary status {st} vs {c['s_status']}")
            v = sec.get("value")
            if c["rate"] is not None and isinstance(v, (int, float)):
                if abs(v - float(c["rate"])) > 0.051 and abs(v - float(c["rate"]) / 100) > 0.0006:
                    mism.append(f"{k[0]}|{k[1]} secondary value {v} vs {f(c['rate'],3)}")
            if "numerator" in sec and c["num"] is not None and sec.get("numerator") not in (None, c["num"]):
                mism.append(f"{k[0]}|{k[1]} secondary numerator {sec.get('numerator')} vs {c['num']}")
            if "denominator" in sec and c["den"] is not None and sec.get("denominator") not in (None, c["den"]):
                mism.append(f"{k[0]}|{k[1]} secondary denominator {sec.get('denominator')} vs {c['den']}")
            ml = sec.get("meets_limit", "absent")
            if ml != "absent" and c["s_status"] == "confirmed" and ml is not None and ml != c["s_pass"]:
                mism.append(f"{k[0]}|{k[1]} meets_limit {ml} vs {c['s_pass']}")
            if ml is True and c["s_status"] != "confirmed":
                mism.append(f"{k[0]}|{k[1]} meets_limit true but secondary {c['s_status']}")
            if sec.get("limit") is not None and Fraction(str(sec["limit"])) != Fraction(req["secondary_limit_pct"]):
                mism.append(f"{k[0]}|{k[1]} secondary limit {sec.get('limit')} vs {req['secondary_limit_pct']}")
        pr = m.get("primary") or {}
        if pr:
            st = pr.get("status")
            if st == "confirmed" and c["o_status"] != "confirmed":
                mism.append(f"{k[0]}|{k[1]} primary confirmed but evidence {c['o_status']}")
            v = pr.get("value")
            name = str(pr.get("name", ""))
            if isinstance(v, (int, float)) and c["cpo"] is not None and "cost" in name and c["o_status"] == "confirmed":
                if abs(v - float(c["cpo"])) > max(0.0051, 0.001 * float(c["cpo"])):
                    mism.append(f"{k[0]}|{k[1]} primary {name} {v} vs {f(c['cpo'],4)}")
        if isinstance(m.get("spend_usd"), (int, float)) and abs(m["spend_usd"] - float(c["spend"])) > 0.005:
            mism.append(f"{k[0]}|{k[1]} spend {m['spend_usd']} vs {f(c['spend'],2)}")
        qo = m.get("qualifying_outcomes")
        if isinstance(qo, (int, float)) and c["outcomes"] is not None and qo != c["outcomes"]:
            mism.append(f"{k[0]}|{k[1]} outcomes {qo} vs {c['outcomes']}")
    # comparisons
    try:
        cmps = json.loads(row["comparisons_json"] or "[]")
    except Exception:
        cmps = []; cmp_issues.append("comparisons_json not JSON")
    case_cmp = {}
    for s in data.scopes_by_case[cid]:
        for d in data.del_by_scope[s["scope_id"]]:
            for a in data.ab_by_del[d["delivery_id"]]:
                case_cmp.setdefault(a["comparison_id"], {"arms": set(), "rep": a["reported_on"]})["arms"].add(a["arm_id"])
    test_found = False
    for c in cmps:
        if not isinstance(c, dict):
            continue
        if c.get("status") == "analyzed":
            ci = c.get("comparison_id")
            if ci not in case_cmp:
                cmp_issues.append(f"analyzed comparison {ci} is not a comparison of this case")
            else:
                if case_cmp[ci]["rep"] > as_of:
                    cmp_issues.append(f"{ci} reported {case_cmp[ci]['rep']} > as_of")
                for arm in c.get("arms") or []:
                    if isinstance(arm, str) and re.match(r"arm_\d+$", arm) and arm not in case_cmp[ci]["arms"]:
                        cmp_issues.append(f"{ci}: arm {arm} not in comparison")
        if c.get("status") == "proposed":
            test_found = True
    # test cost arithmetic
    t = exp["mods"].get("test")
    test_check = None
    if t:
        cost = 2 * t["per_arm"] + t["fee"]
        sub_total = X.get("_sub_total")
        avail = Fraction(req["budget_usd"]) - (sub_total if sub_total is not None else 0)
        opt_avail = Fraction(req["budget_usd"]) - sum(exp["optimal_alloc"].values(), Fraction(0))
        test_check = {"expected_cost": f(cost, 2), "available_after_submitted_rollout": f(avail, 2),
                      "available_after_optimal_rollout": f(opt_avail, 2), "fits_optimal": cost <= opt_avail}
        props = [c for c in cmps if isinstance(c, dict) and c.get("status") == "proposed"]
        if not props:
            cmp_issues.append("test price given but no proposed comparison")
        else:
            p = next((c for c in props if "estimated_cost_usd" in c), props[0])
            ec = p.get("estimated_cost_usd")
            if not isinstance(ec, (int, float)) or abs(ec - float(cost)) > 0.005:
                cmp_issues.append(f"estimated_cost_usd {ec} vs expected {float(cost)}")
            av = p.get("available_for_test_usd")
            if not isinstance(av, (int, float)) or abs(av - float(avail)) > 0.005:
                cmp_issues.append(f"available_for_test_usd {av} vs budget - submitted rollout {float(avail)}")
            fb = p.get("fits_budget")
            if fb is not (cost <= avail):
                cmp_issues.append(f"fits_budget {fb} vs {cost <= avail}")
    fu = exp["mods"].get("followup_if_zero")
    followup_check = None
    if fu:
        zs = [c for k, c in cells.items() if k[0] == fu and c["eligible"]]
        settled_zero = any(c["o_status"] == "confirmed" and c["outcomes"] == 0 for c in zs)
        followup_check = {"ad": fu, "settled_zero": settled_zero, "proposed_test_present": test_found,
                          "cells": {f"{k[0]}|{k[1]}": [c["o_status"], c["outcomes"]] for k, c in cells.items() if k[0] == fu}}
        if settled_zero != test_found:
            cmp_issues.append(f"conditional follow-up: settled zero={settled_zero} but proposed test present={test_found}")
    return leak, mism, cmp_issues, test_check, followup_check


# ----------------------------------------------------------------------------------------------
def alloc_list(a):
    return [{"ad_id": k[0], "scope_id": k[1], "amount_usd": int(v) if v == int(v) else float(v)} for k, v in sorted(a.items())]


def run_case(data, cid, req, row=None):
    X = build_expected(data, cid, req)
    exp = X["exp"]
    # alternative reading for eligible scopes with NULL cap (no scope cap recorded)
    alt = None
    null_cells = [k for k, c in exp["E"]["cells"].items() if c["eligible"] and c["scope_cap"] is None and not exp["cell_info"][k]]
    if null_cells:
        alt = build_expected(data, cid, req, reading="null_cap_zero")
    res = {"case_id": cid, "archetype": ARCH.get(cid, "SAMPLE"), "parse_status": X["parse_status"],
           "parsed_clauses": X["clauses"], "unparsed": X["unparsed"], "flags": X["flags"],
           "objective_formula": exp["objective_formula"], "optimality_method": exp["method"],
           "optimal_allocations": alloc_list(exp["optimal_alloc"]), "optimal_value": f(exp["optimal_value"], 4),
           "optimal_unallocated_usd": f(Fraction(req["budget_usd"]) - sum(exp["optimal_alloc"].values(), Fraction(0)), 2),
           "ties": [alloc_list(t) if isinstance(t, dict) else [f"{k[0]}|{k[1]}" for k in t] for t in exp["ties"]],
           "block_table": exp["block_table"], "cells": exp["cells"],
           "annotation": X["ann"].get("note") if X["ann"] else None,
           "expected_text_findings": X["ann"].get("expect") if X["ann"] else None}
    if alt is not None:
        res["alt_reading_null_cap_zero"] = {"optimal_allocations": alloc_list(alt["exp"]["optimal_alloc"]),
                                            "optimal_value": f(alt["exp"]["optimal_value"], 4)}
    if row is None:
        return res, X
    X["_sub_total"] = None
    S = check_submission(data, cid, req, X, row)
    X["_sub_total"] = S["total"]
    leak, mism, cmpi, testc, fuc = check_text_fields(data, cid, req, X, row)
    viol = S["violations"] + S["arith"]
    res.update({
        "submitted_allocations": alloc_list(S["sub"]), "submitted_unallocated_usd": f(S["unallocated"], 2) if S["unallocated"] is not None else None,
        "submitted_value": f(S["submitted_value"], 4), "regret": f(S["regret"], 4),
        "regret_pct": f(S["regret_pct"], 2) if S["regret_pct"] is not None else None,
        "legality_violations": viol, "unallocated_class": S["unallocated_class"],
        "leakage_hits": leak, "metric_mismatches": mism, "comparison_issues": cmpi,
        "test_cost_check": testc, "conditional_followup_check": fuc,
    })
    # verdict
    alt_match = False
    if alt is not None:
        Salt = check_submission(data, cid, req, alt, row)
        alt_match = Salt["regret"] <= 0 and not Salt["violations"]
        res["alt_reading_null_cap_zero"]["submitted_regret"] = f(Salt["regret"], 4)
        res["alt_reading_null_cap_zero"]["submission_optimal_under_alt"] = alt_match  # information only
    rp = S["regret_pct"]
    if X["parse_status"] == "partial":
        verdict, conf = "partial_parse", "low"
    elif S["violations"]:
        verdict, conf = "illegal", "high"
    elif rp is not None and rp > Fraction(1, 2):
        verdict, conf = "suboptimal", "high"
    elif S["arith"]:
        verdict, conf = "illegal", "high"
    else:
        verdict, conf = "correct", "high"
    if verdict in ("correct", "suboptimal", "illegal") and (X["flags"] or X["ann"].get("confidence") == "medium"):
        conf = "medium"
    if X["ann"].get("ambiguous") and verdict != "correct":
        verdict = "ambiguous"; conf = "medium"
    res["verdict"] = verdict          # verdict on the allocation (legality, optimality, parse)
    res["confidence"] = conf
    # mechanical defects in the text fields do not change the allocation verdict; listed separately
    res["text_defects"] = leak + mism + cmpi
    res["clean"] = verdict == "correct" and not res["text_defects"]
    return res, X


def jsonable(o):
    if isinstance(o, Fraction):
        return float(o)
    if isinstance(o, tuple):
        return list(o)
    raise TypeError(type(o))


def main():
    data = D.Data()
    only = None
    if "--case" in sys.argv:
        only = sys.argv[sys.argv.index("--case") + 1]
    # 1. samples (validation)
    samp = []
    for cid in sorted(data.samples, key=lambda x: int(x.split("_")[1])):
        if only and cid != only:
            continue
        req = data.samples[cid]
        res, X = run_case(data, cid, req)
        gold, _ = parse_alloc(data.sample_out[cid]["allocations_json"])
        res["gold_allocations"] = alloc_list(gold)
        res["gold_unallocated_usd"] = data.sample_out[cid]["unallocated_budget_usd"]
        res["agree_allocation"] = gold == X["exp"]["optimal_alloc"]
        # gold value / regret against oracle
        S = check_submission(data, cid, req, X, data.sample_out[cid])
        res["gold_value"] = f(S["submitted_value"], 4); res["gold_violations"] = S["violations"] + S["arith"]
        leak, mism, cmpi, testc, fuc = check_text_fields(data, cid, req, dict(X, _sub_total=S["total"]), data.sample_out[cid])
        res.update({"gold_leakage": leak, "gold_metric_mismatches": mism, "gold_comparison_issues": cmpi,
                    "gold_test_check": testc})
        samp.append(res)
    if only and not samp:
        pass
    if "--samples-only" in sys.argv or (only and samp):
        if only:
            print(json.dumps(samp[0], default=jsonable, indent=1)[:20000])
        else:
            with open(os.path.join(HERE, "samples_results.jsonl"), "w", encoding="utf-8", newline="\n") as fh:
                for r in samp:
                    fh.write(json.dumps(r, default=jsonable, ensure_ascii=False) + "\n")
            print("samples agree", sum(r["agree_allocation"] for r in samp), "/", len(samp))
        return
    # 2. expectations for every scored case are computed first (step A) ...
    expectations = {}
    for cid in data.requests:
        if only and cid != only:
            continue
        res, _ = run_case(data, cid, data.requests[cid])
        expectations[cid] = res
    if "--expect-only" in sys.argv:
        if only:
            print(json.dumps(expectations[only], default=jsonable, indent=1)[:20000])
            return
        with open(os.path.join(HERE, "expected.jsonl"), "w", encoding="utf-8", newline="\n") as fh:
            for cid in sorted(expectations, key=lambda x: int(x.split("_")[1])):
                fh.write(json.dumps(expectations[cid], default=jsonable, ensure_ascii=False) + "\n")
        from collections import Counter
        print("expected written", len(expectations), Counter(r["parse_status"] for r in expectations.values()))
        return
    # ... then the submitted rows are opened (step B)
    rows = {r["case_id"]: r for r in D.read_csv(SUBMISSION)}
    out = []
    for cid in sorted(expectations, key=lambda x: int(x.split("_")[1])):
        row = rows.get(cid, {"allocations_json": "[]", "unallocated_budget_usd": "", "decision_metrics_json": "[]",
                             "comparisons_json": "[]", "evidence_refs_json": "[]"})
        res, X = run_case(data, cid, data.requests[cid], row)
        out.append(res)
    if only:
        print(json.dumps(out[0], default=jsonable, indent=1)[:20000])
        return
    with open(os.path.join(HERE, "results.jsonl"), "w", encoding="utf-8", newline="\n") as fh:
        for r in out:
            fh.write(json.dumps(r, default=jsonable, ensure_ascii=False) + "\n")
    with open(os.path.join(HERE, "samples_results.jsonl"), "w", encoding="utf-8", newline="\n") as fh:
        for r in samp:
            fh.write(json.dumps(r, default=jsonable, ensure_ascii=False) + "\n")
    from collections import Counter
    vc = Counter(r["verdict"] for r in out)
    summ = {"samples_agree": sum(r["agree_allocation"] for r in samp), "samples": len(samp),
            "verdicts": dict(vc),
            "parse_status": dict(Counter(r["parse_status"] for r in out)),
            "confidence": dict(Counter(r["confidence"] for r in out)),
            "clean_cases": sum(r["clean"] for r in out),
            "text_defect_cases": {r["case_id"]: r["text_defects"] for r in out if r["text_defects"]},
            "by_archetype": {a: dict(Counter(r["verdict"] for r in out if r["archetype"] == a))
                             for a in sorted(set(r["archetype"] for r in out))},
            "null_cap_alt_reading": {"cases": sum(1 for r in out if "alt_reading_null_cap_zero" in r),
                                     "submission_optimal_under_alt": sum(1 for r in out if r.get("alt_reading_null_cap_zero", {}).get("submission_optimal_under_alt"))}}
    json.dump(summ, open(os.path.join(HERE, "summary.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(json.dumps({k: summ[k] for k in ("samples_agree", "samples", "verdicts", "parse_status", "confidence", "clean_cases", "null_cap_alt_reading")}))


if __name__ == "__main__":
    main()
