"""Compare the tagged and new evaluators on four confirmed dev/sample output files."""

import csv
import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve()
ROOT = HERE.parents[3]
NEW = ROOT / ".claude/worktrees/agent-a80fa653a52440f9c/code"
DATA = ROOT / "dataset"


def compare():
    assert "AUDIT_SEALED_DIR" not in os.environ
    os.environ.pop("ORCH_ENV_FILE", None)
    split = json.loads((ROOT / "analysis/audit_b0/split.json").read_text(encoding="utf-8"))
    dev, hold = set(split["dev"]), set(split["holdout"])
    assert not dev & hold
    with TemporaryDirectory() as directory:
        tmp = Path(directory)
        archive = tmp / "baseline.zip"
        subprocess.run(["git", "archive", "--format=zip", "-o", archive, "harness-v2", "code"],
                       cwd=ROOT, check=True)
        with zipfile.ZipFile(archive) as z:
            z.extractall(tmp)
        inputs = []
        for kind, name, count in (("d", "marketing_requests.csv", 300), ("s", "sample_marketing_requests.csv", 37)):
            with (DATA / name).open(encoding="utf-8", newline="") as stream:
                reader = csv.DictReader(stream)
                requests = [row for row in reader if kind == "s" or row["case_id"] in dev]
                inputs_csv = tmp / name
                with inputs_csv.open("w", encoding="utf-8", newline="") as out:
                    writer = csv.DictWriter(out, reader.fieldnames, lineterminator="\n")
                    writer.writeheader()
                    writer.writerows(requests)
            ids = {row["case_id"] for row in requests}
            assert not ids & hold and len(ids) == count
            for i in (1, 2):
                path = ROOT / f"runs/p5-int-{i}-{kind}/output.csv"
                # Confirm row prefixes before the evaluator reads the output file.
                with path.open(encoding="utf-8", newline="") as f:
                    observed = {m[1] for line in f if (m := re.match(r'"?(case_\d+)"?,', line))}
                assert observed == ids
                inputs.append([str(inputs_csv), str(path)])

        spec = tmp / "inputs.json"
        spec.write_text(json.dumps(inputs), encoding="utf-8")
        old_json, new_json = tmp / "old.json", tmp / "new.json"
        for code, out in ((tmp / "code", old_json), (NEW, new_json)):
            subprocess.run([sys.executable, "-B", HERE, "evaluate", spec, out], cwd=code, check=True)
        assert json.loads(old_json.read_text(encoding="utf-8")) == json.loads(new_json.read_text(encoding="utf-8"))
        print("Full evaluation records match harness-v2 for versions 1 and 2 on 674 output rows each")

        sample, sample_out = inputs[-1]
        for version, env_version, expect in ((None, None, "2.1"), (None, "2", "2"), ("1", "2", "1"),
                                             ("2.1", "2", "2.1")):
            env = os.environ.copy()
            env.pop("EVAL_HARNESS_VERSION", None)
            if env_version:
                env["EVAL_HARNESS_VERSION"] = env_version
            md = tmp / "cli.md"
            md.unlink(missing_ok=True)
            args = [sys.executable, "-B", "main.py", "evaluate", "--requests", sample,
                    "--output-csv", sample_out, "--report", md]
            if version is not None:
                args += ["--harness-version", version]
            process = subprocess.run(args, cwd=NEW, env=env, capture_output=True, text=True)
            assert process.returncode in (0, 1) and md.is_file(), process.stderr
            assert f"- harness_version: `{expect}`" in md.read_text(encoding="utf-8")
        print("Main CLI records the default, environment override and explicit flag in evaluation.md")


def evaluate(spec, report):
    sys.path.insert(0, str(Path.cwd()))
    from evaluation.data import DatasetView
    from evaluation.harness import evaluate_rows

    inputs = json.loads(Path(spec).read_text(encoding="utf-8"))
    view = DatasetView(DATA)
    results = {}
    for version in (1, 2):
        results[version] = [
            [r.model_dump(mode="json") for r in
             evaluate_rows(DATA, Path(req), Path(out), view=view, harness_version=version)]
            for req, out in inputs
        ]
    Path(report).write_text(json.dumps(results), encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1:] and sys.argv[1] == "evaluate":
        evaluate(*sys.argv[2:])
    else:
        compare()
