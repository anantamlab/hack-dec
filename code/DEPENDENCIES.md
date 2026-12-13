# Dependencies

Python 3.11. Runtime pins: `requirements.txt`; test pins: `requirements-dev.txt` (both from `uv pip compile`).
Every package below is imported by the solution, the evaluator or the tests (checked with a grep of the imports).

| Package | Pin | Used by | Why this one | Trade-offs |
| --- | --- | --- | --- | --- |
| pydantic | 2.14.4 | contracts, tool argument schemas, settings, the evaluator's types | Frozen, typed records; the same models validate tool arguments and produce the JSON schemas the model sees | Large tool schemas (register_obligations is about 12 k characters) cost input tokens on every turn |
| httpx | 0.29.0 | `orchestrate/llm/openai_compat.py`, `orchestrate/advisor/scaledown.py`, live probes | One async client for every OpenAI-compatible provider; own retry, `Retry-After`, circuit breaker and in-flight cap | No vendor SDK features (streaming helpers, typed responses); the adapter maps them itself |
| diskcache | 5.6.3 | media frame cache, optional response cache | Process-safe disk cache keyed by content hash + transform | Cache folder under `runs/` grows with media use |
| ortools (CP-SAT) | 9.15.6755 | `orchestrate/solver` | Exact integer optimisation for caps, blocks, at-most-k and linear clauses; one worker and a fixed seed give repeatable results | Large wheel (about 30 MB); integer dollars, so cents use a scaled unit |
| numpy | 2.4.6 | media frames | Frame arrays from PyAV | none relevant |
| scipy | 1.17.1 | evaluator MILP oracle (`evaluation/harness.py`, `evaluation/oracle_v2/solver.py`); test oracle for `wilson_interval` (`tests/test_a_recipes.py`) | HiGHS MILP and reference statistics; `calc/stats.py` itself is pure Python | Large wheel; statsmodels was assessed and rejected (analysis/autoresearch/phase45/statsmodels/REPORT.md) |
| pillow | 13.0.0 | images, crops, contact sheets | Standard decode/encode, JPEG output for the model | none relevant |
| av (PyAV) | 18.1.1 | `orchestrate/media` | Exact presentation timestamps, so a cited frame time is the frame really shown (`pts <= t < next_pts`) | Binary wheel with FFmpeg; slower than a sampler that skips decode |
| pytest | 9.2.0 | tests | standard | none |
| hypothesis | 6.173.2 | property tests (solver vs brute force, calculator) | Finds edge cases in exact arithmetic | Slower tests |
| z3-solver (test only, MIT) | 5.5.0.0 | `tests/z3_oracle.py`, `tests/test_z3_oracle.py` | Independent exact-rational encoding of the allocation model; checks CP-SAT feasibility, optimum and constraint satisfaction, and names conflicting clauses with an unsat core (Phase 4.5, `analysis/autoresearch/phase45/z3/REPORT.md`) | Wheel 17.7 MB (win_amd64) / 40.3 MB (manylinux), 22 MB installed; not imported at run time; CP-SAT stays the authority |

## Removed in Phase 3

The Phase 2 selection also declared `pydantic-settings`, `openai`, `anthropic`, `tenacity`, `rapidocr`, `onnxruntime`, `rapidfuzz` and `python-dateutil`. The baseline never imports them:

- The adapter uses httpx with its own backoff, so the vendor SDKs and tenacity are not needed.
- The primary model reads text in images directly, so OCR is not needed.
- Grounding matches verbatim spans after Unicode normalisation; fuzzy matching would weaken it.

Removing them makes the install smaller and the manifest true. A later track can add one back with a measured reason.

## External services

| Service | Use | Key (environment variable name only) |
| --- | --- | --- |
| Primary LLM (OpenAI-compatible) | owns every decision | `SUBQ_API_KEY` (SubQ), `MUSE_API_KEY` (Meta Muse Ember), `TOKENROUTER_API_KEY` (TokenRouter) |
| ScaleDown | advisory facets per case; off by default (`[advisor] enabled = true` turns it on); fails open | `SCALEDOWN_API_KEY` |

Keys are read from the environment or from a KEY=VALUE file named by `ORCH_ENV_FILE`. They are never written to configs, traces, caches or outputs.
