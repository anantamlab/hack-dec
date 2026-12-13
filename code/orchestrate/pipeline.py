"""Run glue: dataset -> per-case agent -> runner checkpoints -> output CSV (request order kept)."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from pathlib import Path

from .agent.prompts import PROMPT_VERSION
from .config import repo_relative


def config_digest(settings) -> str:
    """Digest of every setting that changes model behaviour. Secrets are names only, never values."""
    d = settings.model_dump(mode="json")
    d.pop("paths", None)
    d.get("run", {}).pop("concurrency", None)
    d["prompt_version"] = PROMPT_VERSION
    return hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest()[:16]


def build_digest(root: Path | None = None) -> str:
    """Digest of the orchestrate package source (every file except bytecode; CRLF read as LF).
    A file hash, not git: the submission archive has no .git. Computed once per run."""
    root = Path(root) if root is not None else Path(__file__).resolve().parent
    h = hashlib.sha256()
    for f in sorted(root.rglob("*")):
        if not f.is_file() or "__pycache__" in f.parts or f.suffix in (".pyc", ".pyo"):
            continue
        h.update(f.relative_to(root).as_posix().encode() + b"\0")
        h.update(f.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()[:16]


def media_identity(sb, media) -> dict:
    """Content hashes of every media file the case can see (all ads in its sandbox)."""
    paths = sorted({m.path for ad in sb.ads for m in ad.media})
    files = {path: (media.content_sha256(path) or "MISSING")[:16] for path in paths}
    digest = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()[:16]
    return {"media": digest, "media_files": files}


def build_services(settings, run_dir: Path):
    from .gateway import Dataset
    from .llm.cache import ResponseCache
    from .llm.openai_compat import OpenAICompatClient
    from .llm.usage import UsageMeter
    from .media import MediaService
    root = settings.dataset_dir()
    meter = UsageMeter()
    cache = ResponseCache(settings.runs_dir() / "cache") if getattr(settings.run, "response_cache", False) else None  # off: a replay would repeat a failure
    client = OpenAICompatClient(settings.primary, meter, cache)
    advisor = None
    if settings.advisor.enabled:
        try:
            from .advisor.scaledown import Advisor
            adv_cache = ResponseCache(settings.runs_dir() / "advisor_cache") if settings.advisor.cache else None
            advisor = Advisor(settings.advisor, meter, adv_cache)
        except Exception:  # noqa: BLE001  advisory path is optional
            advisor = None
    media = MediaService(root, settings.runs_dir() / "media_cache")
    return Dataset(root), meter, client, advisor, media


async def run(settings, requests_csv: Path, run_id: str, case_ids: list[str] | None, output: Path,
              concurrency: int, partial: bool) -> dict:
    from .agent.loop import solve_case
    from .assemble import validate_csv, write_csv
    from .ledger import Ledger
    from .obligations import Register
    from .runner import CaseResult, IncompleteRunError, collect_rows, run_cases

    run_dir = settings.runs_dir() / run_id
    dataset, meter, client, advisor, media = build_services(settings, run_dir)
    rows = dataset.requests(requests_csv)
    by_id = {r.case_id: r for r in rows}
    order = [r.case_id for r in rows] if not case_ids else [c for c in case_ids if c in by_id]
    unknown = sorted(set(case_ids or []) - set(by_id))
    if unknown:
        raise SystemExit(f"unknown case ids: {unknown}")
    digest = config_digest(settings)
    sandboxes: dict[str, object] = {}

    def sandbox(cid: str):
        if cid not in sandboxes:
            sandboxes[cid] = dataset.sandbox(by_id[cid])
        return sandboxes[cid]

    async def solve(ctx) -> CaseResult:
        sb = sandbox(ctx.case_id)
        out = await solve_case(sb, settings=settings, client=client, advisor=advisor, media=media,
                               ledger_cls=Ledger, register_cls=Register, trace_sink=ctx.trace, meter=meter)
        detail = {k: v for k, v in asdict(out).items() if k not in ("row",)}
        ctx.checkpoint({"turns": out.turns, "status": out.status})
        return CaseResult(case_id=ctx.case_id, status=out.status, config_digest=digest, sandbox_digest=sb.digest,
                          row=out.row, error=out.reason, detail=detail)

    build = build_digest()

    def identity(cid: str) -> dict:  # P5-13: an accepted row is reused only when all of these match
        sb = sandbox(cid)
        return {"build": build, "config": digest, "evidence": sb.digest, **media_identity(sb, media)}

    summary = await run_cases(order, solve, run_dir, concurrency, settings.agent.case_timeout_s,
                              config_digest=digest, sandbox_digest=lambda c: sandbox(c).digest, meter=meter,
                              run_meta={"requests_csv": repo_relative(requests_csv), "prompt_version": PROMPT_VERSION,
                                        "model": settings.primary.model, "partial": partial,
                                        "build_digest": build},
                              case_identity=identity)
    result = {"summary": summary.to_dict(), "output": None, "problems": []}
    try:
        out_rows = collect_rows(run_dir, order)
    except IncompleteRunError as e:
        result["missing"] = e.missing
        if not partial:
            return result  # a complete CSV only when every case is accepted; never a code-made row
        out_rows = [r for r in _accepted_rows(run_dir, order)]
        output = output.with_name("output.partial.csv")
    write_csv(out_rows, output)
    write_csv(out_rows, run_dir / output.name)
    result["output"] = str(output)
    result["problems"] = validate_csv(output, [r.case_id for r in out_rows])
    return result


def _accepted_rows(run_dir: Path, order: list[str]):
    from .contracts.plan import OutputRow
    from .runner import load_case
    for cid in order:
        rec = load_case(run_dir, cid)
        if rec and rec.get("status") == "accepted" and rec.get("row"):
            yield OutputRow(**rec["row"])
