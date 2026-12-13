# Dependencies

Python 3.11. Runtime pins: `requirements.txt`; test pins: `requirements-dev.txt` (both from `uv pip compile`).
Every package in the table is imported by the solution, the evaluator or the tests, or is a development tool (checked with a grep of the imports, Phase 5.5). The pins equal the installed versions of a clean environment.

| Package | Pin | Used by | Why this one | Trade-offs |
| --- | --- | --- | --- | --- |
| pydantic | 2.14.4 | contracts, tool argument schemas, settings, the evaluator's types | Frozen, typed records; the same models validate tool arguments and produce the JSON schemas the model sees | Large tool schemas (register_obligations is about 12 k characters) cost input tokens on every turn |
| httpx | 0.29.0 | `orchestrate/llm/openai_compat.py`, `orchestrate/advisor/scaledown.py`, `evaluation/semantic.py`, live probes | One async client for every OpenAI-compatible provider; own retry, `Retry-After`, circuit breaker and in-flight cap | No vendor SDK features (streaming helpers, typed responses); the adapter maps them itself |
| diskcache | 5.6.3 | media frame cache; ScaleDown advisor cache (only when the advisor is on). The model response cache class exists but has no config key and is never on | Process-safe disk cache keyed by content hash + transform | Cache folder under `runs/` grows with media use |
| ortools (CP-SAT) | 9.15.6755 | `orchestrate/solver` | Exact integer optimisation for caps, blocks, at-most-k and linear clauses; one worker and a fixed seed give repeatable results | Large wheel (about 30 MB); integer dollars, so cents use a scaled unit |
| numpy | 2.4.6 | evaluator MILP oracle (`evaluation/harness.py`, `evaluation/oracle_v2/solver.py`); also needed by ortools and scipy | Arrays for the HiGHS MILP. `orchestrate/` does not import it directly | none relevant |
| scipy | 1.17.1 | evaluator MILP oracle (`evaluation/harness.py`, `evaluation/oracle_v2/solver.py`); test oracle for `wilson_interval` (`tests/test_a_recipes.py`) | HiGHS MILP and reference statistics; `calc/stats.py` itself is pure Python | Large wheel; statsmodels was assessed and rejected (analysis/autoresearch/phase45/statsmodels/REPORT.md) |
| pillow | 13.0.0 | images, crops, contact sheets | Standard decode/encode, JPEG output for the model | none relevant |
| av (PyAV) | 18.1.1 | `orchestrate/media` | Exact presentation timestamps, so a cited frame time is the frame really shown (`pts <= t < next_pts`) | Binary wheel with FFmpeg; slower than a sampler that skips decode |
| pytest | 9.2.0 | tests | standard | none |
| hypothesis | 6.173.2 | property tests (solver vs brute force, calculator) | Finds edge cases in exact arithmetic | Slower tests |
| ruff (development tool, MIT) | 0.17.7 | lint only; no file imports it | Fast linter | Not part of CI |
| z3-solver (test only, MIT) | 5.5.0.0 | `tests/z3_oracle.py`, `tests/test_z3_oracle.py` | Independent exact-rational encoding of the allocation model; checks CP-SAT feasibility, optimum and constraint satisfaction, and names conflicting clauses with an unsat core (Phase 4.5, `analysis/autoresearch/phase45/z3/REPORT.md`) | Wheel 17.7 MB (win_amd64) / 40.3 MB (manylinux), 22 MB installed; not imported at run time; CP-SAT stays the authority |

## Role of Z3

`z3-solver` is a test-only dependency (`requirements-dev.txt`). `tests/z3_oracle.py` is an independent exact-rational model of the allocation constraints. `tests/test_z3_oracle.py` uses it to cross-check the solver (feasibility, optimum, constraint satisfaction) and to name conflicting obligations. The run path, the evaluator and `code.zip` at run time do not import it. CP-SAT stays the authority for `solve_allocation`. Z3 checks optimisation, not legality.

## Measured and rejected (Phase 4.5)

PaddleOCR, Faster Whisper, PySceneDetect and statsmodels were measured and rejected. Nothing of them is in the build. Records: `analysis/autoresearch/phase45/*/REPORT.md` (repository only).

## Transitive pins and licenses

- `requirements.txt` pins 23 packages; `requirements-dev.txt` pins 33. The packages that are not in the table come in through the packages in the table. Examples: `pandas`, `python-dateutil`, `protobuf`, `absl-py` and `immutabledict` through ortools; `httpcore`, `anyio`, `certifi` through httpx.
- Licenses, read from the package metadata of the pinned versions: MIT (pydantic, pydantic-core, pytest, z3-solver, ruff, anyio, h11 and others), BSD (httpx, httpcore, numpy, scipy, pandas, av, protobuf, python-dateutil, idna), Apache-2.0 (ortools, diskcache, absl-py, tzdata, sortedcontainers), MIT-CMU (pillow), MPL-2.0 (hypothesis, certifi), PSF-2.0 (typing-extensions). No package has a copyleft license that restricts this use. The PyAV wheel includes FFmpeg libraries, which keep their own licenses.
- The solution does not copy source code from these packages.

## Removed in Phase 3

The Phase 2 selection also declared `pydantic-settings`, `openai`, `anthropic`, `tenacity`, `rapidocr`, `onnxruntime`, `rapidfuzz` and `python-dateutil`. The baseline never imports them:

- The adapter uses httpx with its own backoff, so the vendor SDKs and tenacity are not needed.
- The primary model reads text in images directly, so OCR is not needed.
- Grounding matches verbatim spans after Unicode normalisation; fuzzy matching would weaken it.

Removing them makes the install smaller and the manifest true. A later track can add one back with a measured reason. `python-dateutil` is still pinned, but only because pandas (needed by ortools) needs it; the solution does not import it.

## External services

| Service | Use | Key (environment variable name only) |
| --- | --- | --- |
| Primary LLM (OpenAI-compatible) | owns every decision | `SUBQ_API_KEY` (SubQ), `MUSE_API_KEY` (Meta Muse Ember), `TOKENROUTER_API_KEY` (TokenRouter) |
| ScaleDown | advisory facets per case; off by default (`[advisor] enabled = true` turns it on); fails open | `SCALEDOWN_API_KEY` |

Keys are read from the environment or from a KEY=VALUE file named by `ORCH_ENV_FILE`. They are never written to configs, traces, caches or outputs.
