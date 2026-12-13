"""Phase 5.5: redacted submission copies of transcripts (`scripts/redact_transcript.py`).

Planted secrets and paths are built at runtime so this file itself passes the archive scan.
"""
from __future__ import annotations

import importlib.util
import json
import sys

import pytest

from orchestrate.config import CODE_DIR

_spec = importlib.util.spec_from_file_location("redact_transcript", CODE_DIR / "scripts" / "redact_transcript.py")
redact_transcript = importlib.util.module_from_spec(_spec)
sys.modules["redact_transcript"] = redact_transcript
_spec.loader.exec_module(redact_transcript)

NAME = "som" + "eone"
USERS = "C:" + "\\" + "Users" + "\\"
PROFILE = USERS + NAME + "\\" + "Desktop" + "\\" + "work"
TOKEN = "sk-" + "proj-" + "A1b2C3d4E5f6G7h8I9j0K1l2M3"
BEGIN, END = "-----BEGIN " + "RSA PRIVATE KEY-----", "-----END " + "RSA PRIVATE KEY-----"
KEY = BEGIN + "\nMIIBOgIBAAJBAK\nq8Zt\n" + END
MAIL = "owner" + "@" + "mail.somewhere.org"
SECRET = 'plain "secret" value 0001'
LOG = (f"## [2026-12-13T10:00:00+05:30] SESSION START\n\nRepo Root: {PROFILE}\n"
       f"User Prompt:\nUse {TOKEN} and write to {MAIL}.\n{KEY}\n"
       f"Actions:\n- ran with value {SECRET}\n- kept noreply" + "@" + "anthropic.com\n")


@pytest.fixture(autouse=True)
def host_independent(monkeypatch):
    """No name and no secret file of the host that runs the test."""
    monkeypatch.setattr(redact_transcript.S, "user_names", lambda: set())
    monkeypatch.delenv("ORCH_ENV_FILE", raising=False)


def _run(tmp_path, capsys, stage="stage"):
    env = tmp_path / "keys.env"
    env.write_text(f"PROVIDER_KEY={SECRET}\n", encoding="utf-8")
    src = tmp_path / "repo" / "log.txt"
    src.parent.mkdir(exist_ok=True)
    src.write_bytes(LOG.encode())
    rc = redact_transcript.main([str(src), "--out", str(tmp_path / stage), "--name", NAME, "--env-file", str(env)])
    return rc, src, tmp_path / stage / "log.txt", capsys.readouterr().out


def test_copy_is_redacted_and_the_original_is_unchanged(tmp_path, capsys):
    rc, src, copy, printed = _run(tmp_path, capsys)
    assert rc == 0 and src.read_bytes() == LOG.encode()
    text = copy.read_bytes().decode()
    for planted in (NAME, TOKEN, MAIL, SECRET, "MIIBOgIBAAJBAK", "q8Zt"):
        assert planted not in text and planted not in printed
    assert "Repo Root: " + USERS + "[REDACTED:user]\\Desktop\\work\n" in text
    assert "Use [REDACTED:credential] and write to [REDACTED:email].\n[REDACTED:credential]\nActions:" in text
    assert "value [REDACTED:secret]\n" in text and "noreply@anthropic.com" in text
    assert "\r" not in text and text.count("\n") == LOG.count("\n") - 3     # the key block was 4 lines
    assert "log.txt: secret=1, credential=2, email=1, user=1" in printed
    assert sorted(f.name for f in copy.parent.iterdir()) == ["log.txt"]


def test_second_run_gives_the_same_copy_in_a_new_folder(tmp_path, capsys):
    _, _, first, _ = _run(tmp_path, capsys)
    rc, _, second, _ = _run(tmp_path, capsys, "stage2")
    assert rc == 0 and second.read_bytes() == first.read_bytes()
    assert redact_transcript.redact(first.read_bytes(), [SECRET.encode()], {NAME})[0] == first.read_bytes()


