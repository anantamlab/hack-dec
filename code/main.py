"""Entry point: `python code/main.py <command>` (no command means `run`). See orchestrate/cli.py.

`evaluate --harness-version {1,2,2.1}` (default 2.1) selects the evaluator version; the flag is read here and
passed to evaluation.harness through env EVAL_HARNESS_VERSION, so the agent CLI stays unchanged.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def _harness_version(argv: list[str]) -> list[str]:
    """Remove `--harness-version N` from an `evaluate` command line and export it."""
    if not argv or argv[0] != "evaluate":
        return argv
    out, i = [], 0
    while i < len(argv):
        a = argv[i]
        if a == "--harness-version" or a.startswith("--harness-version="):
            val = a.split("=", 1)[1] if "=" in a else (argv[i + 1] if i + 1 < len(argv) else "")
            i += 1 if "=" in a else 2
            if val not in ("1", "2", "2.1"):
                raise SystemExit("--harness-version must be 1, 2 or 2.1")
            os.environ["EVAL_HARNESS_VERSION"] = val
            continue
        out.append(a)
        i += 1
    return out


if __name__ == "__main__":
    from orchestrate.cli import main  # noqa: E402

    raise SystemExit(main(_harness_version(sys.argv[1:])))
