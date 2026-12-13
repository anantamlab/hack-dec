"""Phase 5 integrated build (p5.0) vs p4.1 and B0 on the 300 dev cases and the 37 samples (harness-v2).

Usage: <python> compare.py  (from this folder). Writes metrics.json here. No holdout case is read.
References: B0 dev = runs/b0-full-muse-01 (main checkout); B0 samples = runs/abl-on-{1,2}-s;
p4.1 = wt-audit/runs/int-p41-{1,2}-{d,s}; p5.0 = runs/p5-int-{1,2}-{d,s} (main checkout).
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "autoresearch", "integration"))
import compare as c  # noqa: E402  helpers: rows, alloc_key, evaluate, verdicts, usage, DEV, HOLD, DS, M

A = "C:/Users/arsat/OneDrive/Desktop/hack-dec/wt-audit/runs"
R = c.M + "/runs"
DEV = c.DEV
MREQ = os.path.join(c.DS, "marketing_requests.csv")
SREQ = os.path.join(c.DS, "sample_marketing_requests.csv")
TMP = os.path.join(HERE, "_eval")


def dev_block(name, rdir, b0d):
    r = c.rows(rdir + "/output.csv")
    keys = {k: c.alloc_key(r[k]) for k in DEV if k in r}
    ev = c.evaluate(rdir + "/output.csv", MREQ, os.path.join(TMP, name + ".json"))
    v, codes = c.verdicts(ev, DEV)
    return keys, {"rows": len(keys), "verdicts": v, "codes": codes,
                  "b0_alloc_agree": sum(keys[k] == c.alloc_key(b0d[k]) for k in keys),
                  "b0_disagree": sorted(k for k in keys if keys[k] != c.alloc_key(b0d[k])),
                  "unallocated_vs_b0": sorted(k for k in keys if keys[k][1] > c.alloc_key(b0d[k])[1]),
                  "fails": sorted(k for k in DEV if k in ev and ev[k]["verdict"] == "fail"),
                  "usage": c.usage(rdir, DEV)}


def sample_block(name, rdir, gold):
    s = c.rows(rdir + "/output.csv")
    ev = c.evaluate(rdir + "/output.csv", SREQ, os.path.join(TMP, name + ".json"))
    v, codes = c.verdicts(ev, list(gold))
    return {"verdicts": v, "codes": codes,
            "gold_agree": sum(c.alloc_key(s[k]) == c.alloc_key(gold[k]) for k in gold if k in s),
            "gold_disagree": [k for k in gold if k in s and c.alloc_key(s[k]) != c.alloc_key(gold[k])],
            "usage": c.usage(rdir, list(gold))}


def main():
    assert not (set(DEV) & c.HOLD)
    os.makedirs(TMP, exist_ok=True)
    gold = c.rows(os.path.join(c.DS, "sample_output.csv"))
    b0d = c.rows(R + "/b0-full-muse-01/output.csv")
    out, keys = {}, {}
    for tag, base in (("p4.1", A + "/int-p41"), ("p5.0", R + "/p5-int")):
        for n in (1, 2):
            keys[(tag, n)], out[f"{tag} dev {n}"] = dev_block(f"{tag}_d{n}", f"{base}-{n}-d", b0d)
            out[f"{tag} samples {n}"] = sample_block(f"{tag}_s{n}", f"{base}-{n}-s", gold)
        k1, k2 = keys[(tag, 1)], keys[(tag, 2)]
        com = set(k1) & set(k2)
        out[f"{tag} dev repeat agreement"] = sum(k1[k] == k2[k] for k in com) / max(1, len(com))
    for n in (1, 2):
        out[f"B0 samples {n}"] = sample_block(f"b0_s{n}", f"{R}/abl-on-{n}-s", gold)
    json.dump(out, open(os.path.join(HERE, "metrics.json"), "w", newline="\n"), indent=1, sort_keys=True)
    for k, v in out.items():
        if isinstance(v, dict):
            u = v["usage"]
            print(f"{k:18s} {v['verdicts']} agree={v.get('b0_alloc_agree', v.get('gold_agree'))} "
                  f"cost={u['cost_per_case']:.5f} calls={u['calls_per_case']:.2f} in={u['input_tokens_per_case']/1e3:.1f}k "
                  f"p50={u['wall_p50_s']:.1f} p95={u['wall_p95_s']:.1f}")
            print("   codes", v["codes"], "| disagree", v.get("b0_disagree", v.get("gold_disagree")),
                  "| unalloc>B0", v.get("unallocated_vs_b0"), "| fails", v.get("fails"))
        else:
            print(k, round(v, 4))


if __name__ == "__main__":
    sys.exit(main())
