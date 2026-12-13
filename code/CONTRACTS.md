# Module contracts (Phase 3 freeze, with later changes)

**How to read this file.** Sections 1 to 7 are the contract freeze of Phase 3 (2026-12-12, baseline B0). They are kept as the integrator wrote them. Section 8 lists every point where the current integrated build (prompt `p5.0`, evaluator default `harness-v2.1`) differs. Where they disagree, section 8 and the code apply. `README.md` describes the current behaviour.

Phase 3 status line: frozen on 2026-12-12 by the integrator; changes went through the integrator branch `phase3/integration`.
Design source at that time: `architecture/final_architecture.md` (v3.1) and `architecture/implementation_dag.md` section 7 (repository only; historical design proposals). Where this file is narrower, this file applied to B0.

## 1. Fixed facts

| Item | Value |
| --- | --- |
| Python | 3.11, venv `code/.venv`, pinned `code/requirements*.txt` (`uv pip install -r code/requirements-dev.txt --python code/.venv/Scripts/python.exe`) |
| Package | `code/orchestrate/`; tests in `code/tests/` (pytest); evaluator in `code/evaluation/` |
| Run tests | `cd code && .venv/Scripts/python -m pytest -q tests/<file>` |
| Primary model | `subq-savant-1.4`, OpenAI-compatible, `https://api.subq.ai/v1`, key in env `SUBQ_API_KEY` |
| Advisor | ScaleDown, key in env `SCALEDOWN_API_KEY` |
| Probe evidence | `architecture/investigation/inv_11_provider_probe.json` |
| Secrets | Environment only. `ORCH_ENV_FILE` may point to a file outside the repo. Never print, log, trace or commit a key |
| Dataset | `dataset/` is read-only (`sqlite3` URI `mode=ro`). Nothing under `dataset/` changes |
| Scored requests | `dataset/marketing_requests.csv` is never used for tuning. Only the 37 samples and synthetic fixtures are used during development |
| Line endings | LF, UTF-8 |

## 2. Contracts (Python, `code/orchestrate/contracts/`)

| File | Content |
| --- | --- |
| `sandbox.py` | Evidence records and `Sandbox` (field set frozen; Track A may add methods) |
| `metrics.py` | `DerivedValue`, `Population`, `SecondaryCheck`, `CellMetrics` |
| `obligations.py` | 13 obligation types, `Span`, `CellRef`, `RegisteredObligation`, `Judgment` |
| `plan.py` | `PlanDraft` (model output), `OutputRow`, `OUTPUT_COLUMNS` |
| `verdict.py` | `Violation`, `Verdict`, code sets, `CaseEvaluation` |
| `llm.py` | Provider-neutral messages, tool calls, usage, `LLMClient` protocol |
| `tools.py` | Argument models of the 8 model tools |

## 3. Module APIs each track must deliver

### Track A: core data (`orchestrate/gateway/`, `orchestrate/calc/`, `orchestrate/solver/`)

