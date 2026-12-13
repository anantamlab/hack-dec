"""Command line interface (frozen argument names; handlers are wired by the integrator)."""
from __future__ import annotations

import argparse
import importlib


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="main.py", description="Campaign budget planning agent")
    p.add_argument("--config", help="extra TOML config file")
    sub = p.add_subparsers(dest="command")

    r = sub.add_parser("run", help="run the agent on requests; writes output.csv when every case is accepted")
    r.add_argument("--requests", help="requests CSV (default dataset/marketing_requests.csv)")
    r.add_argument("--cases", help="comma-separated case ids to run (subset)")
    r.add_argument("--run-id", help="run directory name under runs/ (default: timestamp)")
    r.add_argument("--output", help="output CSV path (default: repository root output.csv)")
    r.add_argument("--concurrency", type=int)
    r.add_argument("--partial", action="store_true", help="also write output.partial.csv (debug only)")

    s = sub.add_parser("resume", help="continue a run")
    s.add_argument("--run-id", required=True)

    e = sub.add_parser("evaluate", help="evaluate a run; writes evaluation/evaluation.md")
    e.add_argument("--run-id")
    e.add_argument("--output-csv", help="evaluate this CSV instead of a run's output")
    e.add_argument("--requests")
    e.add_argument("--report", help="markdown path (default runs/<id>/evaluation.md; code/evaluation.md without --run-id)")
    e.add_argument("--semantic", action="store_true", help="also run the model-graded rubric")
    e.add_argument("--harness-version", choices=["1", "2", "2.1"],
                   help="evaluator version (default 2.1; env EVAL_HARNESS_VERSION)")

    u = sub.add_parser("report", help="write evaluation/usage_report.md for a run")
    u.add_argument("--run-id", required=True)

    sub.add_parser("probe", help="complete-exchange test of the primary model and ScaleDown")

    i = sub.add_parser("inspect-case", help="print the dossier of one case")
    i.add_argument("case_id")
    i.add_argument("--requests")
    return p


HANDLERS = {
    "run": "orchestrate.commands:cmd_run",
    "resume": "orchestrate.commands:cmd_resume",
    "evaluate": "orchestrate.commands:cmd_evaluate",
    "report": "orchestrate.commands:cmd_report",
    "probe": "orchestrate.commands:cmd_probe",
    "inspect-case": "orchestrate.commands:cmd_inspect_case",
}


def main(argv: list[str]) -> int:
    args = build_parser().parse_args(argv)
    cmd = args.command or "run"
    if args.command is None:
        args = build_parser().parse_args(["run", *argv])
    mod, fn = HANDLERS[cmd].split(":")
    return int(getattr(importlib.import_module(mod), fn)(args) or 0)
