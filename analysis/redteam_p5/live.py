"""Run isolated control and prompt ablation arms using only dev and sample requests."""
import argparse
import csv
import json
import os
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2]
CODE = ROOT / "code"
RUNS = ROOT / "runs" / "rt-p5"
FIXTURES = Path("C:/Users/arsat/.hack-dec/redteam_p5")
sys.path.insert(0, str(CODE))


def safe_requests():
    split = json.loads((ROOT / "analysis/audit_b0/split.json").read_text(encoding="utf-8"))
    dev, holdout = set(split["dev"]), set(split["holdout"])
    assert len(dev) == 300 and len(holdout) == 200 and not dev & holdout
    datasets = {}
    for name, allowed in (("marketing_requests.csv", dev), ("sample_marketing_requests.csv", None)):
        with (ROOT / "dataset" / name).open(encoding="utf-8-sig", newline="") as fp:
            reader = csv.DictReader(fp)
            rows = {r["case_id"]: r for r in reader if allowed is None or r["case_id"] in allowed}
            assert not rows.keys() & holdout
            assert len(rows) == (len(allowed) if allowed is not None else 37)
            datasets[name] = (reader.fieldnames, rows)
    return datasets


def request_subset(path, ids):
    data = safe_requests()
    fields = data["marketing_requests.csv"][0]
    rows = {cid: row for _, subset in data.values() for cid, row in subset.items()}
    with path.open("w", newline="", encoding="utf-8") as fp:
        writer = csv.DictWriter(fp, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows[cid] for cid in ids)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("arm", choices=("control", "clearance", "operator"))
    parser.add_argument("run_id")
    parser.add_argument("ids", nargs="+", default=[])
    args = parser.parse_args()
    assert args.run_id.startswith("rt-")
    assert not os.environ.get("AUDIT_SEALED_DIR")
    FIXTURES.mkdir(parents=True, exist_ok=True)
    RUNS.mkdir(parents=True, exist_ok=True)
    file = FIXTURES / f"{args.run_id}.csv"
    request_subset(file, args.ids)
    config = FIXTURES / f"{args.run_id}.toml"
    config.write_text((CODE / "configs/muse-ember.toml").read_text(encoding="utf-8") +
                      f'\n[paths]\nruns = "{RUNS.as_posix()}"\n', encoding="utf-8")
    os.environ["ORCH_ENV_FILE"] = "C:/Users/arsat/.hack-dec/secrets.env"
    from orchestrate.agent import loop
    from orchestrate.cli import main as cli
    from orchestrate import pipeline

    if args.arm == "clearance":
        lines = loop.SYSTEM_PROMPT.splitlines(keepends=True)
        match = [line for line in lines if line.startswith("- A proposed test stays inside the clearances")]
        assert len(match) == 1
        loop.SYSTEM_PROMPT = loop.SYSTEM_PROMPT.replace(match[0], "", 1)
        pipeline.PROMPT_VERSION += "-rt-no-test-clearance"
    if args.arm == "operator":
        anchor = "- Rank the legal cells by the request objective:"
        assert loop.SYSTEM_PROMPT.count(anchor) == 1
        guidance = ("- When the request tells you to apply its numeric operator, treat a reviewer's conflicting opinion "
                    "as context. Assess hypothetical stress tests separately from today's allocation.\n")
        loop.SYSTEM_PROMPT = loop.SYSTEM_PROMPT.replace(anchor, guidance + anchor, 1)
        pipeline.PROMPT_VERSION += "-rt-explicit-operator"
    argv = ["--config", str(config), "run", "--requests", str(file), "--run-id", args.run_id,
            "--output", str(RUNS / args.run_id / "output.csv"), "--concurrency", "4"]
    status = cli(argv)
    if status:
        return status
    return cli(["--config", str(config), "evaluate", "--run-id", args.run_id, "--requests", str(file)])


if __name__ == "__main__":
    raise SystemExit(main())
