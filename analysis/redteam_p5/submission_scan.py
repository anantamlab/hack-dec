"""Count credential and contact-pattern matches without exposing their values."""
from collections import Counter, defaultdict
import json
import os
from pathlib import Path
import re

from evidence import approved_runs, read_json
from live import ROOT, safe_requests
from orchestrate.config import load_env_file


PATTERNS = {
    "private_key": re.compile(rb"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----"),
    "token_shape": re.compile(rb"\b(?:sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{25,}|github_pat_[A-Za-z0-9_]{30,}|AKIA[A-Z0-9]{16})\b"),
    "email_shape": re.compile(rb"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I),
    "phone_shape": re.compile(rb"(?<!\d)(?:\+\d{1,3}[ -]?)?(?:\(\d{3}\)|\d{3})[ .-]\d{3}[ .-]\d{4}(?!\d)"),
    "local_profile_path": re.compile(rb"[A-Z]:[/\\]+Users[/\\]+[A-Z0-9._-]+", re.I),
    "local_secret_path": re.compile(rb"\.hack-dec[/\\]+secrets\.env", re.I),
}
EXTENSIONS = {".py", ".md", ".json", ".jsonl", ".toml", ".txt", ".in", ".csv", ".yaml", ".yml"}


def sources():
    for directory, urls, files in os.walk(ROOT / "code"):
        urls[:] = [d for d in urls if not d.startswith(".") and d not in {"__pycache__", "node_modules"}]
        for name in files:
            p = Path(directory) / name
            if name in {"evaluation.md", "usage_report.md", "evaluation.json"}:
                continue
            if p.suffix in EXTENSIONS or name.startswith(".env"):
                yield "code_source", p
    allow = {cid for _, rows in safe_requests().values() for cid in rows}
    for run in approved_runs():
        meta = run / "run.json"
        if not meta.is_file():
            continue
        manifest = read_json(meta)
        if not manifest.get("ended_at") or not set(manifest["case_ids"]) <= allow:
            continue
        for cid in manifest["case_ids"]:
            for p in (run / "traces" / f"{cid}.jsonl", run / "cases" / f"{cid}.json"):
                if p.is_file():
                    yield p.parent.name, p
        for name in ("usage_report.md", "usage.json", "run.json", "invocation.json", "evaluation.md", "evaluation.json"):
            p = run / name
            if p.is_file() and (not name.startswith("evaluation.") or not run.name.startswith("int-p41-")):
                yield "reports", p


def main():
    assert not os.environ.get("AUDIT_SEALED_DIR")
    os.environ["ORCH_ENV_FILE"] = "C:/Users/arsat/.hack-dec/secrets.env"
    load_env_file()
    secrets = [os.environ[k].encode() for k in ("MUSE_API_KEY", "SCALEDOWN_API_KEY", "SUBQ_API_KEY")
               if len(os.environ.get(k, "")) >= 8]
    files = Counter()
    matches = defaultdict(Counter)
    examples = defaultdict(list)
    for group, p in sources():
        data = p.read_bytes()
        files[group] += 1
        counts = {k: len(set(rx.findall(data))) for k, rx in PATTERNS.items()}
        counts["configured_key"] = sum(value in data for value in secrets)
        counts["env_file"] = int(p.name.startswith(".env"))
        for k, count in counts.items():
            if count:
                matches[group][k] += count
                if len(examples[k]) < 6:
                    examples[k].append(f"{group}/{p.parent.name}/{p.name}")
    out = {"keys_checked": len(secrets), "files": files, "matches": matches, "examples": examples,
           "zip_exists": (ROOT / "code.zip").is_file(), "stage_exists": (ROOT / "submission-stage").is_dir()}
    (Path(__file__).parent / "submission_scan.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "examples"}))


if __name__ == "__main__":
    main()
