"""Re-evaluate recorded runs with harness v2 and v2.1 and diff per-case verdicts and codes.

Run from the repository root (no model call, runs/ stay read-only):

    code/.venv/Scripts/python.exe analysis/harness_v21/reeval.py <run_dir> [<run_dir> ...]

Rows are restricted to dev ids (analysis/audit_b0/split.json "dev") or to the sample ids before the
evaluator sees them: the output CSV and the requests CSV are filtered into analysis/harness_v21/_eval/
(gitignored), so no holdout row, trace or request is evaluated. The evaluator runs as a subprocess
(`python -m evaluation.harness`, cwd code/) with absolute paths, as `orchestrate evaluate` does.
"""
from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "analysis" / "harness_v21" / "_eval"
DS = ROOT / "dataset"


def _rows(path: Path) -> tuple[list[str], list[dict]]:
    with open(path, encoding="utf-8", newline="") as f:
        r = csv.DictReader(f)
        return list(r.fieldnames or []), list(r)


def _write(path: Path, header: list[str], rows: list[dict]) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=header, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def _summary(js: Path) -> dict:
    out = {}
    for r in json.loads(js.read_text(encoding="utf-8")):
        codes = sorted({v["code"] for v in r["mechanical_failures"]}), sorted({v["code"] for v in r["mechanical_warnings"]})
        out[r["case_id"]] = {"verdict": r["verdict"], "fail": codes[0], "warn": codes[1],
                             "n": len(r["mechanical_failures"]) + len(r["mechanical_warnings"])}
    return out


def run(run_dir: Path) -> dict:
    dev = set(json.loads((ROOT / "analysis/audit_b0/split.json").read_text(encoding="utf-8"))["dev"])
    inv = json.loads((run_dir / "invocation.json").read_text(encoding="utf-8"))
    sample = Path(inv["requests"]).name.startswith("sample_")
    req_name = "sample_marketing_requests.csv" if sample else "marketing_requests.csv"
    rh, reqs = _rows(DS / req_name)
    allowed = {r["case_id"] for r in reqs} if sample else dev
    oh, rows = _rows(run_dir / "output.csv")
    keep = [r for r in rows if r.get("case_id") in allowed]
    ids = {r["case_id"] for r in keep}
    d = OUT / run_dir.name
    d.mkdir(parents=True, exist_ok=True)
    _write(d / "requests.csv", rh, [r for r in reqs if r["case_id"] in ids])
    _write(d / "output.csv", oh, keep)
    res = {"run": run_dir.name, "rows_in_run": len(rows), "rows_evaluated": len(keep), "versions": {}}
    for v in ("2", "2.1"):
        js = d / f"eval_v{v}.json"
        argv = [sys.executable, "-m", "evaluation.harness", "--requests", str(d / "requests.csv"),
                "--output-csv", str(d / "output.csv"), "--dataset", str(DS), "--run-dir", str(run_dir),
                "--json", str(js), "--harness-version", v]
        if sample:
            argv += ["--reference-csv", str(DS / "sample_output.csv")]
        env = {k: val for k, val in __import__("os").environ.items() if k != "AUDIT_SEALED_DIR"}
        p = subprocess.run(argv, cwd=ROOT / "code", capture_output=True, text=True, env=env)
        if p.returncode not in (0, 1):
            raise SystemExit(f"{run_dir.name} v{v}: rc {p.returncode}\n{p.stderr[-2000:]}")
        res["versions"][v] = _summary(js)
    a, b = res["versions"]["2"], res["versions"]["2.1"]
    res["diff"] = [{"case": c, "v2": a[c], "v2.1": b[c]} for c in sorted(a) if a[c] != b[c]]
    res["by_verdict"] = {v: {k: sum(1 for x in s.values() if x["verdict"] == k) for k in ("pass", "pass_with_warnings", "fail", "missing")}
                         for v, s in res["versions"].items()}
    return res


def main(argv: list[str]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    allres = [run(Path(p).resolve()) for p in argv]
    (OUT / "diff.json").write_text(json.dumps([{k: r[k] for k in ("run", "rows_in_run", "rows_evaluated", "by_verdict", "diff")}
                                               for r in allres], indent=1), encoding="utf-8", newline="\n")
    for r in allres:
        print(r["run"], "evaluated", r["rows_evaluated"], "of", r["rows_in_run"], r["by_verdict"])
        for x in r["diff"]:
            print("  ", x["case"], json.dumps(x["v2"]), "->", json.dumps(x["v2.1"]))


if __name__ == "__main__":
    main(sys.argv[1:])