```python
# orchestrate/gateway/__init__.py
class Dataset:                      # loads every table once, read-only; thread-safe reads
    def __init__(self, root: Path): ...
    def requests(self, csv_path: Path) -> list[RequestRow]                 # explicit CSV path; question split into sentences
    def sandbox(self, request: RequestRow) -> Sandbox                     # cutoff, snapshot roles, limit classes, peers
# Sandbox helper methods (added in contracts/sandbox.py or as functions in gateway):
#   cells(), record(source_id), visible_ids(), in_force_limit(scope_id, ad_id), deliveries_of(scope_id, ad_id),
#   current_outcome(delivery_id, event), current_secondary(delivery_id, metric), comparisons() -> dict[id, list[ABArmRow]]
def split_sentences(question: str) -> list[str]     # Q1..Qn units; stable, deterministic

# orchestrate/calc/metrics.py
def cell_metrics(sb: Sandbox, scope_id: str, ad_id: str, unit_value: Fraction | None = None) -> CellMetrics
def pooled_metrics(sb: Sandbox, delivery_ids: list[str], unit_value: Fraction | None = None) -> CellMetrics
def meets_limit(num: int, den: int, op: str, limit: Decimal) -> bool          # exact: 100*num vs limit*den
def display(x: Fraction, unit: str) -> float | int                             # half-even (measured on worked rows), 2 dp; counts int
# orchestrate/calc/stats.py, testplan.py, projection.py
def wilson_interval(k: int, n: int, z: float = 1.96) -> tuple[float, float]
def bounded_audit(known: int, unresolved: int, max_added: int, denominator: int, op: str, limit: Decimal) -> dict
    # keys: best_case_pct, worst_case_pct, tolerated_additional, passes, zero_slack, already_over_limit
def plan_test(terms: TestTerms, budget: Decimal, rollout_total: Decimal) -> dict
    # keys: estimated_cost_usd, available_for_test_usd, fits_budget, delivery_days, recipients_ok,
    #       result_date (ISO or None), fits_deadline (only when terms.result_deadline is set)
def projection_floor(price: Decimal, hist_spend: Decimal, hist_outcomes: int) -> int

# orchestrate/solver/__init__.py   (CP-SAT, one worker, fixed seed; integer dollars)
@dataclass
class CellBounds: cell: CellRef; ub_usd: Decimal | None; block_price: Decimal | None; rate: Fraction | None
def legal_cell_bounds(sb, metrics: dict[CellRef, CellMetrics], obligations: list[RegisteredObligation], judgments: list[Judgment] = ()) -> dict[CellRef, CellBounds]
def solve(sb, metrics, obligations, objective: str, budget: Decimal, priority: list[CellRef] = (), candidates=None, judgments=()) -> dict
    # keys: allocations [{scope_id, ad_id, allocation_usd}], total_usd, objective_value, proved_optimal,
    #       binding [str], headroom {"scope|ad": usd}, excluded {"scope|ad": reason}
def max_total(sb, metrics, obligations, cells: list[CellRef], budget: Decimal, judgments=()) -> Decimal   # T* for RolloutTarget
```

### Track B: model path (`orchestrate/llm/`, `orchestrate/advisor/`)

```python
# orchestrate/llm/openai_compat.py
class OpenAICompatClient(LLMClient):    # httpx or openai SDK; SDK retries off; own backoff (4 attempts, jitter); time-out
    def __init__(self, settings: Primary, meter: UsageMeter, cache: ResponseCache | None): ...
    async def complete(self, request: ChatRequest) -> ChatResponse
# orchestrate/llm/usage.py
class UsageMeter:  record(provider, model, purpose, case_id, usage: Usage, latency_s) ; totals() ; per_case(case_id) ; to_json()
# orchestrate/llm/cache.py
class ResponseCache: key(request, model, settings) -> str ; get(key) ; put(key, response)   # diskcache under runs/cache
# orchestrate/llm/probe.py
async def probe(settings) -> dict       # complete exchange: image, parallel tool calls, tool error, strict schema, refusal path, truncation, usage
# orchestrate/advisor/scaledown.py
class Advisor:
    async def advise(self, case_id: str, request_text: str, tools: list[ToolSpec]) -> dict
        # {"facets": {label: prob}, "suggested_tool": {"name", "arguments"} | None, "usage": Usage, "latency_s", "error": str | None}
        # fails open: any error -> {"facets": {}, "suggested_tool": None, "error": "..."}
```

### Track C: media, ledger, assembly, run (`orchestrate/media/`, `orchestrate/ledger/`, `orchestrate/assemble/`, `orchestrate/runner/`)

