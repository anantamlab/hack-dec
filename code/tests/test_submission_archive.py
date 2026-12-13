"""P5-16: run manifests and reports record relative paths; the code.zip stager/verifier rejects leaks.

Planted secrets and paths are built at runtime so this file itself passes the archive scan.
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import tempfile
import types
import zipfile
from pathlib import Path

import pytest

from orchestrate import commands
from orchestrate.config import CODE_DIR, REPO_ROOT, from_repo, repo_relative

_spec = importlib.util.spec_from_file_location("stage_submission", CODE_DIR / "scripts" / "stage_submission.py")
stage_submission = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(stage_submission)

WIN_PROFILE = "C:" + "\\" + "Users" + "\\" + "someone"
TOKEN = "sk-" + "proj-" + "A1b2C3d4E5f6G7h8I9j0K1l2M3"
PRIVATE_KEY = "-----BEGIN " + "RSA PRIVATE KEY-----"


# ---------------------------------------------------------------- path relativisation

@pytest.fixture
def near_tmp(tmp_path):
    """A temporary directory on the repository's drive. On hosted Windows runners the repository is on D:
    and pytest's tmp_path on C:; a path on another drive cannot be relative (repo_relative keeps it
    absolute by design), so the relative-path tests need a directory on the same drive."""
    if Path(tmp_path).resolve().drive.lower() == REPO_ROOT.resolve().drive.lower():
        yield tmp_path
        return
    d = Path(tempfile.mkdtemp(prefix="orch-test-", dir=REPO_ROOT.parent))
    try:
        yield d
    finally:
        shutil.rmtree(d, ignore_errors=True)


@pytest.mark.skipif(not REPO_ROOT.resolve().drive, reason="drive letters exist only on Windows")
def test_repo_relative_keeps_another_drive_absolute(tmp_path):
    p = (tmp_path / "x.csv").resolve()
    other = "Q:/" if not p.drive.upper().startswith("Q") else "R:/"
    assert repo_relative(p, other + "repo") == p.as_posix()
    assert from_repo(repo_relative(p, other + "repo")) == p


def test_repo_relative_has_no_drive_or_profile_and_round_trips(near_tmp):
    p = REPO_ROOT / "dataset" / "marketing_requests.csv"
    assert repo_relative(p) == "dataset/marketing_requests.csv"
    assert from_repo(repo_relative(p)) == p.resolve()
    rel = repo_relative(near_tmp / "x.csv")          # outside the repository, same drive (near_tmp)
    assert ":" not in rel and Path.home().name not in rel.split("/")
    assert from_repo(rel) == (near_tmp / "x.csv").resolve()
    assert repo_relative(REPO_ROOT / "dataset", CODE_DIR) == "../dataset"
    legacy = str((near_tmp / "old.csv").resolve())
    assert from_repo(legacy) == Path(legacy)        # old absolute manifests still resume


def _settings_file(tmp_path: Path) -> Path:
    cfg = tmp_path / "cfg.toml"
    cfg.write_text(f'[paths]\nruns = "{(tmp_path / "runs").as_posix()}"\n', encoding="utf-8")
    return cfg


def test_invocation_json_is_relative_and_resume_resolves_it(near_tmp, monkeypatch):
    cfg = _settings_file(near_tmp)
    calls = []
    monkeypatch.setattr(commands, "_run", lambda *a: calls.append(a) or 0)
    req = REPO_ROOT / "dataset" / "sample_marketing_requests.csv"
    out = near_tmp / "out" / "output.csv"
    args = types.SimpleNamespace(config=str(cfg), run_id="r1", requests=str(req), cases=None, output=str(out),
                                 concurrency=2, partial=False)
    assert commands.cmd_run(args) == 0
    inv = json.loads((near_tmp / "runs" / "r1" / "invocation.json").read_text(encoding="utf-8"))
    for key in ("requests", "output", "config"):
        assert ":" not in inv[key] and not inv[key].startswith("/"), (key, inv[key])
    assert inv["requests"] == "dataset/sample_marketing_requests.csv"
    assert commands.cmd_resume(types.SimpleNamespace(config=str(cfg), run_id="r1")) == 0
    _, requests_csv, _, _, output, _, _ = calls[-1]
    assert requests_csv == req.resolve() and output == out.resolve()


def test_evaluate_passes_relative_paths_to_the_report(near_tmp, monkeypatch):
    import evaluation.harness

    cfg = _settings_file(near_tmp)
    run = near_tmp / "runs" / "r2"
    run.mkdir(parents=True)
    (run / "invocation.json").write_text(json.dumps({"output": "output.csv"}), encoding="utf-8")
    (run / "output.csv").write_text("case_id\n", encoding="utf-8")
    seen = []
    monkeypatch.setattr(evaluation.harness, "main", lambda argv: seen.append(argv) or 0)
    args = types.SimpleNamespace(config=str(cfg), run_id="r2", output_csv=None, requests=None, report=None,
                                 semantic=False)
    assert commands.cmd_evaluate(args) == 0
    argv = seen[0]
    printed = {k: argv[argv.index(k) + 1] for k in ("--requests", "--output-csv", "--dataset", "--run-dir")}
    for k, v in printed.items():
        assert ":" not in v and not v.startswith("/"), (k, v)


# ---------------------------------------------------------------- stager / verifier

README = """# Demo

