"""Analysis of the ScaleDown advisor ablation (advisor on vs off, 2 repeats each).

Reads only:  M/runs/abl-{on,off}-{1,2}-{s,d}/ (cases, traces, evaluation.json),
             M/runs/b0-full-muse-01/output.csv, M/dataset/sample_output.csv,
             M/analysis/raw/{archetype_labels,request_flags}.json, ablation/dev_cases.json.
Writes:      ablation/metrics.json; prints markdown tables to stdout.
Run:         M/code/.venv/Scripts/python.exe analyze_ablation.py > tables.md
"""
from __future__ import annotations

import csv
import json
import random
import re
import statistics as st
from collections import Counter, defaultdict
from pathlib import Path

M = Path("C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26")
A = Path(__file__).resolve().parent
RUNS = M / "runs"
ARMS, REPS, PARTS = ("on", "off"), (1, 2), ("s", "d")
# Price table of configs/muse-ember.toml (inherited from config.example.toml); NOT verified.
P_IN, P_CACHED, P_OUT = 0.10, 0.01, 0.50
FACETS = ["allocation_split", "comparison_review", "proposed_test", "test_cost_timing", "creative_element",
          "peer_reference", "shared_cap", "block_reservation", "minimum_evidence", "net_value", "creative_brief"]
# Heuristic truth for each facet from the repository's own request flags (analysis/raw/request_flags.json).
FLAG_TRUTH = {
    "comparison_review": {"completed_ab"}, "proposed_test": {"propose_test"},
    "test_cost_timing": {"test_pricing", "test_deadline"}, "creative_element": {"creative_detail"},
    "peer_reference": {"peer_benchmark", "ref_extract"}, "shared_cap": {"shared_cap"},
    "block_reservation": {"block_alternative", "stock_or_slot_limit"}, "minimum_evidence": {"min_evidence"},
    "net_value": {"net_value_math"}, "creative_brief": {"new_creative_brief"},
}
# Observable agent action that a facet hint could trigger.
FACET_ACTION = {
    "creative_element": "inspect_media", "peer_reference": "view:peers", "comparison_review": "view:comparison",
    "proposed_test": "plan_test", "test_cost_timing": "plan_test", "shared_cap": "ob:GroupCap",
    "block_reservation": "ob:IndivisibleBlock", "minimum_evidence": "ob:MinConfirmedOutcomes",
    "net_value": "ob:PositiveNetValueRequired",
}
ID_RE = re.compile(r"\b((?!case_)(?!campaign_)[a-z][a-z-]*_\d+)\b")


def run_id(arm, rep, part):
    return f"abl-{arm}-{rep}-{part}"


def alloc_of(row):
    if not row:
        return None
    try:
        al = json.loads(row["allocations_json"] or "[]")
        cells = {}
        for a in al:
            k = (a["ad_variant_id"], json.dumps(a.get("scope"), sort_keys=True))
            cells[k] = cells.get(k, 0.0) + float(a["allocation_usd"])
        return {"cells": cells, "unalloc": float(row["unallocated_budget_usd"] or 0)}
    except (ValueError, KeyError, TypeError):
        return None


def same_alloc(x, y):
    """Same funded cells, each amount within $1, unallocated within $1."""
    if x is None or y is None:
        return None
    cx = {k: v for k, v in x["cells"].items() if v > 0}
    cy = {k: v for k, v in y["cells"].items() if v > 0}
    return (set(cx) == set(cy) and all(abs(cx[k] - cy[k]) <= 1 for k in cx)
            and abs(x["unalloc"] - y["unalloc"]) <= 1)


def same_cells(x, y):
    if x is None or y is None:
        return None
    cx = {k: v for k, v in x["cells"].items() if v > 0}
    cy = {k: v for k, v in y["cells"].items() if v > 0}
    return set(cx) == set(cy) and all(abs(cx[k] - cy[k]) <= 1 for k in cx)


def same_unalloc(x, y):
    return None if x is None or y is None else abs(x["unalloc"] - y["unalloc"]) <= 1