```python
# orchestrate/ledger/__init__.py
class Ledger:   # append-only, per case
    def surface(self, source_ids: Iterable[str], by: str) -> None      # by = "dossier" or a tool call id
    def surfaced(self) -> set[str]
    def add_value(self, v: DerivedValue) -> str                        # returns "D<n>"
    def value(self, value_id) -> DerivedValue
    def add_observation(self, obs: dict) -> str                        # "M<n>"
    def add_judgment(self, j: Judgment) -> str                         # "J<n>"
    def judgments(self) -> list[Judgment]
    def to_jsonl(self) -> str
# orchestrate/media/__init__.py   (pillow + PyAV; frame cache by content hash + transform)
class MediaService:
    def __init__(self, dataset_root: Path, cache_dir: Path): ...
    def assets(self, ad: Ad) -> list[dict]                # path, panel, kind, sha256, width, height, duration_ms, fps
    def image(self, path: str, long_edge: int = 768, crop: tuple | None = None) -> bytes   # JPEG
    def frame_at(self, path: str, t_ms: int, long_edge: int = 768) -> dict  # {"jpeg", "pts_ms", "next_pts_ms"} displayed frame at or before t
    def sample(self, path: str, windows: list[tuple[int, int]] | None, n: int) -> list[dict]   # evenly inside window union
    def contact_sheet(self, frames: list[dict], cols: int = 4) -> bytes    # labelled mm:ss.mmm
# orchestrate/assemble/__init__.py
def build_row(sb: Sandbox, draft: PlanDraft, metrics: dict[tuple[str, str], CellMetrics], ledger: Ledger,
              obligations: list[RegisteredObligation], test_results: dict[str, dict]) -> OutputRow
def write_csv(rows: list[OutputRow], path: Path) -> None          # UTF-8, LF, csv module quoting, header OUTPUT_COLUMNS
def validate_csv(path: Path, case_ids: list[str]) -> list[str]    # re-reads; returns problems (empty = valid)
# orchestrate/runner/__init__.py
async def run_cases(case_ids: list[str], solve: Callable[[str], Awaitable[CaseResult]], run_dir: Path,
                    concurrency: int, case_timeout_s: float) -> RunSummary
    # checkpoint runs/<run_id>/cases/<case_id>.json atomically (tmp + os.replace); resume skips accepted cases
    # whose config_digest and sandbox_digest match; a failed case stays resumable; never writes a code-made row
```

### Track D: legality (`orchestrate/obligations/`, `orchestrate/verify/`)

```python
# orchestrate/obligations/__init__.py
class Register:
    def __init__(self, sb: Sandbox): ...
    def add(self, items: list[Obligation]) -> list[RegisteredObligation]   # grounding + date + in-force checks
    def withdraw(self, ids: list[str], reason: str) -> list[RegisteredObligation]
    def binding(self) -> list[RegisteredObligation]
    def all(self) -> list[RegisteredObligation]
def ground(sb: Sandbox, ob: Obligation) -> tuple[bool, str]      # verbatim span + parameter-in-span + date rules
# orchestrate/verify/__init__.py
def verify(sb: Sandbox, draft: PlanDraft, register: Register, ledger: Ledger,
           metrics: dict[tuple[str, str], CellMetrics], row: OutputRow | None = None) -> Verdict
```

