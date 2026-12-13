"""Phase 4.5 integrated build vs p4.1: 37 samples and 30 creative-compliance dev cases (harness-v2).

Usage: <python> compare.py  (run from this folder). Writes metrics.json next to this file.
p4.1 references (same config): wt-audit/runs/int-p41-{1,2}-s and cmp-p41-{1,2,3}. No holdout case is read.
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "integration"))
import compare as c41  # noqa: E402  (helpers: rows, alloc_key, evaluate, verdicts, usage)

M = c41.M
A = "C:/Users/arsat/OneDrive/Desktop/hack-dec/wt-audit/runs"
DS = c41.DS
SETS = {
    "samples": (os.path.join(DS, "sample_marketing_requests.csv"), M + "/runs/p45-int-s",
                [A + "/int-p41-1-s", A + "/int-p41-2-s"]),
    "compliance": (os.path.join(DS, "marketing_requests.csv"), M + "/runs/p45-int-cmp",
                   [A + "/cmp-p41-1", A + "/cmp-p41-2", A + "/cmp-p41-3"]),
}
CMP = open(os.path.join(HERE, "..", "..", "integration", "compliance_cases.txt")).read().strip().split(",")


def main():
    out = {}
    for name, (req, new, refs) in SETS.items():
        new_rows = c41.rows(new + "/output.csv")
        ids = sorted(new_rows) if name == "samples" else CMP
        assert not (set(ids) & c41.HOLD), "holdout case in set"
        res = {}
        for run in [new] + refs:
            tag = os.path.basename(run)
            ev = c41.evaluate(run + "/output.csv", req, os.path.join(HERE, f"eval_{tag}.json"))
            v, codes = c41.verdicts(ev, ids)
            res[tag] = {"verdicts": v, "codes": codes, "usage": c41.usage(run, ids)}
        keys = {os.path.basename(r): {k: c41.alloc_key(x) for k, x in c41.rows(r + "/output.csv").items() if k in ids}
                for r in [new] + refs}
        nk = keys[os.path.basename(new)]
        res["alloc_equal_to_ref"] = {os.path.basename(r): sum(nk.get(k) == keys[os.path.basename(r)].get(k) for k in ids)
                                     for r in refs}
        res["unallocated_cases"] = {t: sorted(k for k in ids if kk.get(k) and kk[k][1] > 0) for t, kk in keys.items()}
        res["n"] = len(ids)
        out[name] = res
    json.dump(out, open(os.path.join(HERE, "metrics.json"), "w"), indent=1, sort_keys=True)
    print(json.dumps(out, indent=1, sort_keys=True)[:6000])


if __name__ == "__main__":
    main()
