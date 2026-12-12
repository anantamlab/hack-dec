"""CLI command handlers (see orchestrate/cli.py). Track B implements `probe`; the integrator fills the rest."""
from __future__ import annotations

import asyncio
import json

from orchestrate.config import load_settings


def cmd_probe(args) -> int:
    from orchestrate.llm.probe import probe

    settings = load_settings(getattr(args, "config", None))
    result = asyncio.run(probe(settings))
    print(json.dumps({k: v for k, v in result.items() if k != "usage"}, indent=1, ensure_ascii=False))
    print(json.dumps({"usage_overall": result["usage"]["overall"]}, ensure_ascii=False))
    return 0 if result["ok"] else 1


def cmd_run(args) -> int:
    raise NotImplementedError("run: wired by the integrator")


def cmd_resume(args) -> int:
    raise NotImplementedError("resume: wired by the integrator")


def cmd_evaluate(args) -> int:
    raise NotImplementedError("evaluate: wired by the integrator")


def cmd_report(args) -> int:
    raise NotImplementedError("report: wired by the integrator")


def cmd_inspect_case(args) -> int:
    raise NotImplementedError("inspect-case: wired by the integrator")
