"""Stage `submission-stage/`, build `code.zip` and verify it (SUBMISSION.md, "Code ZIP").

From `code/`:

    python scripts/stage_submission.py --run-id <final run id>
    python scripts/stage_submission.py --verify ../code.zip          # verify an existing archive only

The archive root is the content of `code/` (so `python main.py ...` and `../dataset/` work after
extracting it into `code/` beside the kickoff `dataset/`). The chosen run adds
`evaluation/evaluation.md`, `evaluation/usage_report.md`, its scored traces under
`evaluation/traces/` and its manifests under `evaluation/run/`.

Verification reads the ZIP, not the stage. It prints only `file:line: rule` for each violation
(never the matched text) and exits 1 when there is any violation. Secret values are read from
`--env-file` (default: $ORCH_ENV_FILE) in memory only.
"""
from __future__ import annotations

import argparse
import csv
import getpass
import hashlib
import os
import re
import shlex
import shutil
import sys
import zipfile
from pathlib import Path

CODE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = CODE_DIR.parent
STAGE_MARKER = ".stage_submission"
ZIP_DATE = (2026, 1, 1, 0, 0, 0)  # fixed entry time: the same input gives the same archive bytes

EXCLUDE_DIRS = {".venv", "venv", "env", ".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
                ".hypothesis", "node_modules", ".idea", ".vscode", "runs", "media_cache", "dataset", "scratch",
                "submission-stage", "build", "dist", ".tox", ".ipynb_checkpoints"}
EXCLUDE_SUFFIXES = {".pyc", ".pyo", ".log", ".tmp", ".swp", ".bak"}
EXCLUDE_NAMES = {"config.toml", ".DS_Store", "Thumbs.db", "output.csv", "output.partial.csv", "code.zip"}
# Replaced by the chosen run's reports.
RUN_REPORTS = {"evaluation.md": "evaluation/evaluation.md", "usage_report.md": "evaluation/usage_report.md"}
RUN_MANIFESTS = ("run.json", "usage.json", "evaluation.json")

