# Tooling report: selected open-source libraries

Date: 2026-12-12. Author: Fable 5.2.
Rule followed: practical selection from existing knowledge and official documentation. No library benchmark was run. One smoke test confirms that each selected library installs and does its job on this machine.

## 1. Environment

| Item | Value |
| --- | --- |
| Interpreter | CPython 3.11.9 (Windows 11) |
| Isolated environment | `code/.venv` (created with `uv venv`, not part of `code.zip`) |
| Declared dependencies | `code/requirements.in` (runtime), `code/requirements-dev.in` (tests and lint) |
| Pinned lock | `code/requirements.txt` (52 pinned packages), `code/requirements-dev.txt`; made with `uv pip compile` |
| Install command | `uv venv code/.venv --python 3.11` then `uv pip install -r code/requirements-dev.txt --python code/.venv/Scripts/python.exe` |
| Fallback without `uv` | `python -m venv code/.venv` then `pip install -r code/requirements.txt` |

Operational note: the checkout is inside a OneDrive folder. A scan of `code/.venv` took more than 2 minutes. If file sync slows runs, set `UV_PROJECT_ENVIRONMENT` or create the environment outside the synced folder. This does not change the pinned versions.

## 2. Selections

Versions and licences come from the installed package metadata.

| Need | Selection | Version | Licence | Why this one | Not selected |
| --- | --- | --- | --- | --- | --- |
| Database access | stdlib `sqlite3`, URI `mode=ro` | 3.11 stdlib | PSF | Eight small SQLite files; read-only URI gives a hard guarantee against writes; an in-memory database serves the per-case sandbox | SQLAlchemy, DuckDB, pandas: no need at this size; more surface |
| Typed contracts, validation | `pydantic` | 2.14.4 | MIT | Tool argument and output validation, strict models, JSON-schema export for native structured output | `attrs` + `jsonschema`: two libraries for one job |
| Configuration | `pydantic-settings` + stdlib `tomllib` | 2.16.4 | MIT | Typed settings from TOML and environment variables; keeps keys out of files | Hydra, dynaconf: heavy |
| LLM access | `openai` SDK (any OpenAI-compatible endpoint, including OpenRouter and ScaleDown `/v1`) and `anthropic` SDK, both behind one internal `LLMClient` interface | 3.68.0 / 2.20.0 | Apache-2.0 | Official SDKs; native tool calling, strict structured output, image input, usage counters, built-in time-outs | LiteLLM, LangChain, agent frameworks: a second abstraction layer over the same SDKs; larger dependency tree; the agent loop here is small and must stay fully traceable |
| HTTP (ScaleDown Decisions API) | `httpx` | 0.29.0 | BSD-3-Clause | Already required by both SDKs; async; explicit time-outs | `requests`, `aiohttp`: redundant |
| Retries | `tenacity` | 9.2.1 | Apache-2.0 | One bounded retry policy (exponential backoff, jitter, stop conditions) for every outbound call | hand-written loops |
| Cache | `diskcache` | 5.6.3 | Apache-2.0 | Process-safe, SQLite-backed, no server; used for LLM responses, ScaleDown answers, frames, OCR | Redis: a server for a single-machine batch run |
| Optimization | `ortools` CP-SAT | 9.15.6755 | Apache-2.0 | Exact integer model: whole dollars, group caps, indivisible blocks, at-most-one, lexicographic objectives by repeated solves; deterministic with one worker and a fixed seed | `scipy.optimize.milp` (floating point at ties and equalities), PuLP + CBC (extra binary, floats), custom search |
| Exact arithmetic | stdlib `fractions`, `decimal`, `math` | stdlib | PSF | Pass or fail at exact equality (26 cells), floor of projections (one value is 28.998) | floats |
| Numerics and statistics | `numpy`, `scipy` (`scipy.stats`) | 2.4.6 / 1.17.1 | BSD-3-Clause | Wilson intervals, two-proportion intervals, Fisher exact test for small A/B arms | `statsmodels`: large; only a few functions are needed |
| Images | `pillow` | 13.0.0 | MIT-CMU | Open, downscale, crop, contact sheets with timestamp labels | OpenCV as a direct dependency (it arrives only as a transitive dependency of RapidOCR) |
| Video frames and audio stream | `av` (PyAV, bundled FFmpeg libraries) | 18.1.1 | BSD-3-Clause | Pip-installable on every platform, no system binary; decodes the displayed frame for a requested time of the original video and reports its real presentation time | `ffmpeg` CLI (present here, v9.0.2, but a system dependency that an evaluator may not have), `moviepy`, `imageio-ffmpeg` |
| OCR | `rapidocr` on `onnxruntime` | 3.10.1 / 1.32.0 | Apache-2.0 / MIT | Pip-only, CPU, no system binary (Tesseract is not installed here) | Tesseract (system install), EasyOCR and PaddleOCR (PyTorch or Paddle, heavy) |
| Fuzzy text match | `rapidfuzz` | 3.14.7 | MIT | Quote grounding after normalisation; matching noisy OCR text to copy | `difflib` (slow, weaker scoring) |
| Dates in text | `python-dateutil` + stdlib `datetime` | 4.0.0 | BSD-3-Clause | Parse "January 31" style dates inside a quoted span for the grounding check; calendar arithmetic stays in `datetime` | `dateparser`: heavy, locale guessing |
| Concurrency | stdlib `asyncio` (semaphores, task groups) | stdlib | PSF | I/O-bound model calls; CPU work (frames, OCR, solver) runs in a thread pool | Celery, Ray: no need |
| CLI | stdlib `argparse` | stdlib | PSF | Four sub-commands; no dependency | Typer, Click |
| Checkpoints, traces | stdlib `json`, atomic `os.replace`, JSONL | stdlib | PSF | One file per case; resumable; human readable | a database |
| Tests and lint (dev only) | `pytest`, `hypothesis`, `ruff` | 9.2.0 / 6.173.2 / 0.17.7 | MIT / MPL-2.0 / MIT | Unit tests; property and metamorphic tests for the gateway and verifier; lint and format | |
| Audio transcript (optional, not installed) | `faster-whisper` | not pinned | MIT | Only if the Phase 3 gate shows that a clip's speech changes a recommendation | Installed by default: no request mentions audio |
| Intent and tool hints (service, not a library) | ScaleDown AI: Classify (Decisions API) and Toolcall | API | commercial service | Required by the rulebook | |

