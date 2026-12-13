"""Write redacted submission copies of transcripts (SUBMISSION.md, "Chat transcript ZIP").

From `code/`:

    python scripts/redact_transcript.py --out ../transcript-stage ../log.txt [more files or folders]

The originals are never changed. The output folder must be new or empty, and it must not hold a
source. Each finding becomes a label at the place where it occurs:

    [REDACTED:secret]      a value of --env-file (default: $ORCH_ENV_FILE), plain or JSON-escaped
    [REDACTED:credential]  a private key block, a token shape, a bearer token, a KEY=value or
                           "key": "value" assignment
    [REDACTED:email]       an e-mail address (documentation and tool domains stay)
    [REDACTED:user]        the local user name and each --name value, and the user folder of an
                           absolute path (`REDACTED` in a file name)

It prints counts only (never the matched text). Then it scans each copy with the rules of
`stage_submission.py` and exits 1 if a finding remains. Record the printed counts in `log.txt`
and review the copies before the upload: the rules are patterns, not a full privacy review.
A short password, a name without a word boundary, or a user folder with a space can stay.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stage_submission as S  # noqa: E402 - same folder; shares the scan rules

_KEY = rb"(?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----"
CREDENTIALS = (
    # a key block to its END line; without an END line, the header and the base64 lines after it
    re.compile(rb"-----BEGIN " + _KEY + rb"(?:.{0,20000}?-----END " + _KEY
               + rb"|(?:(?:\\[rn]|\s)+[A-Za-z0-9+/=]{16,})*)", re.S),
    S.PATTERNS["token-shape"],
    re.compile(rb"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"),
    re.compile(rb"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{20,}"),
    re.compile(rb"(?i)\b[A-Z0-9_]*(?:API_?KEY|SECRET|TOKEN|PASSWORD)\s*[=:]\s*['\"]?"
               rb"(?=[^\s'\"]*\d)(?=[^\s'\"]*[A-Za-z])[A-Za-z0-9_\-+/=.~]{12,}"),
    re.compile(rb"(?i)\"[a-z0-9_-]*(?:api_?key|secret|token|password)\"\s*:\s*\"[^\"\\]{8,}\""),
)
USER_FOLDERS = (
    re.compile(rb"(?i)(\b[A-Z]:(?:\\\\|\\|/)+(?:Users|Documents and Settings)(?:\\\\|\\|/)+)"
               rb"[^\\/\s\"'`|<>\[]+"),
    re.compile(rb"((?<![\w.])/(?:home|Users)/)[a-z_][\w.-]*(?=/)"),
)


def _label(kind: str) -> bytes:
    return f"[REDACTED:{kind}]".encode()


def _name_rx(name: str) -> re.Pattern:
    return re.compile(rb"(?i)(?<![A-Za-z0-9])" + re.escape(name.encode()) + rb"(?![A-Za-z0-9])")


def redact(data: bytes, secrets: list[bytes], names: set[str]) -> tuple[bytes, dict[str, int]]:
    """Return the redacted bytes and the number of replacements for each label."""
    counts = {"secret": 0, "credential": 0, "email": 0, "user": 0}
    forms = set(secrets) | {json.dumps(v.decode("utf-8", "replace"))[1:-1].encode() for v in secrets}
    for value in sorted(forms, key=len, reverse=True):
        counts["secret"] += data.count(value)
        data = data.replace(value, _label("secret"))
    for rx in CREDENTIALS:
        data, n = rx.subn(_label("credential"), data)
        counts["credential"] += n

    def email(m: re.Match) -> bytes:
        if S.SAFE_EMAIL_DOMAINS.search(m.group(0)):
            return m.group(0)
        counts["email"] += 1
        return _label("email")

    data = S.PATTERNS["email"].sub(email, data)
    for name in sorted(names, key=len, reverse=True):
        data, n = _name_rx(name).subn(_label("user"), data)
        counts["user"] += n
    for rx in USER_FOLDERS:
        data, n = rx.subn(lambda m: m.group(1) + _label("user"), data)
        counts["user"] += n
    return data, counts


def remaining(name: str, data: bytes, secrets: list[bytes], names: set[str]) -> list[str]:
    """Findings left in a copy. A path is a finding only when it still has a user folder."""
    hits = [h for h in S._scan_bytes(name, data, secrets, names) if not h.endswith(": absolute-local-path")]
    hits += [f"{name}:{S._line(data, m.start())}: user folder" for rx in USER_FOLDERS for m in rx.finditer(data)]
    return hits + [f"{name}:{S._line(data, m.start())}: credential" for rx in CREDENTIALS for m in rx.finditer(data)]


def _sources(paths: list[Path]) -> list[tuple[Path, Path]]:
    """(source file, path relative to the output folder)."""
    out = []
    for p in paths:
        if p.is_dir():
            out += [(f, Path(p.name) / f.relative_to(p)) for f in sorted(p.rglob("*")) if f.is_file()]
        elif p.is_file():
            out.append((p, Path(p.name)))
        else:
            raise SystemExit(f"not found: {p}")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="scripts/redact_transcript.py", description=__doc__.split("\n")[0])
    ap.add_argument("sources", nargs="+", type=Path, help="transcript files or folders (for example ../log.txt)")
    ap.add_argument("--out", type=Path, required=True, help="new or empty folder for the redacted copies")
    ap.add_argument("--name", action="append", default=[], help="another name to redact (repeatable)")
    ap.add_argument("--env-file", default=os.environ.get("ORCH_ENV_FILE"), help="KEY=VALUE secrets to redact")
    a = ap.parse_args(argv)
    out = a.out.resolve()
    files = _sources(a.sources)
    names = S.user_names() | {n for n in a.name if len(n) >= 3}

    def dest_of(rel: Path) -> Path:      # no user name in a file name of the copies
        text = rel.as_posix()
        for name in names:
            text = _name_rx(name).sub(b"REDACTED", text.encode()).decode()
        return Path(text)

    files = [(src, dest_of(rel)) for src, rel in files]
    problem = None
    if any(src.resolve().is_relative_to(out) for src, _ in files):
        problem = "the output folder holds a source"
    elif out.exists() and any(out.iterdir()):
        problem = "the output folder is not empty; give a new or empty folder"
    elif len({rel for _, rel in files}) != len(files):
        problem = "two sources have the same name in the output folder"
    elif a.env_file and not Path(a.env_file).is_file():
        problem = "the --env-file path is not a file"
    if problem:
        print(f"refused: {problem}")
        return 1
    secrets = S.secret_values(a.env_file)
    print(f"secret values loaded: {len(secrets)}; names: {len(names)}")
    left: list[str] = []
    for src, rel in files:
        data = src.read_bytes()
        if src.suffix.lower() in S.ARCHIVE_SUFFIXES or data.startswith(S.ARCHIVE_MAGIC):
            left.append(f"{rel.as_posix()}:0: archive; extract it and give the folder")
            continue
        if b"\x00" in data:
            left.append(f"{rel.as_posix()}:0: not UTF-8 text; convert it and run again")
            continue
        copy, counts = redact(data, secrets, names)
        dest = out / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(copy)
        print(f"{rel.as_posix()}: " + ", ".join(f"{k}={v}" for k, v in counts.items()))
        left += remaining(rel.as_posix(), copy, secrets, names)
    if left:
        print("\n".join(sorted(set(left))))
        print(f"FAIL: {len(set(left))} finding(s) remain")
        return 1
    print(f"OK: {len(files)} redacted file(s) in {dest_of(Path(out.name)).as_posix()}; the originals are unchanged")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
