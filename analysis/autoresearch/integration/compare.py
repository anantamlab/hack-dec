"""Compare the integrated build (p4.1) with B0 on the 300 dev cases and the 37 samples.

Usage: <python> compare.py   (run from this folder; reads runs of the main checkout and of this worktree)
Writes metrics.json next to this file. B0 references: dev = runs/b0-full-muse-01 (main checkout);
samples = runs/abl-on-{1,2}-s (B0 configuration, from the Phase 4 ablation). All verdicts are harness-v2.
"""
import collections, csv, json, os, statistics, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
WT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
M = "C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26"
PY = M + "/code/.venv/Scripts/python.exe"
DEV = json.load(open(os.path.join(WT, "analysis/audit_b0/split.json")))["dev"]
HOLD = set(json.load(open(os.path.join(WT, "analysis/audit_b0/split.json")))["holdout"])
DS = os.path.join(WT, "dataset")


def rows(path):
    with open(path, encoding="utf-8", newline="") as f:
        return {r["case_id"]: r for r in csv.DictReader(f)}


def alloc_key(r):
    a = json.loads(r["allocations_json"] or "[]")
    cells = sorted((x["ad_variant_id"], x["scope"]["scope_id"], round(float(x["allocation_usd"]))) for x in a)
    return tuple(cells), round(float(r["unallocated_budget_usd"] or 0))


def evaluate(csv_path, requests, out_json):
    if not os.path.exists(out_json):
        args = [PY, "-m", "evaluation.harness", "--requests", requests, "--output-csv", csv_path, "--dataset", DS,
                "--report", out_json.replace(".json", ".md"), "--json", out_json, "--harness-version", "2"]
        if os.path.basename(requests).startswith("sample_"):
            args += ["--reference-csv", os.path.join(DS, "sample_output.csv")]
        subprocess.run(args, cwd=os.path.join(WT, "code"), capture_output=True)
    return {e["case_id"]: e for e in json.load(open(out_json))}


def verdicts(ev, ids):
    v = collections.Counter(ev[c]["verdict"] for c in ids if c in ev)
    codes = collections.Counter()
    for c in ids:
        if c in ev:
            for k in {w["code"] for w in ev[c]["mechanical_warnings"] + ev[c]["mechanical_failures"]}:
                codes[k] += 1
    return dict(v), dict(codes)


def usage(run_dir, ids):
    u = json.load(open(os.path.join(run_dir, "usage.json")))["per_case"]
    walls = []
    for c in ids:
        p = os.path.join(run_dir, "cases", c + ".json")
        if os.path.exists(p):
            walls.append(json.load(open(p, encoding="utf-8")).get("wall_s") or 0)
    pc = [u[c] for c in ids if c in u]
    mean = lambda k: statistics.mean(x[k] for x in pc)
    q = sorted(walls)
    return {"cases": len(pc), "cost_per_case": mean("cost_usd"), "calls_per_case": mean("calls"),
            "input_tokens_per_case": mean("input_tokens"), "cached_input_per_case": mean("cached_input_tokens"),
            "output_tokens_per_case": mean("output_tokens"), "wall_p50_s": statistics.median(q),
            "wall_p95_s": q[int(0.95 * (len(q) - 1))]}


def main():
    assert not (set(DEV) & HOLD)
    out = {}
    gold = rows(os.path.join(DS, "sample_output.csv"))
    sreq = os.path.join(DS, "sample_marketing_requests.csv")
    mreq = os.path.join(DS, "marketing_requests.csv")
    tmp = os.path.join(HERE, "_eval")
    os.makedirs(tmp, exist_ok=True)
    # ---- B0 references
    b0d = rows(M + "/runs/b0-full-muse-01/output.csv")
    b0_dev_csv = os.path.join(tmp, "b0_dev.csv")
    with open(M + "/runs/b0-full-muse-01/output.csv", encoding="utf-8", newline="") as f:
        rd = list(csv.reader(f))
    with open(b0_dev_csv, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(rd[0])
        dset = set(DEV)
        w.writerows(r for r in rd[1:] if r[0] in dset)
    ev = evaluate(b0_dev_csv, mreq, os.path.join(tmp, "b0_dev.json"))
    out["B0 dev"] = {"verdicts": verdicts(ev, DEV), "usage": usage(M + "/runs/b0-full-muse-01", DEV)}
    for n in (1, 2):
        rdir = f"{M}/runs/abl-on-{n}-s"
        r = rows(rdir + "/output.csv")
        ev = evaluate(rdir + "/output.csv", sreq, os.path.join(tmp, f"b0_s{n}.json"))
        out[f"B0 samples {n}"] = {"verdicts": verdicts(ev, list(gold)),
                                  "gold_agree": sum(alloc_key(r[c]) == alloc_key(gold[c]) for c in gold if c in r),
                                  "usage": usage(rdir, list(gold))}
    # ---- integrated runs
    keys = {}
    for n in (1, 2):
        rdir = os.path.join(WT, "runs", f"int-p41-{n}-d")
        r = rows(rdir + "/output.csv")
        keys[n] = {c: alloc_key(r[c]) for c in DEV if c in r}
        ev = evaluate(rdir + "/output.csv", mreq, os.path.join(tmp, f"int_d{n}.json"))
        out[f"P4.1 dev {n}"] = {"rows": len(keys[n]), "verdicts": verdicts(ev, DEV),
                               "b0_alloc_agree": sum(keys[n][c] == alloc_key(b0d[c]) for c in keys[n]),
                               "b0_disagree": [c for c in keys[n] if keys[n][c] != alloc_key(b0d[c])],
                               "usage": usage(rdir, DEV)}
        sdir = os.path.join(WT, "runs", f"int-p41-{n}-s")
        s = rows(sdir + "/output.csv")
        evs = evaluate(sdir + "/output.csv", sreq, os.path.join(tmp, f"int_s{n}.json"))
        out[f"P4.1 samples {n}"] = {"verdicts": verdicts(evs, list(gold)),
                                   "gold_agree": sum(alloc_key(s[c]) == alloc_key(gold[c]) for c in gold if c in s),
                                   "gold_disagree": [c for c in gold if c in s and alloc_key(s[c]) != alloc_key(gold[c])],
                                   "usage": usage(sdir, list(gold))}
    common = set(keys[1]) & set(keys[2])
    out["P4.1 dev repeat agreement"] = sum(keys[1][c] == keys[2][c] for c in common) / max(1, len(common))
    json.dump(out, open(os.path.join(HERE, "metrics.json"), "w", newline="\n"), indent=1)
    for k, v in out.items():
        print(k, json.dumps(v)[:600])


if __name__ == "__main__":
    sys.exit(main())
