"""CLI command handlers (see orchestrate/cli.py). Track B implements `probe`; the integrator fills the rest."""
from __future__ import annotations

import asyncio
import json
import sys
from datetime import datetime
from pathlib import Path

from orchestrate.config import CODE_DIR, load_settings


def cmd_probe(args) -> int:
    from orchestrate.llm.probe import probe

    settings = load_settings(getattr(args, "config", None))
    result = asyncio.run(probe(settings))
    print(json.dumps({k: v for k, v in result.items() if k != "usage"}, indent=1, ensure_ascii=False))
    print(json.dumps({"usage_overall": result["usage"]["overall"]}, ensure_ascii=False))
    return 0 if result["ok"] else 1


def _requests_path(settings, arg) -> Path:
    return Path(arg).resolve() if arg else settings.dataset_dir() / "marketing_requests.csv"


def _run(settings, requests_csv: Path, run_id: str, cases, output: Path, concurrency: int, partial: bool) -> int:
    from orchestrate.pipeline import run

    res = asyncio.run(run(settings, requests_csv, run_id, cases, output, concurrency, partial))
    s = res["summary"]
    print(json.dumps({"run_id": run_id, "accepted": len(s["accepted"]), "skipped": len(s["skipped"]),
                      "failed": s["failed"], "wall_s": s["wall_s"], "output": res["output"],
                      "csv_problems": res["problems"], "missing": res.get("missing")}, indent=1, ensure_ascii=False))
    if res["problems"]:
        return 2
    return 0 if not res.get("missing") else 3


def cmd_run(args) -> int:
    settings = load_settings(getattr(args, "config", None))
    run_id = args.run_id or datetime.now().strftime("run-%Y%m%d-%H%M%S")
    run_dir = settings.runs_dir() / run_id
    requests_csv = _requests_path(settings, args.requests)
    cases = [c.strip() for c in args.cases.split(",") if c.strip()] if args.cases else None
    output = Path(args.output).resolve() if args.output else settings.output_path()
    concurrency = args.concurrency or settings.run.concurrency
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "invocation.json").write_text(json.dumps(
        {"requests": str(requests_csv), "cases": cases, "output": str(output), "concurrency": concurrency,
         "partial": bool(args.partial), "config": getattr(args, "config", None)}, indent=1), encoding="utf-8")
    return _run(settings, requests_csv, run_id, cases, output, concurrency, bool(args.partial))


def cmd_resume(args) -> int:
    settings = load_settings(getattr(args, "config", None))
    run_dir = settings.runs_dir() / args.run_id
    inv_path = run_dir / "invocation.json"
    if not inv_path.is_file():
        print(f"no run {args.run_id} (missing {inv_path})")
        return 1
    inv = json.loads(inv_path.read_text(encoding="utf-8"))
    if inv.get("config"):
        settings = load_settings(inv["config"])
    return _run(settings, Path(inv["requests"]), args.run_id, inv["cases"], Path(inv["output"]),
                inv["concurrency"], inv["partial"])


def cmd_evaluate(args) -> int:
    from evaluation.harness import evaluate_rows, write_evaluation_md

    settings = load_settings(getattr(args, "config", None))
    run_dir = settings.runs_dir() / args.run_id if args.run_id else None
    if args.output_csv:
        out_csv = Path(args.output_csv).resolve()
    elif run_dir is not None:
        inv = json.loads((run_dir / "invocation.json").read_text(encoding="utf-8"))
        out_csv = run_dir / Path(inv["output"]).name
        if not out_csv.is_file():
            out_csv = run_dir / "output.partial.csv"
    else:
        print("give --run-id or --output-csv")
        return 1
    requests_csv = _requests_path(settings, args.requests)
    results = evaluate_rows(settings.dataset_dir(), requests_csv, out_csv, run_dir)
    report = Path(args.report) if args.report else CODE_DIR / "evaluation" / "evaluation.md"
    meta = {"run_id": args.run_id, "output_csv": str(out_csv), "requests": str(requests_csv)}
    if args.semantic:
        from evaluation import semantic as sem
        meta["semantic"] = asyncio.run(sem.grade(settings, results, out_csv, requests_csv))
    write_evaluation_md(results, report, meta)
    counts: dict[str, int] = {}
    for r in results:
        counts[r.verdict] = counts.get(r.verdict, 0) + 1
    print(json.dumps({"report": str(report), "verdicts": counts}, ensure_ascii=False))
    return 0 if not counts.get("fail") and not counts.get("missing") else 4


def cmd_report(args) -> int:
    from evaluation.harness import write_usage_md

    settings = load_settings(getattr(args, "config", None))
    run_dir = settings.runs_dir() / args.run_id
    path = CODE_DIR / "evaluation" / "usage_report.md"
    write_usage_md(run_dir, path)
    print(str(path))
    return 0


def cmd_inspect_case(args) -> int:
    from orchestrate.agent.loop import build_state
    from orchestrate.gateway import Dataset
    from orchestrate.ledger import Ledger
    from orchestrate.media import MediaService
    from orchestrate.obligations import Register

    settings = load_settings(getattr(args, "config", None))
    ds = Dataset(settings.dataset_dir())
    rows = {r.case_id: r for r in ds.requests(_requests_path(settings, args.requests))}
    if args.case_id not in rows:
        print(f"unknown case id {args.case_id}")
        return 1
    sb = ds.sandbox(rows[args.case_id])
    media = MediaService(settings.dataset_dir(), settings.runs_dir() / "media_cache")
    _, text = build_state(sb, settings, media, Ledger, Register)
    sys.stdout.reconfigure(encoding="utf-8")
    print(text)
    return 0
