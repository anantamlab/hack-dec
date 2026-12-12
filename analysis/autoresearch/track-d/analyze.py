"""Track D metrics: per-arm table and paired sign-flip tests (no API cost).

Usage: python analyze.py <out.json> ARM=run_id1+run_id2[,..] ... [--pair A:B ...]
An arm is a list of repeats; a repeat is a '+'-joined list of run ids (e.g. trd-on-1-s+trd-on-1-d).
Runs are read from <worktree>/runs. Reuses the B0 ablation helpers (analyze_ablation.py).
Pairs: per case mean over repeats, A minus B; noise = repeat 1 minus repeat 2 of A and of B (pooled).
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
W = HERE.parents[2]
sys.path.insert(0, str(HERE.parents[1] / "audit_b0/ablation"))
import analyze_ablation as AA  # noqa: E402

AA.RUNS = W / "runs"
M = AA.M
SPLIT = json.loads((HERE.parents[1] / "audit_b0/split.json").read_text(encoding="utf-8"))
HOLD = set(SPLIT["holdout"])
WORKED = {c: AA.alloc_of(r) for c, r in AA.read_csv_rows(M / "dataset/sample_output.csv").items()}
B0 = {c: AA.alloc_of(r) for c, r in AA.read_csv_rows(M / "runs/b0-full-muse-01/output.csv").items()}


def extra(rid, cid):
    """Mechanism counts from the trace: limit-GroupCap rejections, NO_SEGMENTS, wasted calls."""
    ev = [json.loads(l) for l in (AA.RUNS / rid / "traces" / f"{cid}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    last = max((e.get("attempt", 1) for e in ev), default=1)
    ev = [e for e in ev if e.get("attempt", 1) == last]
    calls = {tc["id"]: tc for e in ev if e.get("kind") == "assistant" for tc in e.get("tool_calls") or []}
    c = Counter()
    i = 0
    while i < len(ev):
        e = ev[i]
        if e.get("kind") != "assistant":
            i += 1
            continue
        j, bad = i + 1, []
        while j < len(ev) and ev[j].get("kind") in ("tool", "images"):
            t = ev[j]
            j += 1
            if t.get("kind") != "tool":
                continue
            r = t.get("result") or {}
            if not t.get("ok"):
                bad.append(True)
                if (r.get("error") or {}).get("code") == "NO_SEGMENTS":
                    c["no_segments"] += 1
            elif t["name"] == "register_obligations":
                items = ((calls.get(t.get("call_id")) or {}).get("arguments") or {}).get("add") or []
                res = r.get("results") or []
                rej = [x for x in res if x.get("status") == "rejected"]
                for it, x in zip(items, res):
                    if it.get("type") == "GroupCap" and x.get("status") == "rejected" and len(it.get("members") or []) == 1 \
                            and any(str(s.get("source", "")).startswith("ad-limit") for s in it.get("spans") or []):
                        c["limit_cap_rejected"] += 1
                c["ob_rejected"] += len(rej)
                bad.append(bool(res) and len(rej) == len(res))
            elif t["name"] == "submit_plan":
                bad.append(str(r.get("status", "")).startswith("rejected") and "dry run" not in str(r.get("status")))
            else:
                bad.append(False)
        if bad and all(bad):
            c["wasted_calls"] += 1
        i = j
    return c


def harness_v2(rid):
    p = AA.RUNS / rid / "evaluation.json"
    out = {}
    if p.is_file():
        for r in json.loads(p.read_text(encoding="utf-8")):
            if r.get("verdict") != "missing":
                codes = {w["code"] for w in (r.get("mechanical_failures") or []) + (r.get("mechanical_warnings") or [])}
                out[r["case_id"]] = (r["verdict"], codes)
    return out


def load_repeat(spec):
    cases = {}
    for rid in spec.split("+"):
        hv = harness_v2(rid)
        part = "s" if rid.endswith("-s") else "d"
        for p in sorted((AA.RUNS / rid / "cases").glob("case_*.json")):
            cid = p.stem
            assert not (part == "d" and cid in HOLD), "holdout case"
            x = AA.load_case(rid, cid)
            x.update(extra(rid, cid))
            x["part"] = part
            x["hv2"] = hv.get(cid)
            ref = WORKED.get(cid) if part == "s" else B0.get(cid)
            x["correct"] = AA.same_alloc(x["alloc"], ref)
            x["cost_adv"] = 0.0
            cases[(part, cid)] = x
        u = AA.advisor_usage(rid)
        n = sum(1 for k in cases if k[0] == part)
        for k in cases:
            if k[0] == part:
                cases[k]["cost_adv"] = u["cost_usd"] / max(n, 1)
                cases[k]["adv_calls"] = u["calls"] / max(n, 1)
                cases[k]["adv_errors"] = u["errors"] / max(n, 1)
    return cases


METRICS = {
    "correct": lambda x: float(bool(x["correct"])),
    "corrections": lambda x: x["corrections"], "model_calls": lambda x: x["usage"].get("calls", 0),
    "wasted_calls": lambda x: x.get("wasted_calls", 0),
    "limit_cap_rejected": lambda x: x.get("limit_cap_rejected", 0), "no_segments": lambda x: x.get("no_segments", 0),
    "ob_rejected": lambda x: x.get("ob_rejected", 0),
    "input_tokens": lambda x: x["usage"].get("input_tokens", 0),
    "cached_tokens": lambda x: x["usage"].get("cached_input_tokens", 0),
    "output_tokens": lambda x: x["usage"].get("output_tokens", 0),
    "primary_cost": lambda x: x["cost_table"], "total_cost": lambda x: x["cost_table"] + x["cost_adv"],
    "latency_s": lambda x: x["agent_latency_s"], "pre_model_s": lambda x: x["pre_model_s"],
    "tool_calls": lambda x: x["tool_calls"], "retrieved_ids": lambda x: x["retrieved_ids"],
    "cited_ids": lambda x: x["cited_ids"],
}


def summary(rep):
    xs = list(rep.values())
    s = {k: AA.mean([f(x) for x in xs]) for k, f in METRICS.items()}
    s["n"] = len(xs)
    s["accepted"] = sum(x["status"] == "accepted" for x in xs)
    s["latency_p50"] = AA.pct([x["agent_latency_s"] for x in xs], 0.5)
    s["latency_p95"] = AA.pct([x["agent_latency_s"] for x in xs], 0.95)
    s["pre_model_p50"] = AA.pct([x["pre_model_s"] for x in xs], 0.5)
    s["samples_correct"] = f'{sum(bool(x["correct"]) for x in xs if x["part"] == "s")}/{sum(x["part"] == "s" for x in xs)}'
    s["dev_equal_b0"] = f'{sum(bool(x["correct"]) for x in xs if x["part"] == "d")}/{sum(x["part"] == "d" for x in xs)}'
    hv = [x["hv2"] for x in xs if x["hv2"]]
    s["hv2_verdicts"] = dict(Counter(v for v, _ in hv))
    s["hv2_codes"] = dict(Counter(c for _, cs in hv for c in cs))
    s["hints_shown"] = sum(bool(x["hint_line"]) for x in xs)
    s["advisor_errors_runs"] = sum(bool(x["advisor_error"]) for x in xs if x["advisor_called"])
    return s


def agree(r1, r2):
    ks = set(r1) & set(r2)
    same = [AA.same_alloc(r1[k]["alloc"], r2[k]["alloc"]) for k in ks]
    return round(sum(bool(v) for v in same) / len(ks), 4) if ks else None


def main():
    out_path = Path(sys.argv[1])
    arms, pairs, dids = {}, [], []
    args = sys.argv[2:]
    for a in args:
        if a.startswith("--pair="):
            pairs.append(a.split("=", 1)[1].split(":"))
        elif a.startswith("--did="):
            dids.append(a.split("=", 1)[1].split(":"))
        else:
            name, specs = a.split("=", 1)
            arms[name] = [load_repeat(s) for s in specs.split(",")]
    res = {"arms": {}, "agreement": {}, "pairs": {}}
    for name, reps in arms.items():
        res["arms"][name] = [summary(r) for r in reps]
        if len(reps) > 1:
            res["agreement"][f"{name} rep1 vs rep2"] = agree(reps[0], reps[1])
    for a, b in pairs:
        A, B = arms[a], arms[b]
        res["agreement"][f"{a} vs {b} (rep1)"] = agree(A[0], B[0])
        keys = sorted(set.intersection(*[set(r) for r in A + B]))
        pr = {}
        for m, f in METRICS.items():
            def pm(reps, k):
                v = [f(r[k]) for r in reps if f(r[k]) is not None]
                return sum(v) / len(v) if v else None
            d = [pm(A, k) - pm(B, k) for k in keys if pm(A, k) is not None and pm(B, k) is not None]
            noise = []
            for reps in (A, B):
                if len(reps) > 1:
                    noise += [f(reps[0][k]) - f(reps[1][k]) for k in keys
                              if f(reps[0][k]) is not None and f(reps[1][k]) is not None]
            pr[m] = {"diff": round(sum(d) / len(d), 5) if d else None, "p": AA.perm_test(d, n=5000),
                     "noise": round(sum(noise) / len(noise), 5) if noise else None,
                     "p_noise": AA.perm_test(noise, n=5000) if noise else None}
        res["pairs"][f"{a} - {b}"] = {"cases": len(keys), "metrics": pr}
    for a, b, c, d in dids:  # per case (A - B) - (C - D), means over repeats
        reps = [arms[x] for x in (a, b, c, d)]
        keys = sorted(set.intersection(*[set(r) for rs in reps for r in rs]))
        pr = {}
        for m, f in METRICS.items():
            def pm(rs, k):
                v = [f(r[k]) for r in rs if f(r[k]) is not None]
                return sum(v) / len(v) if v else None
            vals = []
            for k in keys:
                x = [pm(rs, k) for rs in reps]
                if None not in x:
                    vals.append((x[0] - x[1]) - (x[2] - x[3]))
            pr[m] = {"diff": round(sum(vals) / len(vals), 5) if vals else None, "p": AA.perm_test(vals, n=5000)}
        res["pairs"][f"({a} - {b}) - ({c} - {d})"] = {"cases": len(keys), "metrics": pr}
    out_path.write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    # compact print
    for name, sums in res["arms"].items():
        for i, s in enumerate(sums, 1):
            print(f"{name}-{i}: " + " ".join(f"{k}={s[k]}" for k in (
                "n", "accepted", "samples_correct", "dev_equal_b0", "corrections", "model_calls", "wasted_calls",
                "limit_cap_rejected", "no_segments", "input_tokens", "cached_tokens", "output_tokens", "primary_cost",
                "total_cost", "latency_p50", "latency_p95", "pre_model_p50", "tool_calls", "retrieved_ids", "cited_ids",
                "hints_shown", "advisor_errors_runs", "hv2_verdicts", "hv2_codes")))
    for k, v in res["agreement"].items():
        print(f"agree {k}: {v}")
    for k, v in res["pairs"].items():
        print(f"== {k} ({v['cases']} cases)")
        for m, r in v["metrics"].items():
            print(f"  {m:20s} diff={r['diff']} p={r['p']} noise={r.get('noise')} p_noise={r.get('p_noise')}")


if __name__ == "__main__":
    main()
