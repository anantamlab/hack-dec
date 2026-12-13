"""Report writers: evaluation.md (one verdict per case) and usage_report.md (tokens and cost).

Run-directory files follow CONTRACTS.md section 5. Every field is optional here: a missing or
differently named field is reported as "n/a", never as an error.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from orchestrate.contracts.verdict import CaseEvaluation

from . import codes

REPO = Path(__file__).resolve().parents[2]
ARCHETYPES = REPO / "analysis" / "raw" / "archetype_labels.json"


def _load_json(path: Path) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _cell(text: Any) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def _semantic_cell(sem: dict) -> str:
    """Short semantic summary: rubric result and failed criteria; reasons stay in the JSON output."""
    rubric = sem.get("rubric") or "unverified"
    if rubric == "fail" and sem.get("failed"):
        return f"semantic fail: {sem['failed']}"
    if rubric in ("pass", "fail", "error"):
        return f"semantic {rubric}"
    return str(rubric)


def _codes(vs) -> str:
    c = Counter(v.code for v in vs)
    return ", ".join(f"{k}" + (f" x{n}" if n > 1 else "") for k, n in sorted(c.items())) or "-"


# ------------------------------------------------------------------------------------------
# run directory readers (tolerant)
# ------------------------------------------------------------------------------------------
_ALIASES = {
    "calls": ("calls", "n_calls", "requests", "count"),
    "input": ("input", "input_tokens", "prompt_tokens"),
    "cached": ("cached", "cached_tokens", "cached_input_tokens"),
    "output": ("output", "output_tokens", "completion_tokens"),
    "reasoning": ("reasoning", "reasoning_tokens"),
    "image": ("image", "image_tokens"),
    "cost": ("cost", "cost_usd", "estimated_cost_usd"),
}


def _num(d: dict, key: str) -> float | None:
    for k in _ALIASES[key]:
        v = d.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return v
    return None


def usage_rows(usage: Any) -> list[dict]:
    """Normalise usage.json into [{provider, model, calls, input, cached, output, reasoning, image, cost}]."""
    if not isinstance(usage, dict):
        return []
    entries: list[tuple[str, dict]] = []
    for key in ("by_model", "models", "per_model", "providers", "by_provider_model", "totals_by_model"):
        block = usage.get(key)
        if isinstance(block, list):
            entries = [(f"{e.get('provider', '?')}/{e.get('model', '?')}", e) for e in block if isinstance(e, dict)]
            break
        if isinstance(block, dict):
            for name, e in block.items():
                if isinstance(e, dict) and any(_num(e, k) is not None for k in ("calls", "input", "output")):
                    entries.append((name, e))
                elif isinstance(e, dict):  # provider -> model -> numbers
                    for m, e2 in e.items():
                        if isinstance(e2, dict):
                            entries.append((f"{name}/{m}", e2))
            break
    out = []
    for name, e in entries:
        provider = e.get("provider") or (name.split("/", 1)[0] if "/" in name else name.split(":", 1)[0])
        model = e.get("model") or (name.split("/", 1)[1] if "/" in name else name.split(":", 1)[-1])
        row = {"provider": provider, "model": model}
        for k in _ALIASES:
            row[k] = _num(e, k)
        out.append(row)
    return out


def read_run(run_dir: Path | None) -> dict:
    info: dict[str, Any] = {"run": None, "usage": None, "cases": {}}
    if run_dir is None:
        return info
    run_dir = Path(run_dir)
    info["run"] = _load_json(run_dir / "run.json")
    info["usage"] = _load_json(run_dir / "usage.json")
    for p in sorted((run_dir / "cases").glob("*.json")) if (run_dir / "cases").is_dir() else []:
        d = _load_json(p)
        if isinstance(d, dict):
            info["cases"][p.stem] = d
    return info


def run_stats(info: dict) -> dict:
    cases = info["cases"]
    status = Counter(str(c.get("status", "unknown")) for c in cases.values())
    walls = [c.get("wall_time_s") or c.get("wall_s") or c.get("wall_time") for c in cases.values()]
    walls = [w for w in walls if isinstance(w, (int, float))]
    tools: dict[str, Counter] = defaultdict(Counter)
    for c in cases.values():
        for t in c.get("tool_calls") or []:
            if isinstance(t, dict):
                tools[str(t.get("name", "?"))]["ok" if t.get("ok", True) else "error"] += 1
    attempts = [c.get("attempts") for c in cases.values()]
    attempts = [len(a) if isinstance(a, list) else a for a in attempts]
    attempts = [a for a in attempts if isinstance(a, (int, float))]
    run = info["run"] if isinstance(info["run"], dict) else {}
    runtime = None
    try:
        start, end = run.get("start") or run.get("started_at"), run.get("end") or run.get("ended_at")
        if start and end:
            runtime = (datetime.fromisoformat(str(end)) - datetime.fromisoformat(str(start))).total_seconds()
    except ValueError:
        runtime = None
    return {"status": dict(status), "wall_total_s": sum(walls) if walls else None,
            "wall_mean_s": sum(walls) / len(walls) if walls else None, "runtime_s": runtime,
            "tools": {k: dict(v) for k, v in sorted(tools.items())},
            "attempts_mean": sum(attempts) / len(attempts) if attempts else None, "n_cases": len(cases)}


# ------------------------------------------------------------------------------------------
# evaluation.md
# ------------------------------------------------------------------------------------------
def write_evaluation_md(results: Iterable[CaseEvaluation], path: Path, run_meta: dict) -> None:
    results = list(results)
    lines: list[str] = ["# Evaluation report", ""]
    lines.append("Mechanical checks are deterministic (independent recomputation from `dataset/`). "
                 "Semantic results are model-graded and reported separately; `unverified` means not run.")
    lines.append("")
    lines.append("## Run")
    lines.append("")
    for k, v in sorted(run_meta.items()):
        if k in ("api_key", "key", "secret"):
            continue
        lines.append(f"- {k}: `{_cell(v)}`")
    lines.append("")
    verdicts = Counter(r.verdict for r in results)
    n = len(results) or 1
    lines += ["## Summary", "", "| Verdict | Cases | Share |", "| --- | ---: | ---: |"]
    for v in ("pass", "pass_with_warnings", "fail", "missing"):
        lines.append(f"| {v} | {verdicts.get(v, 0)} | {100 * verdicts.get(v, 0) / n:.1f}% |")
    matches = Counter(str(r.metrics.get("allocation_match")) for r in results if "allocation_match" in r.metrics)
    if matches:
        lines += ["", "Allocation match against reference plans: " +
                  ", ".join(f"{k} {v}" for k, v in sorted(matches.items()))]
    gaps = [r.metrics.get("objective_gap") for r in results if isinstance(r.metrics.get("objective_gap"), (int, float))]
    if gaps:
        lines.append(f"Structural oracle: {sum(1 for g in gaps if g > 1e-6)} of {len(gaps)} plans below the "
                     "oracle objective (warning only; text clauses can lower the true optimum).")
    lines += ["", "## Checks", "", "| Code | Kind | Cases | Meaning |", "| --- | --- | ---: | --- |"]
    per_code: dict[tuple[str, str], set] = defaultdict(set)
    for r in results:
        for v in r.mechanical_failures:
            per_code[(v.code, "fail")].add(r.case_id)
        for v in r.mechanical_warnings:
            per_code[(v.code, "warn")].add(r.case_id)
    for (code, kind), cases in sorted(per_code.items(), key=lambda kv: (kv[0][1], -len(kv[1]), kv[0][0])):
        lines.append(f"| `{code}` | {kind} | {len(cases)} | {_cell(codes.ALL.get(code, ''))} |")
    if not per_code:
        lines.append("| - | - | 0 | no finding |")
    labels = _load_json(ARCHETYPES)
    if isinstance(labels, dict) and any(r.case_id in labels for r in results):
        arch: dict[str, Counter] = defaultdict(Counter)
        for r in results:
            arch[str(labels.get(r.case_id, "UNLABELLED"))][r.verdict] += 1
        lines += ["", "## By archetype (reporting only)", "",
                  "| Archetype | Cases | pass | pass_with_warnings | fail | missing |",
                  "| --- | ---: | ---: | ---: | ---: | ---: |"]
        for a, c in sorted(arch.items()):
            lines.append(f"| {a} | {sum(c.values())} | {c['pass']} | {c['pass_with_warnings']} | {c['fail']} | "
                         f"{c['missing']} |")
    run_dir = run_meta.get("run_dir")
    if run_dir:
        st = run_stats(read_run(Path(run_dir)))
        lines += ["", "## Runtime and reliability", ""]
        lines.append(f"- cases with a checkpoint: {st['n_cases']}; status: {st['status'] or 'n/a'}")
        failed = st["status"].get("failed", 0)
        if st["n_cases"]:
            lines.append(f"- case failure rate: {100 * failed / st['n_cases']:.1f}%")
        for k in ("runtime_s", "wall_total_s", "wall_mean_s", "attempts_mean"):
            v = st[k]
            lines.append(f"- {k}: {'n/a' if v is None else f'{v:.2f}'}")
        if st["tools"]:
            lines += ["", "| Tool | Calls | Errors | Error rate |", "| --- | ---: | ---: | ---: |"]
            for name, c in st["tools"].items():
                tot = c.get("ok", 0) + c.get("error", 0)
                lines.append(f"| {name} | {tot} | {c.get('error', 0)} | {100 * c.get('error', 0) / tot:.1f}% |")
        rows = usage_rows(read_run(Path(run_dir))["usage"])
        if rows:
            tin = sum(r["input"] or 0 for r in rows)
            tout = sum(r["output"] or 0 for r in rows)
            cost = sum(r["cost"] or 0 for r in rows)
            lines.append(f"- tokens: input {tin:,.0f}, output {tout:,.0f}; estimated cost ${cost:,.4f}")
    lines += ["", "## Verdict per case", "",
              "| case_id | Verdict | Failures | Warnings | Allocation match | Objective gap | Semantic |",
              "| --- | --- | --- | --- | --- | ---: | --- |"]
    for r in results:
        sem = _semantic_cell(r.semantic)
        gap = r.metrics.get("objective_gap")
        lines.append(f"| {r.case_id} | {r.verdict} | {_cell(_codes(r.mechanical_failures))} | "
                     f"{_cell(_codes(r.mechanical_warnings))} | {r.metrics.get('allocation_match', '-')} | "
                     f"{'-' if gap is None else gap} | {_cell(sem)} |")
    failing = [r for r in results if r.mechanical_failures]
    if failing:
        lines += ["", "## Failure details", ""]
        for r in failing:
            lines.append(f"### {r.case_id}")
            lines.append("")
            for v in r.mechanical_failures:
                exp = f" expected `{_cell(v.expected)}`" if v.expected is not None else ""
                obs = f" observed `{_cell(v.observed)}`" if v.observed is not None else ""
                lines.append(f"- `{v.code}` {_cell(v.path)}: {_cell(v.message)}{exp}{obs}")
            lines.append("")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8", newline="\n")


# ------------------------------------------------------------------------------------------
# usage_report.md
# ------------------------------------------------------------------------------------------
def write_usage_md(run_dir: Path, path: Path) -> None:
    info = read_run(Path(run_dir))
    rows = usage_rows(info["usage"])
    run = info["run"] if isinstance(info["run"], dict) else {}
    case_ids = run.get("case_ids") or list(info["cases"])
    n_req = len(case_ids) if case_ids else None
    lines = ["# Token usage and cost", ""]
    lines.append(f"- run id: `{run.get('run_id', Path(run_dir).name)}`")
    lines.append(f"- requests in the run: {n_req if n_req is not None else 'n/a'}")
    providers = sorted({r["provider"] for r in rows})
    lines.append(f"- providers: {', '.join(providers) if providers else 'n/a'}")
    lines.append(f"- models: {', '.join(sorted({r['model'] for r in rows})) if rows else 'n/a'}")
    lines += ["", "## Per model", "",
              "| Provider | Model | Calls | Input tokens | Cached input | Output tokens | Reasoning | Image | "
              "Total tokens | Est. cost (USD) |",
              "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]

    def f(x, money=False):
        if x is None:
            return "n/a"
        return f"{x:,.4f}" if money else f"{x:,.0f}"

    tot = defaultdict(float)
    for r in rows:
        total_tokens = (r["input"] or 0) + (r["output"] or 0)
        for k in ("calls", "input", "cached", "output", "reasoning", "image", "cost"):
            tot[k] += r[k] or 0
        tot["total"] += total_tokens
        lines.append(f"| {r['provider']} | {r['model']} | {f(r['calls'])} | {f(r['input'])} | {f(r['cached'])} | "
                     f"{f(r['output'])} | {f(r['reasoning'])} | {f(r['image'])} | {f(total_tokens)} | "
                     f"{f(r['cost'], True)} |")
    lines.append(f"| **all** | | {f(tot['calls'])} | {f(tot['input'])} | {f(tot['cached'])} | {f(tot['output'])} | "
                 f"{f(tot['reasoning'])} | {f(tot['image'])} | {f(tot['total'])} | {f(tot['cost'], True)} |")
    lines += ["", "## Totals and averages", ""]
    lines.append(f"- total tokens (input + output): {f(tot['total'])}")
    lines.append(f"- estimated total cost: ${f(tot['cost'], True)}")
    if n_req:
        lines.append(f"- average tokens per request: {f(tot['total'] / n_req)} "
                     f"(input {f(tot['input'] / n_req)}, output {f(tot['output'] / n_req)})")
        lines.append(f"- average model calls per request: {tot['calls'] / n_req:.2f}")
        lines.append(f"- estimated cost per request: ${f(tot['cost'] / n_req, True)}")
    else:
        lines.append("- per-request averages: n/a (request count unknown)")
    lines += ["", "Reasoning and cached tokens are part of the output and input counts when the provider reports "
              "them that way; they are shown separately for information. Costs are estimates from the run's "
              "configured price table (`price_*_per_m`), not invoices and not verified provider prices. No key or "
              "credential is stored in this file."]
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