def read_csv_rows(p):
    with open(p, encoding="utf-8", newline="") as f:
        return {r["case_id"]: r for r in csv.DictReader(f)}


def pct(xs, q):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    i = (len(xs) - 1) * q
    lo, hi = int(i), min(int(i) + 1, len(xs) - 1)
    return round(xs[lo] + (xs[hi] - xs[lo]) * (i - lo), 3)


def mean(xs):
    xs = [float(x) for x in xs if x is not None]
    return round(st.mean(xs), 4) if xs else None


def perm_test(diffs, n=20000, seed=0):
    """Paired sign-flip permutation test, two-sided, on the mean of per-case differences."""
    d = [x for x in diffs if x is not None]
    if not d:
        return None
    obs = abs(sum(d) / len(d))
    if obs == 0:
        return 1.0
    rng = random.Random(seed)
    hit = 0
    for _ in range(n):
        s = sum(x if rng.random() < 0.5 else -x for x in d) / len(d)
        if abs(s) >= obs - 1e-12:
            hit += 1
    return round((hit + 1) / (n + 1), 4)


def load_case(rid, cid):
    cj = json.loads((RUNS / rid / "cases" / f"{cid}.json").read_text(encoding="utf-8"))
    det = cj.get("detail") or {}
    ev = [json.loads(l) for l in (RUNS / rid / "traces" / f"{cid}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    last_att = max((e.get("attempt", 1) for e in ev), default=1)
    starts = [e for e in ev if e.get("kind") == "start"]
    adv_events = [e.get("advisor") or {} for e in starts]
    adv = adv_events[-1] if adv_events else {}
    msgs = [e for e in ev if e.get("kind") == "message"]
    from datetime import datetime
    cs = [e for e in ev if e.get("event") == "case_start" and e.get("attempt", 1) == last_att]
    ss = [e for e in starts if e.get("attempt", 1) == last_att]
    pre_model_s = ((datetime.fromisoformat(ss[0]["ts"]) - datetime.fromisoformat(cs[0]["ts"])).total_seconds()
                   if cs and ss else None)
    hint_lines = [line for m in msgs for c in (m.get("content") or []) for line in str(c).splitlines()
                  if line.startswith("ADVISORY FACETS")]
    usage = Counter()
    for e in ev:
        if e.get("kind") == "assistant":
            u = e.get("usage") or {}
            usage["calls"] += 1
            for k in ("input_tokens", "cached_input_tokens", "output_tokens"):
                usage[k] += int(u.get(k) or 0)
            usage["cost_recorded"] += float(u.get("cost_usd") or 0)
    lev = [e for e in ev if e.get("attempt", 1) == last_att]
    first_tools, actions, views, retrieved = None, Counter(), set(), set()
    tool_seq = []
    for e in lev:
        if e.get("kind") == "assistant" and e.get("tool_calls"):
            names = [c["name"] for c in e["tool_calls"]]
            if first_tools is None:
                first_tools = names
            for c in e["tool_calls"]:
                tool_seq.append(c["name"])
                actions[c["name"]] += 1
                args = c.get("arguments") if isinstance(c.get("arguments"), dict) else {}
                if c["name"] == "get_evidence" and args.get("view"):
                    actions["view:" + str(args["view"])] += 1
                    views.add(str(args["view"]))
        if e.get("kind") == "tool":
            if e.get("name") == "get_evidence" and e.get("ok"):
                retrieved |= set(ID_RE.findall(json.dumps(e.get("result"))))
            if e.get("name") == "register_obligations":
                for r in (e.get("result") or {}).get("results") or []:
                    if r.get("type"):
                        actions["ob:" + r["type"]] += 1
    row = cj.get("row")
    cited = set()
    if row:
        try:
            cited = {r.get("source_id") for r in json.loads(row.get("evidence_refs_json") or "[]") if r.get("source_id")}
        except ValueError:
            pass
    cited_tables = {re.sub(r"_\d+$", "", c) for c in cited}
    return {
        "status": cj.get("status"), "attempts": cj.get("attempts"), "wall_s": cj.get("wall_s"),
        "agent_latency_s": det.get("latency_s"), "turns": det.get("turns"), "tool_calls": det.get("tool_calls"),
        "corrections": det.get("corrections"), "recovered": det.get("recovered"), "submits": det.get("submits"),
        "alloc": alloc_of(row), "pre_model_s": pre_model_s,
        "advisor_present": bool(adv), "advisor_called": bool(adv) and ("facets" in adv or "error" in adv),
        "advisor_error": adv.get("error"), "advisor_latency_s": adv.get("latency_s"), "advisor_cached": adv.get("cached"),
        "facets": adv.get("facets") or {}, "suggested_tool": (adv.get("suggested_tool") or {}).get("name"),
        "hint_line": hint_lines[0] if hint_lines else None,
        "hinted": sorted(k for k, v in (adv.get("facets") or {}).items() if v and v >= 0.6) if (adv and not adv.get("error")) else [],
        "first_tools": first_tools or [], "tool_seq": tool_seq, "actions": dict(actions),
        "views": sorted(views), "retrieved_ids": len(retrieved), "cited_ids": len(cited),
        "cited_tables": len(cited_tables), "cited_not_retrieved": len(cited - retrieved),
        "usage": dict(usage),
        "cost_table": (usage["input_tokens"] - usage["cached_input_tokens"]) * P_IN / 1e6
        + usage["cached_input_tokens"] * P_CACHED / 1e6 + usage["output_tokens"] * P_OUT / 1e6,
        "mentions_advisory": any(("advisory" in (str(e.get("content")) + str(e.get("reasoning"))).lower()
                                  or "facet" in (str(e.get("content")) + str(e.get("reasoning"))).lower())
                                 for e in ev if e.get("kind") == "assistant"),
    }


def advisor_usage(rid):
    """ScaleDown usage of a run from usage.json (per_model) and usage_records.jsonl when present."""
    out = {"calls": 0, "errors": 0, "input_tokens": 0, "cost_usd": 0.0}
    p = RUNS / rid / "usage.json"
    if p.is_file():
        u = json.loads(p.read_text(encoding="utf-8"))
        for k, v in (u.get("per_model") or {}).items():
            if k.startswith("scaledown"):
                for f in out:
                    out[f] += v.get(f, 0) or 0
    return out


def main():
    dev = json.loads((A / "dev_cases.json").read_text(encoding="utf-8"))
    labels = json.loads((M / "analysis/raw/archetype_labels.json").read_text(encoding="utf-8"))
    flags = json.loads((M / "analysis/raw/request_flags.json").read_text(encoding="utf-8"))
    samples = list(read_csv_rows(M / "dataset/sample_output.csv"))
    worked = {c: alloc_of(r) for c, r in read_csv_rows(M / "dataset/sample_output.csv").items()}
    b0 = {c: alloc_of(r) for c, r in read_csv_rows(RUNS / "b0-full-muse-01/output.csv").items()}
    cases = {"s": samples, "d": dev["cases"]}
    hold = set(json.loads((A.parent / "split.json").read_text(encoding="utf-8"))["holdout"])
    assert not (set(dev["cases"]) & hold), "holdout case in dev list"

    D = {}  # (arm, rep, part, cid) -> record
    for arm in ARMS:
        for rep in REPS:
            for part in PARTS:
                for cid in cases[part]:
                    try:
                        D[(arm, rep, part, cid)] = load_case(run_id(arm, rep, part), cid)
                    except FileNotFoundError:
                        D[(arm, rep, part, cid)] = None

    def ref(part, cid):
        return worked.get(cid) if part == "s" else b0.get(cid)

    def truth(part, cid):
        fl = set((flags["SAMPLE"] if part == "s" else flags["SCORED"]).get(cid, []))
        return {f for f, fs in FLAG_TRUTH.items() if fl & fs} | {"allocation_split"}

    # ---------- per-run metrics ----------
    per_run = {}
    for arm in ARMS:
        for rep in REPS:
            for part in PARTS:
                rid = run_id(arm, rep, part)
                recs = [(cid, D[(arm, rep, part, cid)]) for cid in cases[part]]
                ok = [(c, r) for c, r in recs if r]
                ev = RUNS / rid / "evaluation.json"
                verd = Counter(x.get("verdict") for x in json.loads(ev.read_text(encoding="utf-8"))) if ev.is_file() else {}
                runj = RUNS / rid / "run.json"
                per_run[rid] = {
                    "cases": len(recs), "missing": sum(1 for _, r in recs if r is None),
                    "accepted": sum(1 for _, r in ok if r["status"] == "accepted"),
                    "attempts_gt1": sum(1 for _, r in ok if (r["attempts"] or 1) > 1),
                    "match_ref": mean([same_alloc(r["alloc"], ref(part, c)) for c, r in ok]),
                    "match_ref_cells": mean([same_cells(r["alloc"], ref(part, c)) for c, r in ok]),
                    "match_ref_unalloc": mean([same_unalloc(r["alloc"], ref(part, c)) for c, r in ok]),
                    "evaluator_verdicts": dict(verd),
                    "corrections_mean": mean([r["corrections"] for _, r in ok]),
                    "cases_with_correction": sum(1 for _, r in ok if (r["corrections"] or 0) > 0),
                    "recovered": sum(1 for _, r in ok if r["recovered"]),
                    "turns_mean": mean([r["turns"] for _, r in ok]),
                    "tool_calls_mean": mean([r["tool_calls"] for _, r in ok]),
                    "model_calls": sum(r["usage"].get("calls", 0) for _, r in ok),
                    "input_tokens": sum(r["usage"].get("input_tokens", 0) for _, r in ok),
                    "cached_input_tokens": sum(r["usage"].get("cached_input_tokens", 0) for _, r in ok),
                    "output_tokens": sum(r["usage"].get("output_tokens", 0) for _, r in ok),
                    "primary_cost_recorded_usd": round(sum(r["usage"].get("cost_recorded", 0) for _, r in ok), 5),
                    "primary_cost_table_usd": round(sum(r["cost_table"] for _, r in ok), 5),
                    "latency_p50_s": pct([r["wall_s"] for _, r in ok], 0.5),
                    "latency_p95_s": pct([r["wall_s"] for _, r in ok], 0.95),
                    "views_mean": mean([len(r["views"]) for _, r in ok]),
                    "retrieved_ids_mean": mean([r["retrieved_ids"] for _, r in ok]),
                    "cited_ids_mean": mean([r["cited_ids"] for _, r in ok]),
                    "cited_tables_mean": mean([r["cited_tables"] for _, r in ok]),
                    "advisor_called_cases": sum(1 for _, r in ok if r["advisor_called"]),
                    "advisor_errors": sum(1 for _, r in ok if r["advisor_error"]),
                    "hint_shown_cases": sum(1 for _, r in ok if r["hint_line"]),
                    "advisor_latency_p50_s": pct([r["advisor_latency_s"] for _, r in ok if r["advisor_called"]], 0.5),
                    "advisor_latency_p95_s": pct([r["advisor_latency_s"] for _, r in ok if r["advisor_called"]], 0.95),
                    "advisor_usage": advisor_usage(rid),
                    "agent_mentions_advisory": sum(1 for _, r in ok if r["mentions_advisory"]),
                    "run_wall_s": (json.loads(runj.read_text(encoding="utf-8")).get("wall_s") if runj.is_file() else None),
                }

    # ---------- per-arm (s+d combined) ----------
    def comb(arm, rep):
        return [(part, cid, D[(arm, rep, part, cid)]) for part in PARTS for cid in cases[part]]

    per_arm_rep = {}
    for arm in ARMS:
        for rep in REPS:
            rs = [(p, c, r) for p, c, r in comb(arm, rep) if r]
            per_arm_rep[f"{arm}-{rep}"] = {
                "accepted": sum(1 for *_, r in rs if r["status"] == "accepted"),
                "samples_match_worked": mean([same_alloc(r["alloc"], worked.get(c)) for p, c, r in rs if p == "s"]),
                "samples_cells_match": mean([same_cells(r["alloc"], worked.get(c)) for p, c, r in rs if p == "s"]),
                "samples_unalloc_match": mean([same_unalloc(r["alloc"], worked.get(c)) for p, c, r in rs if p == "s"]),
                "dev_agree_b0": mean([same_alloc(r["alloc"], b0.get(c)) for p, c, r in rs if p == "d"]),
                "corrections_per_case": mean([r["corrections"] for *_, r in rs]),
                "cases_with_correction": sum(1 for *_, r in rs if (r["corrections"] or 0) > 0),
                "model_calls_per_case": mean([r["usage"].get("calls") for *_, r in rs]),
                "input_tokens_per_case": mean([r["usage"].get("input_tokens") for *_, r in rs]),
                "cached_tokens_per_case": mean([r["usage"].get("cached_input_tokens") for *_, r in rs]),
                "output_tokens_per_case": mean([r["usage"].get("output_tokens") for *_, r in rs]),
                "primary_cost_per_case_usd": mean([r["usage"].get("cost_recorded") for *_, r in rs]),
                "primary_cost_total_usd": round(sum(r["usage"].get("cost_recorded", 0) for *_, r in rs), 5),
                "latency_p50_s": pct([r["wall_s"] for *_, r in rs], 0.5),
                "latency_p95_s": pct([r["wall_s"] for *_, r in rs], 0.95),
                "tool_calls_per_case": mean([r["tool_calls"] for *_, r in rs]),
                "pre_model_wait_p50_s": pct([r["pre_model_s"] for *_, r in rs], 0.5),
                "pre_model_wait_p95_s": pct([r["pre_model_s"] for *_, r in rs], 0.95),
                "views_per_case": mean([len(r["views"]) for *_, r in rs]),
                "retrieved_ids_per_case": mean([r["retrieved_ids"] for *_, r in rs]),
                "cited_ids_per_case": mean([r["cited_ids"] for *_, r in rs]),
                "cited_tables_per_case": mean([r["cited_tables"] for *_, r in rs]),
            }

    # ---------- stability and cross-arm agreement (allocation) ----------
    def agree(a1, r1, a2, r2, part=None):
        xs = []
        for p in PARTS if part is None else (part,):
            for c in cases[p]:
                x, y = D[(a1, r1, p, c)], D[(a2, r2, p, c)]
                if x and y:
                    xs.append(same_alloc(x["alloc"], y["alloc"]))
        return mean(xs)

    agreement = {
        "within_on (on1 vs on2)": agree("on", 1, "on", 2), "within_off (off1 vs off2)": agree("off", 1, "off", 2),
        "across on1 vs off1": agree("on", 1, "off", 1), "across on2 vs off2": agree("on", 2, "off", 2),
        "across on1 vs off2": agree("on", 1, "off", 2), "across on2 vs off1": agree("on", 2, "off", 1),
    }
    agreement_dev = {k: v for k, v in {
        "within_on": agree("on", 1, "on", 2, "d"), "within_off": agree("off", 1, "off", 2, "d"),
        "across_same_rep_mean": mean([agree("on", 1, "off", 1, "d"), agree("on", 2, "off", 2, "d")])}.items()}

    # ---------- paired tests (per case: mean of 2 repeats, on minus off) ----------
    def val(metric, r, part, cid):
        if r is None:
            return None
        if metric == "correct":
            return float(same_alloc(r["alloc"], ref(part, cid)) or 0)
        if metric == "corrections":
            return r["corrections"]
        if metric == "input_tokens":
            return r["usage"].get("input_tokens")
        if metric == "output_tokens":
            return r["usage"].get("output_tokens")
        if metric == "model_calls":
            return r["usage"].get("calls")
        if metric == "cost":
            return r["usage"].get("cost_recorded")
        if metric == "latency":
            return r["wall_s"]
        if metric == "pre_model_s":
            return r["pre_model_s"]
        if metric == "tool_calls":
            return r["tool_calls"]
        if metric == "retrieved_ids":
            return r["retrieved_ids"]
        if metric == "cited_ids":
            return r["cited_ids"]
        raise KeyError(metric)

    paired = {}
    for metric in ("correct", "corrections", "model_calls", "input_tokens", "output_tokens", "cost", "latency",
                   "pre_model_s", "tool_calls", "retrieved_ids", "cited_ids"):
        arm_d, noise_d, single_arm_d = [], [], []
        for p in PARTS:
            for c in cases[p]:
                v = {(a, k): val(metric, D[(a, k, p, c)], p, c) for a in ARMS for k in REPS}
                if any(x is None for x in v.values()):
                    continue
                arm_d.append((v["on", 1] + v["on", 2]) / 2 - (v["off", 1] + v["off", 2]) / 2)
                # same-size contrasts: arm (on_k - off_k) vs repeat (rep1 - rep2 within arm)
                single_arm_d.append(((v["on", 1] - v["off", 1]) + (v["on", 2] - v["off", 2])) / 2)
                noise_d.append(((v["on", 1] - v["on", 2]) + (v["off", 1] - v["off", 2])) / 2)
        n = len(arm_d)
        paired[metric] = {
            "n_cases": n,
            "mean_on_minus_off": round(sum(arm_d) / n, 5) if n else None,
            "p_perm_on_vs_off": perm_test(arm_d),
            "mean_abs_case_diff_on_vs_off": round(sum(abs(x) for x in single_arm_d) / n, 5) if n else None,
            "mean_rep1_minus_rep2 (noise contrast)": round(sum(noise_d) / n, 5) if n else None,
            "p_perm_rep1_vs_rep2": perm_test(noise_d),
            "mean_abs_case_diff_rep1_vs_rep2": round(sum(abs(x) for x in noise_d) / n, 5) if n else None,
        }

    # ---------- intent classification (on runs) ----------
    fac = {f: Counter() for f in FACETS}
    hint_class = Counter()
    facet_stable = []
    by_arch = defaultdict(lambda: Counter())
    for rep in REPS:
        for p in PARTS:
            for c in cases[p]:
                r = D[("on", rep, p, c)]
                if not r or not r["advisor_called"]:
                    continue
                T = truth(p, c)
                H = set(r["hinted"])
                for f in FACETS:
                    k = ("tp" if f in T else "fp") if f in H else ("fn" if f in T else "tn")
                    fac[f][k] += 1
                for f in H:
                    cls = "irrelevant" if f == "allocation_split" else ("right" if f in T else "wrong")
                    hint_class[cls] += 1
                    if p == "d":
                        by_arch[labels[c]][cls] += 1
                hint_class["missed"] += len((T - {"allocation_split"}) - H)
                hint_class["cases_no_hint"] += 0 if r["hint_line"] else 1
                hint_class["cases"] += 1
                hint_class["cases_with_wrong"] += 1 if any(f not in T for f in H) else 0
    for p in PARTS:
        for c in cases[p]:
            a, b = D[("on", 1, p, c)], D[("on", 2, p, c)]
            if a and b and a["advisor_called"] and b["advisor_called"]:
                facet_stable.append(a["hinted"] == b["hinted"])
    facet_table = {}
    for f in FACETS:
        x = fac[f]
        prec = x["tp"] / (x["tp"] + x["fp"]) if x["tp"] + x["fp"] else None
        rec = x["tp"] / (x["tp"] + x["fn"]) if x["tp"] + x["fn"] else None
        facet_table[f] = {**dict(x), "precision": round(prec, 3) if prec is not None else None,
                          "recall": round(rec, 3) if rec is not None else None}

    # ---------- tool selection ----------
    def needed(p, c):
        fl = set((flags["SAMPLE"] if p == "s" else flags["SCORED"]).get(c, []))
        n = {"get_evidence", "register_obligations", "submit_plan"}
        if fl & {"creative_detail"}:
            n.add("inspect_media")
        if fl & {"propose_test", "test_pricing", "test_deadline"}:
            n.add("plan_test")
        return n

    tool = Counter()
    sugg = Counter()
    first_on, first_off = Counter(), Counter()
    for rep in REPS:
        for p in PARTS:
            for c in cases[p]:
                ron, roff = D[("on", rep, p, c)], D[("off", rep, p, c)]
                if ron and ron["advisor_called"]:
                    s = ron["suggested_tool"]
                    sugg[s] += 1
                    tool["suggestions"] += 1
                    tool["sugg_in_needed"] += s in needed(p, c)
                    tool["sugg_in_first_turn_on"] += s in ron["first_tools"]
                    if roff:
                        tool["sugg_in_first_turn_off"] += s in roff["first_tools"]
                if ron:
                    first_on.update(set(ron["first_tools"]))
                if roff:
                    first_off.update(set(roff["first_tools"]))

    # hint-triggered actions: false-positive hinted facet -> related action in on run, absent in BOTH off runs
    triggered, fp_total, fp_action_on, fp_action_off = [], 0, 0, 0
    for p in PARTS:
        for c in cases[p]:
            T = truth(p, c)
            offs = [D[("off", k, p, c)] for k in REPS]
            for rep in REPS:
                r = D[("on", rep, p, c)]
                if not r:
                    continue
                for f in r["hinted"]:
                    if f in T or f not in FACET_ACTION:
                        continue
                    fp_total += 1
                    act = FACET_ACTION[f]
                    on_did = r["actions"].get(act, 0) > 0
                    off_did = sum(1 for o in offs if o and o["actions"].get(act, 0) > 0)
                    fp_action_on += on_did
                    fp_action_off += off_did / 2
                    if on_did and off_did == 0:
                        triggered.append({"run": run_id("on", rep, p), "case": c, "facet": f, "action": act,
                                          "count": r["actions"].get(act), "hint": r["hint_line"]})
    # also: true-positive hinted facet -> action rate on vs off (does a right hint help?)
    tp_on, tp_off, tp_n = 0, 0.0, 0
    for p in PARTS:
        for c in cases[p]:
            T = truth(p, c)
            for rep in REPS:
                r = D[("on", rep, p, c)]
                o = D[("off", rep, p, c)]
                if not r or not o:
                    continue
                for f in r["hinted"]:
                    if f in T and f in FACET_ACTION:
                        tp_n += 1
                        tp_on += r["actions"].get(FACET_ACTION[f], 0) > 0
                        tp_off += o["actions"].get(FACET_ACTION[f], 0) > 0

    # ---------- trace verification ----------
    verify = {}
    for arm in ARMS:
        for rep in REPS:
            for part in PARTS:
                rid = run_id(arm, rep, part)
                rs = [D[(arm, rep, part, c)] for c in cases[part] if D[(arm, rep, part, c)]]
                verify[rid] = {"cases": len(rs), "advisor_event_present": sum(r["advisor_present"] for r in rs),
                               "advisor_called": sum(r["advisor_called"] for r in rs),
                               "advisor_cached": sum(1 for r in rs if r["advisor_cached"]),
                               "hint_in_prompt": sum(1 for r in rs if r["hint_line"]),
                               "scaledown_usage_calls": advisor_usage(rid)["calls"]}

    out = {
        "design": {"arms": ARMS, "repeats": REPS, "order": "on-1, off-1, on-2, off-2 (samples then dev each)",
                   "price_table_usd_per_M": {"input": P_IN, "cached_input": P_CACHED, "output": P_OUT,
                                             "note": "placeholder prices from config.example.toml; not verified"}},
        "dev_cases": dev["cases"], "per_run": per_run, "per_arm_repeat": per_arm_rep,
        "allocation_agreement": agreement, "allocation_agreement_dev": agreement_dev, "paired": paired,
        "intent": {"facet_table": facet_table, "hint_classes": dict(hint_class),
                   "hinted_set_stable_on1_vs_on2": mean(facet_stable),
                   "by_archetype_dev": {k: dict(v) for k, v in sorted(by_arch.items())}},
        "tool_selection": {**dict(tool), "suggested_tool_counts": dict(sugg),
                           "first_turn_tools_on": dict(first_on), "first_turn_tools_off": dict(first_off),
                           "note": "suggested_tool is not passed to the agent (loop._advisor_hints uses facets only)"},
        "hint_triggered": {"fp_hints_with_mapped_action": fp_total, "on_did_action": fp_action_on,
                           "off_did_action_mean": fp_action_off, "on_only_cases": triggered,
                           "tp_hints_with_mapped_action": tp_n, "tp_on_did": tp_on, "tp_off_did_same_rep": tp_off},
        "trace_verification": verify,
    }
    (A / "metrics.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8", newline="\n")

    # ---------- markdown ----------
    print("## Per arm repeat\n")
    keys = list(next(iter(per_arm_rep.values())))
    print("| metric | " + " | ".join(per_arm_rep) + " |")
    print("|---|" + "---|" * len(per_arm_rep))
    for k in keys:
        print(f"| {k} | " + " | ".join(str(per_arm_rep[r][k]) for r in per_arm_rep) + " |")
    print("\n## Per run\n")
    rk = ["accepted", "attempts_gt1", "match_ref", "evaluator_verdicts", "corrections_mean", "model_calls",
          "input_tokens", "cached_input_tokens", "output_tokens", "primary_cost_recorded_usd", "primary_cost_table_usd",
          "latency_p50_s", "latency_p95_s", "advisor_called_cases", "advisor_errors", "hint_shown_cases",
          "advisor_latency_p50_s", "advisor_latency_p95_s", "advisor_usage", "agent_mentions_advisory", "run_wall_s"]
    print("| run | " + " | ".join(rk) + " |")
    print("|---|" + "---|" * len(rk))
    for rid, v in per_run.items():
        print(f"| {rid} | " + " | ".join(str(v[k]).replace("|", "/") for k in rk) + " |")
    print("\n## Agreement\n")
    for k, v in {**agreement, **{"dev " + k: v for k, v in agreement_dev.items()}}.items():
        print(f"- {k}: {v}")
    print("\n## Paired\n")
    pk = list(next(iter(paired.values())))
    print("| metric | " + " | ".join(pk) + " |")
    print("|---|" + "---|" * len(pk))
    for m, v in paired.items():
        print(f"| {m} | " + " | ".join(str(v[k]) for k in pk) + " |")
    print("\n## Intent\n")
    print(json.dumps(out["intent"]["hint_classes"]), "stable:", out["intent"]["hinted_set_stable_on1_vs_on2"])
    print("| facet | tp | fp | fn | tn | precision | recall |\n|---|---|---|---|---|---|---|")
    for f, v in facet_table.items():
        print(f"| {f} | {v.get('tp', 0)} | {v.get('fp', 0)} | {v.get('fn', 0)} | {v.get('tn', 0)} | {v['precision']} | {v['recall']} |")
    print("\n## Tool selection\n")
    print(json.dumps(out["tool_selection"]))
    print("\n## Hint triggered\n")
    h = out["hint_triggered"]
    print(json.dumps({k: v for k, v in h.items() if k != "on_only_cases"}), "on_only:", len(h["on_only_cases"]))
    for t in h["on_only_cases"][:15]:
        print("-", t["run"], t["case"], t["facet"], t["action"], t["count"])
    print("\n## Trace verification\n")
    for k, v in verify.items():
        print("-", k, json.dumps(v))


if __name__ == "__main__":
    main()