## 3. Smoke test (measured on this machine, script `architecture/investigation/inv_07_tooling_smoke.py`)

| Check | Result |
| --- | --- |
| CP-SAT, shared-cap numbers of `case_82` (limits 72 and 53, shared cap 110) | `OPTIMAL`, 72 and 38 |
| Exact block recipe (`case_54` numbers) | 11 and 7 |
| `scipy` Wilson interval for 1 of 25 | 0.0071 to 0.1954 |
| PyAV frames at 400, 2400, 4400, 31700, 33700, 35800 ms of a 53.94 s MP4 | Six frames in 0.83 s. Correction after the independent review: the requested times were multiples of 100 ms, which are frame-aligned at 30 fps, so the equal timestamps proved nothing. Frames are 33.333 ms apart (`inv_08`). The tool must return the displayed frame (latest presentation time at or before the request) with its real time |
| RapidOCR on one JPEG creative | Text found in 6.67 s (first call, includes model load). Errors seen: "WIMNING", "Partmer" |
| Imports | `pydantic`, `openai`, `anthropic`, `diskcache`, `tenacity`, `rapidfuzz`, `dateutil`, `numpy`, `httpx`, `av` load |

Conclusions from the smoke test:
- OCR output is noisy. The design uses OCR as an aid for the model and for approximate quote matching. It is never a verifier of a creative claim.
- Frame access is by displayed frame, not by exact millisecond. A played-window bound that falls inside a frame interval needs the overlap rule in `final_architecture.md` (media tool).

## 4. ScaleDown capabilities (verified from the public documentation on 2026-12-12, not from a live call)

Pages read: `https://scaledown.ai/`, `https://scaledown.ai/pricing`, `https://docs.scaledown.ai/` (index, quickstart, `llms.txt`, OpenAPI file, overview and reference pages for Compress, Toolcall, Classify / Decisions, Extract, Summarize).

| Capability | Endpoint | Use in this project |
| --- | --- | --- |
| Classify (Decisions API; question types `choice`, `noul`, `score`; model `classify-1`) | `POST https://api.scaledown.ai/v1/scaledown` | Intent facets of a request |
| Toolcall (OpenAI-compatible; returns exactly one tool call; at most 64 tools; no streaming; `response_format` rejected; self-reported median latency about 750 ms) | `POST https://api.scaledown.ai/v1/chat/completions`, model `toolcall` | Suggested first tool |
| Extract (schema-driven extraction; JSON schema output; image and PDF input) | same endpoint, model `extract` | Optional cross-check of clause mentions |
| Compress, Summarize | `POST /compress/raw/`; model `summarize` | Not used: evidence must reach the model unchanged |

Other facts from the documentation: authentication header `x-api-key`; pricing "$0.05 per 1M tokens", "50M free tokens to start"; no numeric rate limit is published; no Python SDK is documented (the quickstart uses the OpenAI SDK with `base_url="https://api.scaledown.ai/v1"`).

Not confirmed: "intent classification" as a named product (it is built here with Classify); data retention terms; rate limits; a PyPI package. A second documentation site (`docs.scaledown.xyz`) gives a different base URL; it was not used.
Open item: no `SCALEDOWN_API_KEY` exists in the environment. A live check of both endpoints is the first task of the ScaleDown node in `implementation_dag.md`.

## 5. Primary model access

The framework is model-agnostic. The primary model must support tool calling, strict structured output and image input. Environment variable names that exist on this machine (values not read): `OPENROUTER_API_KEY`, `NVIDIA_API_KEY`, `GOOGLE_VERTEX_PROJECT`, `GOOGLE_VERTEX_LOCATION`, `NOUS_API_KEY`, `OPENCODE_API_KEY`. No `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` or `SCALEDOWN_API_KEY` exists.
Consequence: the default route is an OpenAI-compatible endpoint (OpenRouter) through the `openai` adapter; the `anthropic` adapter is ready for a direct key. The choice of the primary model is an owner decision (see `decision_log.md`, open decision OD-1) and is settled by measurement on the development split in Phase 3.

## 6. Dependencies deliberately not added

Agent frameworks (LangChain, LangGraph, LlamaIndex, CrewAI, AutoGen), LiteLLM, vector stores and embedding models (retrieval is by key, not by similarity), pandas, an ORM, a message queue, a tracing SaaS. Each would duplicate a function that the selected set or the standard library already covers.
