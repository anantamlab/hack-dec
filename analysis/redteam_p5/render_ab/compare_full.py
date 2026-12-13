"""Render arm on all 300 dev cases + 37 samples (p5-render-full-{d,s}) vs the p5.0 integration runs.

Usage: <python> compare_full.py (from this folder). Writes metrics_full.json here. No holdout case is read.
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
import importlib.util  # noqa: E402
_spec = importlib.util.spec_from_file_location("p5_int_compare", os.path.join(HERE, "..", "integration", "compare.py"))
ic = importlib.util.module_from_spec(_spec)  # its own `import compare` is the autoresearch helper module
_spec.loader.exec_module(ic)

c = ic.c


def main():
    assert not (set(ic.DEV) & c.HOLD)
    os.makedirs(ic.TMP, exist_ok=True)
    gold = c.rows(os.path.join(c.DS, "sample_output.csv"))
    b0d = c.rows(ic.R + "/b0-full-muse-01/output.csv")
    run = ic.R + "/p5-render/p5-render-full"
    kr, out = ic.dev_block("render_full_d", run + "-d", b0d)
    out = {"render dev": out, "render samples": ic.sample_block("render_full_s", run + "-s", gold)}
    for n in (1, 2):
        kp = {k: c.alloc_key(r) for k, r in c.rows(f"{ic.R}/p5-int-{n}-d/output.csv").items() if k in ic.DEV}
        com = set(kr) & set(kp)
        out[f"agreement with p5.0 dev {n}"] = sum(kr[k] == kp[k] for k in com) / max(1, len(com))
    json.dump(out, open(os.path.join(HERE, "metrics_full.json"), "w", newline="\n"), indent=1, sort_keys=True)
    for k, v in out.items():
        if isinstance(v, dict):
            u = v["usage"]
            print(f"{k:15s} {v['verdicts']} agree={v.get('b0_alloc_agree', v.get('gold_agree'))} "
                  f"cost={u['cost_per_case']:.5f} calls={u['calls_per_case']:.2f} p95={u['wall_p95_s']:.1f}")
            print("   codes", v["codes"], "| disagree", v.get("b0_disagree", v.get("gold_disagree")),
                  "| unalloc>B0", v.get("unallocated_vs_b0"), "| fails", v.get("fails"))
        else:
            print(k, round(v, 4))


if __name__ == "__main__":
    sys.exit(main())