ARCHIVE_SUFFIXES = {".zip", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar", ".whl", ".jar", ".zst"}
ARCHIVE_MAGIC = (b"PK\x03\x04", b"PK\x05\x06", b"\x1f\x8b", b"7z\xbc\xaf\x27\x1c", b"Rar!", b"BZh", b"\xfd7zXZ")
VERDICTS = {"pass", "pass_with_warnings", "fail", "missing"}
SAFE_EMAIL_DOMAINS = re.compile(rb"@(?:example\.(?:com|org|net)|[\w.-]+\.(?:invalid|test|example)|anthropic\.com)$",
                                re.I)
PATTERNS = {
    "private-key": re.compile(rb"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----"),
    "token-shape": re.compile(rb"\b(?:sk-(?:proj-|svcacct-|ant-)?[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{25,}|"
                              rb"github_pat_[A-Za-z0-9_]{30,}|AKIA[A-Z0-9]{16}|AIza[0-9A-Za-z_-]{35}|"
                              rb"xox[abpr]-[A-Za-z0-9-]{10,})"),
    "key-assignment": re.compile(rb"(?i)\b[A-Z0-9_]*(?:API_?KEY|SECRET|TOKEN|PASSWORD)\s*[=:]\s*['\"]?"
                                 rb"(?=[A-Za-z0-9_\-]*\d)(?=[A-Za-z0-9_\-]*[A-Za-z])[A-Za-z0-9_\-]{24,}"),
    "absolute-local-path": re.compile(rb"(?i)(?:\b[A-Z]:(?:\\\\|\\|/)+(?:Users|Documents and Settings)(?:\\\\|\\|/)+"
                                      rb"[^\\/\s\"'`|<>]+|(?<![\w.])/(?:home|Users)/[a-z_][\w.-]*/)"),
    "email": re.compile(rb"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I),
}


def _excluded(rel: Path) -> bool:
    if any(part in EXCLUDE_DIRS or part.endswith(".egg-info") for part in rel.parts[:-1]):
        return True
    name = rel.name
    return (name in EXCLUDE_NAMES or rel.suffix.lower() in EXCLUDE_SUFFIXES or name.startswith(".env")
            or rel.suffix.lower() in ARCHIVE_SUFFIXES)


def code_files(code_dir: Path) -> list[Path]:
    """Sorted relative paths of the solution files under `code_dir` (exclusion rules above)."""
    out = []
    for directory, dirs, files in os.walk(code_dir):
        dirs[:] = sorted(d for d in dirs if d not in EXCLUDE_DIRS and not d.endswith(".egg-info"))
        for name in files:
            rel = (Path(directory) / name).relative_to(code_dir)
            if not _excluded(rel):
                out.append(rel)
    return sorted(out, key=lambda p: p.as_posix())


def scored_case_ids(requests_csv: Path) -> list[str]:
    with requests_csv.open(encoding="utf-8", newline="") as f:
        return [row["case_id"] for row in csv.DictReader(f)]


def stage(code_dir: Path, run_dir: Path, case_ids: list[str], stage_dir: Path) -> list[str]:
    """Copy the solution and the run's scored artifacts into a clean `stage_dir`. Returns problems."""
    problems = []
    if stage_dir.exists():
        if any(stage_dir.iterdir()) and not (stage_dir / STAGE_MARKER).is_file():
            return [f"{stage_dir}: stage folder exists and was not made by this script; move it aside"]
        shutil.rmtree(stage_dir)
    stage_dir.mkdir(parents=True)
    for rel in code_files(code_dir):
        if rel.as_posix() in RUN_REPORTS.values():
            continue
        dst = stage_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(code_dir / rel, dst)
    (stage_dir / "evaluation").mkdir(exist_ok=True)
    for src, dst in RUN_REPORTS.items():
        if (run_dir / src).is_file():
            shutil.copyfile(run_dir / src, stage_dir / dst)
        else:
            problems.append(f"{run_dir.name}/{src}: missing run report (run `python main.py evaluate --run-id ...`)")
    for name in RUN_MANIFESTS:
        if (run_dir / name).is_file():
            (stage_dir / "evaluation" / "run").mkdir(parents=True, exist_ok=True)
            shutil.copyfile(run_dir / name, stage_dir / "evaluation" / "run" / name)
    (stage_dir / "evaluation" / "traces").mkdir(parents=True, exist_ok=True)
    for cid in case_ids:
        src = run_dir / "traces" / f"{cid}.jsonl"
        if src.is_file():
            shutil.copyfile(src, stage_dir / "evaluation" / "traces" / src.name)
        else:
            problems.append(f"{run_dir.name}/traces/{cid}.jsonl: missing scored trace")
    problems += usage_problems(run_dir)
    (stage_dir / STAGE_MARKER).write_text("made by scripts/stage_submission.py\n", encoding="utf-8")
    return problems


def usage_problems(run_dir: Path) -> list[str]:
    """The persisted usage must match the usage rebuilt from the traces (an interrupted session loses its
    in-memory usage; a resume then skips the accepted cases). On a mismatch, submit a fresh complete run."""
    sys.path.insert(0, str(CODE_DIR))
    from orchestrate.llm.usage import reconcile

    r = reconcile(run_dir)
    return [f"{run_dir.name}/usage: {p} (check with `python -m orchestrate.llm.usage <run dir>`; "
            f"use a fresh complete run)" for p in r["problems"]]


def build_zip(stage_dir: Path, zip_path: Path) -> None:
    """Fresh archive with the staged files at its root (no enclosing folder), sorted, fixed times."""
    if zip_path.exists():
        zip_path.replace(zip_path.with_name(zip_path.name + ".prev"))
    files = sorted((p for p in stage_dir.rglob("*") if p.is_file() and p.name != STAGE_MARKER),
                   key=lambda p: p.relative_to(stage_dir).as_posix())
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in files:
            info = zipfile.ZipInfo(p.relative_to(stage_dir).as_posix(), ZIP_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, p.read_bytes())


# ---------------------------------------------------------------- verification

def secret_values(env_file: str | None) -> list[bytes]:
    """Values of the KEY=VALUE file (in memory only; never printed)."""
    out = []
    if env_file and Path(env_file).is_file():
        for line in Path(env_file).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                v = line.split("=", 1)[1].strip().strip("'\"")
                if len(v) >= 8:
                    out.append(v.encode())
    return out


def user_names() -> set[str]:
    names = {Path.home().name, os.environ.get("USERNAME", ""), os.environ.get("USER", "")}
    try:
        names.add(getpass.getuser())
    except Exception:  # noqa: BLE001 - no login name on some hosts
        pass
    return {n for n in names if len(n) >= 3}


def _line(data: bytes, offset: int) -> int:
    return data.count(b"\n", 0, offset) + 1


def _scan_bytes(name: str, data: bytes, secrets: list[bytes], names: set[str]) -> list[str]:
    hits = []
    for value in secrets:
        i = data.find(value)
        if i >= 0:
            hits.append(f"{name}:{_line(data, i)}: configured secret value")
    for rule, rx in PATTERNS.items():
        for m in rx.finditer(data):
            if rule == "email" and SAFE_EMAIL_DOMAINS.search(m.group(0)):
                continue
            hits.append(f"{name}:{_line(data, m.start())}: {rule}")
    for n in names:
        m = re.search(rb"(?i)(?<![A-Za-z0-9])" + re.escape(n.encode()) + rb"(?![A-Za-z0-9])", data)
        if m:
            hits.append(f"{name}:{_line(data, m.start())}: local user name")
    return hits


def _dataset_hashes(dataset_dir: Path | None) -> dict[str, str]:
    out = {}
    if dataset_dir and dataset_dir.is_dir():
        for p in dataset_dir.rglob("*"):
            if p.is_file() and p.stat().st_size >= 64:
                out[hashlib.sha256(p.read_bytes()).hexdigest()] = p.relative_to(dataset_dir).as_posix()
    return out


def _verdicts(text: str) -> tuple[dict[str, list[int]], list[str]]:
    """case_id -> line numbers in the per-case verdict table; also malformed rows."""
    seen: dict[str, list[int]] = {}
    bad = []
    in_table = False
    for i, line in enumerate(text.splitlines(), 1):
        if line.startswith("## "):
            in_table = line.strip().lower() == "## verdict per case"
            continue
        if in_table and line.startswith("| ") and not line.startswith(("| case_id", "| ---")):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) < 2 or cells[1] not in VERDICTS:
                bad.append(f"evaluation/evaluation.md:{i}: verdict row without a known verdict")
                continue
            seen.setdefault(cells[0], []).append(i)
    return seen, bad


def _readme_checks(readme: str, names: set[str]) -> list[str]:
    out = []
    readme = readme.replace("\r\n", "\n")
    if not re.search(r"(?im)^#+ .*setup", readme) or not re.search(r"pip install -r requirements\.txt", readme):
        out.append("README.md:1: setup section with `pip install -r requirements.txt` not found")
    m = re.search(r"(?ims)^## Reproduce.*?^```(?:bash|sh|powershell)?\n(.*?)^```", readme)
    cmds = [ln.strip() for ln in (m.group(1).splitlines() if m else []) if "main.py" in ln]
    if len(cmds) != 1:
        return out + ["README.md:1: the Reproduce section must give exactly one `python main.py ... run` command"]
    line_no = readme[:readme.find(cmds[0])].count("\n") + 1
    argv = shlex.split(cmds[0])
    argv = argv[argv.index("main.py") + 1:] if "main.py" in argv else []
    sys.path.insert(0, str(CODE_DIR))
    try:
        from orchestrate.cli import build_parser

        args = build_parser().parse_args(argv)
    except (SystemExit, ImportError):
        return out + [f"README.md:{line_no}: reproduce command does not parse with the CLI"]
    if args.command != "run" or not (args.output or "").endswith("output.csv"):
        out.append(f"README.md:{line_no}: reproduce command must be `run` and write output.csv")
    if args.config and args.config.replace("\\", "/") not in names:
        out.append(f"README.md:{line_no}: reproduce command config {args.config} is not in the archive")
    if args.requests and Path(args.requests).name != "marketing_requests.csv":
        out.append(f"README.md:{line_no}: reproduce command must read the scored marketing_requests.csv")
    return out


def verify_zip(zip_path: Path, case_ids: list[str], secrets: list[bytes], dataset_dir: Path | None,
               names: set[str] | None = None) -> list[str]:
    names = user_names() if names is None else names
    out: list[str] = []
    data_hashes = _dataset_hashes(dataset_dir)
    with zipfile.ZipFile(zip_path) as z:
        if z.testzip() is not None:
            return [f"{zip_path.name}:0: corrupt archive member"]
        entries = [i for i in z.infolist() if not i.is_dir()]
        listed = {i.filename for i in entries}
        for need in ("README.md", "main.py", "requirements.txt", "evaluation/evaluation.md",
                     "evaluation/usage_report.md"):
            if need not in listed:
                out.append(f"{need}:0: required file missing")
        for cid in case_ids:
            if f"evaluation/traces/{cid}.jsonl" not in listed:
                out.append(f"evaluation/traces/{cid}.jsonl:0: scored trace missing")
        for info in entries:
            n = info.filename
            rel = Path(n)
            if n.startswith(("/", "\\")) or ".." in rel.parts or re.match(r"^[A-Za-z]:", n):
                out.append(f"{n}:0: unsafe entry path")
            if _excluded(rel) and rel.suffix.lower() not in ARCHIVE_SUFFIXES:
                out.append(f"{n}:0: excluded file type or folder (venv, cache, runs, dataset, .env, local config)")
            data = z.read(info)
            if rel.suffix.lower() in ARCHIVE_SUFFIXES or data.startswith(ARCHIVE_MAGIC):
                out.append(f"{n}:0: nested archive")
            src = data_hashes.get(hashlib.sha256(data).hexdigest())
            if src:
                out.append(f"{n}:0: exact copy of dataset/{src}")
            out += _scan_bytes(n, data, secrets, names)
        if "evaluation/evaluation.md" in listed:
            seen, bad = _verdicts(z.read("evaluation/evaluation.md").decode("utf-8", "replace"))
            out += bad
            for cid in case_ids:
                if cid not in seen:
                    out.append(f"evaluation/evaluation.md:0: no verdict for scored case {cid}")
                elif len(seen[cid]) > 1:
                    out.append(f"evaluation/evaluation.md:{seen[cid][1]}: more than one verdict for {cid}")
            for cid in sorted(set(seen) - set(case_ids)):
                out.append(f"evaluation/evaluation.md:{seen[cid][0]}: verdict for a case that is not scored")
        if "evaluation/usage_report.md" in listed:
            usage = z.read("evaluation/usage_report.md").decode("utf-8", "replace")
            m = re.search(r"requests in the run: (\d+)", usage)
            if not m or int(m.group(1)) != len(case_ids):
                out.append(f"evaluation/usage_report.md:0: request count is not the {len(case_ids)} scored requests")
        if "README.md" in listed:
            out += _readme_checks(z.read("README.md").decode("utf-8", "replace"), listed)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="scripts/stage_submission.py", description=__doc__.split("\n")[0])
    ap.add_argument("--run-id", help="run folder under --runs whose reports and traces are submitted")
    ap.add_argument("--code", type=Path, default=CODE_DIR, help="solution folder to stage (default: this code/)")
    ap.add_argument("--runs", type=Path, default=REPO_ROOT / "runs")
    ap.add_argument("--requests", type=Path, default=REPO_ROOT / "dataset" / "marketing_requests.csv",
                    help="the scored request file (one verdict and one trace per case_id)")
    ap.add_argument("--dataset", type=Path, default=REPO_ROOT / "dataset", help="for the dataset-copy check")
    ap.add_argument("--stage", type=Path, default=REPO_ROOT / "submission-stage")
    ap.add_argument("--zip", type=Path, default=REPO_ROOT / "code.zip")
    ap.add_argument("--env-file", default=os.environ.get("ORCH_ENV_FILE"), help="KEY=VALUE secrets to search for")
    ap.add_argument("--verify", type=Path, help="only verify this existing archive")
    a = ap.parse_args(argv)
    case_ids = scored_case_ids(a.requests)
    zip_path = a.verify or a.zip
    if not a.verify:
        if not a.run_id:
            ap.error("give --run-id (or --verify ZIP)")
        problems = stage(a.code, a.runs / a.run_id, case_ids, a.stage)
        if problems:
            print("\n".join(problems))
            return 1
        build_zip(a.stage, zip_path)
    violations = verify_zip(zip_path, case_ids, secret_values(a.env_file), a.dataset)
    if violations:
        print("\n".join(sorted(set(violations))))
        print(f"FAIL: {len(set(violations))} violation(s) in {zip_path.name}")
        return 1
    with zipfile.ZipFile(zip_path) as z:
        n = len([i for i in z.infolist() if not i.is_dir()])
        raw = sum(i.file_size for i in z.infolist())
    print(f"OK: {zip_path.name} {n} files, {zip_path.stat().st_size:,} bytes ({raw:,} uncompressed), "
          f"{len(case_ids)} scored cases")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