@pytest.mark.parametrize("planted,label", [
    (USERS + "another" + "\\" + "notes", USERS + "[REDACTED:user]\\notes"),
    ("/ho" + "me/another/notes", "/ho" + "me/[REDACTED:user]/notes"),
    ('{"api_key": "A1b2C3d4E5f6"}', "{[REDACTED:credential]}"),
    ("Authorization: Bearer abcDEF123456.abcDEF123456-x", "Authorization: [REDACTED:credential]"),
    ("AZURE_API_KEY=ab12+cd34/ef56==", "[REDACTED:credential]"),
    ("-----BEGIN " + "PGP PRIVATE KEY BLOCK-----\nlQOYBGabcdEFGHijklmn\n-----END " + "PGP PRIVATE KEY BLOCK-----",
     "[REDACTED:credential]"),
    (json.dumps(SECRET), '"[REDACTED:secret]"'),
])
def test_forms_that_are_redacted(planted, label):
    copy, counts = redact_transcript.redact(f"before {planted} after\n".encode(), [SECRET.encode()], set())
    assert copy.decode() == f"before {label} after\n" and sum(counts.values()) == 1
    assert redact_transcript.remaining("f", copy, [SECRET.encode()], set()) == []


def test_key_header_without_an_end_line_keeps_the_text_after_it():
    text = f"The scan rule looks for {BEGIN} headers.\nNext entry stays.\n"
    copy, counts = redact_transcript.redact(text.encode(), [], set())
    assert copy.decode() == "The scan rule looks for [REDACTED:credential] headers.\nNext entry stays.\n"
    assert counts["credential"] == 1


@pytest.mark.parametrize("case", ["holds_source", "not_empty", "same_name", "no_env_file"])
def test_refusals_change_nothing(tmp_path, capsys, case):
    src = tmp_path / "repo" / "log.txt"
    src.parent.mkdir()
    src.write_bytes(LOG.encode())
    stage = tmp_path / "stage"
    args = [str(src), "--out", str(stage)]
    if case == "holds_source":
        args = [str(src), "--out", str(tmp_path)]
    elif case == "not_empty":
        stage.mkdir()
        (stage / "notes.txt").write_text("keep\n", encoding="utf-8")
    elif case == "same_name":
        other = tmp_path / "other" / "log.txt"
        other.parent.mkdir()
        other.write_bytes(b"x\n")
        args.insert(0, str(other))
    else:
        args += ["--env-file", str(tmp_path / "absent.env")]
    assert redact_transcript.main(args) == 1
    assert "refused" in capsys.readouterr().out and src.read_bytes() == LOG.encode()
    assert not (stage / "log.txt").exists()


def test_folder_source_keeps_its_layout_without_the_name(tmp_path, capsys):
    folder = tmp_path / ("C--Users-" + NAME + "-proj")
    trace = folder / "tool" / "session.jsonl"
    trace.parent.mkdir(parents=True)
    cwd = '{"cwd": "' + USERS.replace("\\", "\\\\") + "%s" + '\\\\work"}\n'      # JSON form: doubled backslashes
    trace.write_text(cwd % NAME, encoding="utf-8")
    assert redact_transcript.main([str(folder), "--out", str(tmp_path / "stage"), "--name", NAME]) == 0
    copy = tmp_path / "stage" / "C--Users-REDACTED-proj" / "tool" / "session.jsonl"
    assert copy.read_text(encoding="utf-8") == cwd % "[REDACTED:user]"
    assert NAME not in capsys.readouterr().out


@pytest.mark.parametrize("name,data,word", [("old.zip", b"PK\x03\x04rest", "archive"),
                                            ("wide.txt", "text".encode("utf-16"), "UTF-8")])
def test_archive_and_wide_text_fail(tmp_path, capsys, name, data, word):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / name).write_bytes(data)
    assert redact_transcript.main([str(tmp_path / "src"), "--out", str(tmp_path / "stage")]) == 1
    assert word in capsys.readouterr().out and not (tmp_path / "stage" / "src" / name).exists()
