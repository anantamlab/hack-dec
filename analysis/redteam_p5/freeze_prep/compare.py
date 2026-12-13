"""Freeze-prep build (p5f-*) vs p5.0 (p5-int-*) and B0 on the 300 dev cases and the 37 samples.

Usage: <python> compare.py [harness_version]  (from this folder). Writes metrics[_v<ver>].json here.
The evaluator version defaults to the harness default. No holdout case is read.
"""
import importlib.util, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("p5_int_compare", os.path.join(HERE, "..", "integration", "compare.py"))
ic = importlib.util.module_from_spec(_spec)  # its own `import compare` is the autoresearch helper module
_spec.loader.exec_module(ic)
c = ic.c


def main():
    ver = sys.argv[1] if len(sys.argv) > 1 else None
    if ver:  # the helper pins --harness-version 2; run the same call with the requested version
        import subprocess

        def evaluate(csv_path, requests, out_json):
            if not os.path.exists(out_json):
                args = [c.PY, "-m", "evaluation.harness", "--requests", requests, "--output-csv", csv_path,
                        "--dataset", c.DS, "--report", out_json.replace(".json", ".md"), "--json", out_json,
                        "--harness-version", ver]
                if os.path.basename(requests).startswith("sample_"):
                    args += ["--reference-csv", os.path.join(c.DS, "sample_output.csv")]
                subprocess.run(args, cwd=os.path.join(c.WT, "code"), capture_output=True)  # exit 1 = a fail or a missing case
                assert os.path.exists(out_json), out_json
            return {e["case_id"]: e for e in json.load(open(out_json))}
        c.evaluate = evaluate
    assert not (set(ic.DEV) & c.HOLD)
    os.makedirs(ic.TMP, exist_ok=True)
    gold = c.rows(os.path.join(c.DS, "sample_output.csv"))
    b0d = c.rows(ic.R + "/b0-full-muse-01/output.csv")
    out, keys = {}, {}
    for tag, base in (("p5.0", ic.R + "/p5-int"), ("p5f", ic.R + "/p5f")):
        for n in (1, 2):
            keys[(tag, n)], out[f"{tag} dev {n}"] = ic.dev_block(f"{tag}_d{n}_v{ver or 'def'}", f"{base}-{n}-d", b0d)
            out[f"{tag} samples {n}"] = ic.sample_block(f"{tag}_s{n}_v{ver or 'def'}", f"{base}-{n}-s", gold)
        k1, k2 = keys[(tag, 1)], keys[(tag, 2)]
        com = set(k1) & set(k2)
        out[f"{tag} dev repeat agreement"] = sum(k1[k] == k2[k] for k in com) / max(1, len(com))
    name = f"metrics_v{ver}.json" if ver else "metrics.json"
    json.dump(out, open(os.path.join(HERE, name), "w", newline="\n"), indent=1, sort_keys=True)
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