Checks of `verify` (B0): S1 to S7 (section 6.3); every binding obligation incl. `RolloutTarget` (total on covered cells equals `T*` from `solver.max_total`, any split passes) and `BoundedAudit` (second proof of S7 only for the named report, latest visible, denominator equal, `known + unresolved = denominator`); `Deliverable` present in the draft; coverage map covers every request sentence `Q1..Qn`; inventory disposition for each visible comparison with an arm delivery in a case scope; citations resolve, are visible, were surfaced; the in-force limit, current outcome row and current secondary row of each funded cell are cited (`CITATION_MISSING_REQUIRED` lists missing ids); prose numbers (`rationale`, `finding`, `decision_rule`, `reason`, `detail`, `proposed_change`) are in the bound set = numbers of surfaced rows, request fields, ledger D values, allocations, unallocated, and simple sums or differences of two of these (ids, dates, times and timestamps exempt); analyzed comparisons use recorded ids and arms; `UNSUPPORTED_PRIMARY` notice for a funded cell whose primary is not confirmed and positive; output-contract check of the assembled row when `row` is given. Advisory `UNALLOCATED_WITH_HEADROOM`. Phase 5 (P5-11, P5-22): a compliant judgment that satisfies a `PlacementRequirement` must cite ledger ids that exist and, for an ad with media, an `M` observation of that ad or of the same media file (`OBL_PLACEMENT_COMPLIANCE`); a creative-recommendation timestamp (mm:ss[.mmm] or h:mm:ss, ms from the start of the original video) past the end of its ad's video (`media_durations`, extended to the ad's last segment end) is `CITATION_UNKNOWN` and does not satisfy a `timestamp_citation` deliverable; a time outside the played windows of the cited segments (`CITATION_NOT_VISIBLE`) or cited segments of another ad only (`CITATION_UNKNOWN`) are advisories.

### Track E: evaluator (`code/evaluation/`, independent)

Must not import `orchestrate.gateway`, `orchestrate.calc`, `orchestrate.verify`, `orchestrate.solver` or `orchestrate.obligations`. Reads `dataset/` with plain `sqlite3` and `csv`. May import `orchestrate.contracts` for types only.

```python
# code/evaluation/harness.py
def evaluate_rows(dataset_root: Path, requests_csv: Path, output_csv: Path, run_dir: Path | None) -> list[CaseEvaluation]
def write_evaluation_md(results, path: Path, run_meta: dict) -> None   # one verdict per case_id + summary tables
def write_usage_md(run_dir: Path, path: Path) -> None                   # from runs/<id>/usage.json
# code/evaluation/fixtures/  synthetic datasets (same schema, small SQLite + CSV) + expected.json per fixture
# code/evaluation/mutations.py  mutate worked plans; each critical mutation must fail; legal alternatives must pass
# code/evaluation/semantic.py   model-graded rubric (optional, flagged semantic)
```

## 4. Metric definitions (frozen)

| Metric | Definition |
| --- | --- |
| Visible row | `reported_on <= as_of`; limits also `effective_on <= as_of` to be `in_force`; deliveries `delivery_date <= as_of` |
| Current snapshot | Per `(delivery, event)` or `(delivery, metric)`: latest `reported_on`; same date and different values = `contested` |
| Qualifying outcomes | `count` of the current `stage='outcome'` row with `event = request.success_event`, summed over the population |
| `cost_per_outcome` | `sum(spend) / sum(outcomes)`; `None` + `unavailable` when the count is 0; `pending` when any input pending |
| `max_confirmed_outcomes` | `sum(outcomes)`, unit `count` |
| `net_value` | `outcomes * (unit_value - incentive) - spend`, unit USD; unit value from request field or a binding `UnitEconomics` |
| Secondary rate | `100 * sum(numerator) / sum(denominator)` of `request.secondary_metric`, unit `percent` |
| `meets_limit` | exact `100*num <= limit*den` (or `>=`); equality passes; `None` unless confirmed |
| Display | half-even to 2 decimals for USD and percent; int for counts |
| Test cost | `arms * media_per_arm + setup_fee`; `available_for_test = budget - rollout total`; `fits_budget = cost <= available` |
| Test timing | `delivery_days = ceil(required_per_arm / per_day_per_arm)`; `result_date = start + delivery_days + review_days`; `fits_deadline` only when a result deadline is given |
| Bounded audit | `final_architecture.md` section 6.6 |
| `unallocated_budget_usd` | `budget - sum(allocations)` (rollout only) |

## 5. Run directory (evaluator input)