## Setup

```bash
uv pip install -r requirements.txt --python .venv
```

## Reproduce `output.csv`

```bash
python main.py --config configs/muse-ember.toml run --requests ../dataset/marketing_requests.csv --run-id repro --output ../output.csv
```
"""


def _fixture(tmp_path: Path):
    code = tmp_path / "code"
    for rel, text in {"README.md": README, "main.py": "print('hi')\n", "requirements.txt": "pydantic\n",
                      "configs/muse-ember.toml": "[primary]\n", "evaluation/evaluation.md": "stale\n",
                      "orchestrate/__init__.py": ""}.items():
        (code / rel).parent.mkdir(parents=True, exist_ok=True)
        (code / rel).write_text(text, encoding="utf-8")
    for junk in (".venv/lib/x.py", "orchestrate/__pycache__/a.pyc", "config.toml", ".env", "runs/r/x.json"):
        (code / junk).parent.mkdir(parents=True, exist_ok=True)
        (code / junk).write_text("junk\n", encoding="utf-8")
    run = tmp_path / "runs" / "final"
    (run / "traces").mkdir(parents=True)
    (run / "evaluation.md").write_text(
        "# Evaluation report\n\n## Run\n\n- dataset: `../dataset`\n\n## Verdict per case\n\n"
        "| case_id | Verdict | Failures |\n| --- | --- | --- |\n| case_a | pass | - |\n| case_b | fail | X |\n",
        encoding="utf-8")
    (run / "usage_report.md").write_text("# Token usage\n\n- requests in the run: 2\n", encoding="utf-8")
    (run / "run.json").write_text(json.dumps({"requests_csv": "dataset/marketing_requests.csv"}), encoding="utf-8")
    for cid in ("case_a", "case_b"):
        (run / "traces" / f"{cid}.jsonl").write_text('{"event": "case_start"}\n', encoding="utf-8")
    dataset = tmp_path / "dataset"
    dataset.mkdir()
    (dataset / "brief.md").write_text("dataset brief " * 10, encoding="utf-8")
    return code, run, dataset


def _build(tmp_path, code, run, secrets=(), names=frozenset()):
    stage_dir, zip_path = tmp_path / "submission-stage", tmp_path / "code.zip"
    assert stage_submission.stage(code, run, ["case_a", "case_b"], stage_dir) == []
    stage_submission.build_zip(stage_dir, zip_path)
    return stage_submission.verify_zip(zip_path, ["case_a", "case_b"], list(secrets), tmp_path / "dataset",
                                       set(names))


def test_clean_stage_passes_and_excludes_junk(tmp_path):
    code, run, _ = _fixture(tmp_path)
    assert _build(tmp_path, code, run) == []
    with zipfile.ZipFile(tmp_path / "code.zip") as z:
        names = set(z.namelist())
        assert z.read("evaluation/evaluation.md").startswith(b"# Evaluation report")   # run report, not stale
    assert {"README.md", "main.py", "evaluation/usage_report.md", "evaluation/traces/case_a.jsonl",
            "evaluation/run/run.json"} <= names
    assert not any(n.startswith((".venv", "runs/")) or "__pycache__" in n or n in {".env", "config.toml"}
                   for n in names)


def test_build_is_deterministic(tmp_path):
    code, run, _ = _fixture(tmp_path)
    _build(tmp_path, code, run)
    first = (tmp_path / "code.zip").read_bytes()
    _build(tmp_path, code, run)
    assert (tmp_path / "code.zip").read_bytes() == first and (tmp_path / "code.zip.prev").is_file()


@pytest.mark.parametrize("planted, rule", [
    ("token = '" + TOKEN + "'\n", "token-shape"),
    (PRIVATE_KEY + "\n", "private-key"),
    ("path = '" + WIN_PROFILE + "\\\\x'\n", "absolute-local-path"),
    ('{"p": "' + WIN_PROFILE.replace("\\", "\\\\") + '\\\\x"}\n', "absolute-local-path"),
    ("see /home/" + "someone/x\n", "absolute-local-path"),
    ("mail " + "jane.doe" + "@" + "corp-mail.io\n", "email"),
])
def test_planted_leak_fails_with_file_line_and_rule(tmp_path, planted, rule):
    code, run, _ = _fixture(tmp_path)
    (code / "orchestrate" / "leak.py").write_text("# ok\n" + planted, encoding="utf-8")
    assert "orchestrate/leak.py:2: " + rule in _build(tmp_path, code, run)


def test_configured_secret_value_and_user_name_fail_without_printing_them(tmp_path, capsys):
    code, run, dataset = _fixture(tmp_path)
    secret = "v" + "3ry-s3cret-" + "value-123"
    env = tmp_path / "secrets.env"
    env.write_text(f"SOME_API_KEY={secret}\n", encoding="utf-8")
    (code / "orchestrate" / "cfg.py").write_text(f"X = 1\nY = '{secret}'\nOWNER = 'zed{'q'}user'\n",
                                                 encoding="utf-8")
    stage_dir, zip_path = tmp_path / "submission-stage", tmp_path / "code.zip"
    reqs = tmp_path / "req.csv"
    reqs.write_text("case_id,brief\ncase_a,x\ncase_b,y\n", encoding="utf-8")
    rc = stage_submission.main(["--code", str(code), "--run-id", "final", "--runs", str(tmp_path / "runs"), "--requests", str(reqs),
                                "--dataset", str(dataset), "--stage", str(stage_dir), "--zip", str(zip_path),
                                "--env-file", str(env)])
    printed = capsys.readouterr().out
    assert rc == 1 and "orchestrate/cfg.py:2: configured secret value" in printed and secret not in printed
    hits = stage_submission.verify_zip(zip_path, ["case_a", "case_b"], [], dataset, {"zedquser"})
    assert "orchestrate/cfg.py:3: local user name" in hits


def test_nested_archive_dataset_copy_and_verdict_gaps_fail(tmp_path):
    code, run, dataset = _fixture(tmp_path)
    (code / "blob.dat").write_bytes(b"PK\x03\x04" + b"\0" * 40)                # archive magic, innocent name
    (code / "brief_copy.md").write_bytes((dataset / "brief.md").read_bytes())   # exact dataset copy
    ev = (run / "evaluation.md").read_text(encoding="utf-8").replace("| case_b | fail | X |\n", "")
    (run / "evaluation.md").write_text(ev + "| case_a | pass | - |\n", encoding="utf-8")
    hits = _build(tmp_path, code, run)
    assert "blob.dat:0: nested archive" in hits
    assert "brief_copy.md:0: exact copy of dataset/brief.md" in hits
    assert "evaluation/evaluation.md:0: no verdict for scored case case_b" in hits
    assert any(h.startswith("evaluation/evaluation.md:") and "more than one verdict for case_a" in h for h in hits)
    # a .zip member added by hand (the stager itself never copies archives)
    with zipfile.ZipFile(tmp_path / "code.zip", "a") as z:
        z.writestr("inner.zip", b"PK\x05\x06" + b"\0" * 18)
    hits = stage_submission.verify_zip(tmp_path / "code.zip", ["case_a", "case_b"], [], dataset, set())
    assert "inner.zip:0: nested archive" in hits


def test_readme_needs_setup_and_one_reproduce_command(tmp_path):
    code, run, _ = _fixture(tmp_path)
    (code / "README.md").write_text(README.replace("--output ../output.csv", "--output ../output.csv\n"
                                                   "python main.py run --run-id second"), encoding="utf-8")
    assert any("exactly one" in h for h in _build(tmp_path, code, run))
    (code / "README.md").write_text(README.replace("configs/muse-ember.toml", "configs/missing.toml"),
                                    encoding="utf-8")
    assert any("not in the archive" in h for h in _build(tmp_path, code, run))


def test_missing_config_file_fails_loudly(tmp_path):
    from orchestrate.config import load_settings

    with pytest.raises(FileNotFoundError):
        load_settings(tmp_path / "no-such.toml")   # e.g. the README command run outside code/