```
runs/<run_id>/
  run.json              # run id, git commit, config digest (no secrets), model ids, start/end, requests path, case ids
  usage.json            # per provider+model: calls, input, cached, output, reasoning, image tokens, cost; per case; per purpose
  cases/<case_id>.json  # status accepted|failed|running, attempts, verdict history, accepted PlanDraft, OutputRow,
                        # sandbox_digest, surfaced ids, tool calls (name, args, ok, ms), turns, usage, wall time
  traces/<case_id>.jsonl# every message and tool result (no secrets)
  output.csv            # written only when every case is accepted
```

## 6. B0 scope decisions (integrator, with reasons)

| Decision | Reason |
| --- | --- |
| `BoundedAudit` and `RolloutTarget` are in B0 (not AutoResearch) | Owner instruction: explicit challenge requirements belong in the baseline |
| Omission audit off in B0 | DAG 7.4 step 1; measured later |
| `OBJECTIVE_GAP` notice off in B0; `solve_allocation` result is shown to the model | Needs a stable `ObjectiveSpec`; enters by measurement |
| Claim records (`K`) are not built; citations are checked by id, visibility, surfacing and required ids per funded cell | Same hard guarantees on ids; less code |
| Dossier holds the complete visible evidence of a case | Scored cases are thin (median 3 deliveries); fewer turns |
| `temperature` is not sent | Provider rejects values other than 1 |
| Prose bound-set check is hard | v3.1 section 6.4 |

## 7. Acceptance criteria per track (tests first)

| Track | Acceptance |
| --- | --- |
| A | `cell_metrics` reproduces 270/270 secondary and 270/270 primary values, statuses and `meets_limit` of `dataset/sample_output.csv` decision metrics (incl. `spend_usd`, `qualifying_outcomes`); 0 sandbox rows with `reported_on > as_of` over all 537 cases; limit classes; snapshot roles; `bounded_audit` gives case_642 0%..2% tolerated 2 pass zero slack and case_643 1%..3% tolerated 1 fail (unit fixtures, no scored-row reading at run time); `plan_test` gives case_636 cost 50 available 60 fits, case_637 cost 50 available 30 not fit; solver equals brute force on small fixtures; greedy priority fill reproduces 37/37 worked allocations |
| B | Mock-server tests for tool calls, parallel calls, strict schema, image, retry, time-out, truncation; live `probe` passes; usage and cost recorded per call; cache key covers messages, tools, model, settings |
| C | 88/88 media files open; displayed frame `pts <= t < next_pts`; window sampling stays inside windows; missing file gives `MEDIA_UNAVAILABLE`; `build_row` re-serialises the 37 worked plans' allocations and metrics equivalently; CSV round trip valid; kill-and-resume keeps accepted cases |
| D | All 37 worked plans (converted to `PlanDraft` + permissive coverage) pass hard checks S1-S7 and obligations; each G1 mutation gives its exact code: ineligible scope, over cap, future limit, pending secondary, split block, group cap + 1 dollar, funded cell with `inconclusive` placement verdict, prose number outside the bound set, empty plan against a rollout duty, missing comparison disposition; a legal alternative plan with equal total and a plan with cents pass |
| E | Hard checks pass the 37 worked plans; every seeded mutation fails with a named check; legal alternatives pass; fixtures for the six unseen families (minimum evidence, reference extract, shared cap, audited floor, block projection, draft creative question) plus bounded audit and rollout-before-test, each with hand-written expected results; report writers produce one verdict per case |

## 8. Changes since the Phase 3 freeze (current build)

| Section | Phase 3 text | Current build |
| --- | --- | --- |
| 1, primary model | `subq-savant-1.4` | Still the default in `orchestrate/config.py`. All measured runs use `configs/muse-ember.toml` (`muse-ember-1.1`) because the default returned HTTP 429 |
| 1, advisor | ScaleDown | Off by default since Phase 5 (`[advisor] enabled = false`) |
| 1, scored requests | never used for tuning | Since Phase 4: 300 development cases of the scored set are used for development; 200 holdout cases are not (`analysis/audit_b0/split.json`). Development annotations: `evaluation/oracle_v2/annotations.dev.json`, `tests/data/b0_dev_subset.json` |
| 3 A, `bounded_audit` | 6 keys | Also `best_case_exact`, `worst_case_exact` |
| 3 A, solver | CP-SAT, integer dollars | Greedy fill, exact greedy, or CP-SAT (only for coupled cells); 1 worker, fixed seed, 30 s limit; cents when a money input has cents |
| 3 A, `solve` keys | 7 keys | Also `objective_exact`, `status`, `method` |
| 3 B, `ResponseCache` | diskcache under `runs/cache` | The model response cache has no config key and is never on. The advisor cache (`runs/advisor_cache`) uses the same class when the advisor is on |
| 3 C, `Ledger` | 8 methods | Also `has`, `observation`, `values`, `ids`, `surfaced_by` |
| 3 C, `MediaService` | 5 methods | `frame_at(..., crop)`, `sample(..., long_edge)`, `contact_sheet(..., cell_long_edge=256)`; also `probe`, `content_sha256`, `frame_times`. The first sheet frame is the frame displayed at the window start |
| 3 C, `run_cases` | `solve: Callable[[str], ...]`; resume on `config_digest` and `sandbox_digest` | `solve` gets a `CaseContext`; keyword arguments `config_digest`, `sandbox_digest`, `meter`, `run_meta`, `case_identity`. Resume reuses an accepted case only when the identity (`build`, `config`, `evidence`, `media`, `media_files`) is equal |
| 3 D, `verify` | 6 parameters | Also `max_total_fn`, `labels`, `media_durations` |
| 3 D, `BoundedAudit` | `known + unresolved = denominator` | `adjudicated + unresolved == denominator`, checked only when `adjudicated` is given |
| 3 D, checks | list in the paragraph | Also `PROSE_INTERNAL_LABEL`, `COMPARISON_STATUS_KEYS`, `REPORTED_CELL_UNKNOWN`, `FUNDED_CELL_NOT_REPORTED`, `UNREPRESENTED_NOT_SATISFIED`; an `analyzed` comparison needs the disposition `used`; `record_judgments` rejects an evidence id that is not in the ledger, not registered or not surfaced. Timestamps: a time bound to named ads is checked against those ads; an unbound time against the longest candidate video |
| 3 E, `evaluate_rows` | 4 parameters | Also `obligations`, `reference_csv`, `oracle`, `view`, `harness_version` (default `"2.1"`) |
| 3 E, files | `harness.py`, `fixtures/`, `mutations.py`, `semantic.py` | Also `v2.py`, `oracle_v2/`, `data.py`, `codes.py`, `report.py`, `probes.py` |
| 4, visible row and current snapshot | latest `reported_on` | Also: a dashboard export row is `superseded` when a settled row of the same delivery and event exists (gateway, and evaluator version 2.1) |
| 4, test cost | `arms * media_per_arm + setup_fee` | `total_media_usd + setup_fee` when the terms give `total_media_usd` |
| 5, run directory | 5 entries | Also `invocation.json`, `usage_records.jsonl`, `output.partial.csv` (only with `--partial`), and after `evaluate`: `evaluation.md`, `evaluation.json`, `usage_report.md`. `run.json` holds the sessions, the prompt version and the build digest. Paths are relative to the repository |
| 5, case file | accepted `PlanDraft`, surfaced ids, tool calls | `row` holds the accepted `OutputRow`; `draft` is null (the pipeline does not store it); `detail` holds counters, verdicts, obligations and usage. New keys: `identity`, `rerun_reason`, `previous_identity`, `history`, `state`. The trace file holds every message and tool result |
| 6, `OBJECTIVE_GAP` | off in B0 | Evaluator versions 2 and 2.1 do not report `OBJECTIVE_GAP`; they use the request-aware oracle |
| 7 E, fixtures | 8 families | 11 families: added `omitted_comparison`, `superseded_citation`, `swapped_contribution` |
