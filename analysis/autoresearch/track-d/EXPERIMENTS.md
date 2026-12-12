# Track D (Optimisation): experiments

Date 2026-12-13 (+05:30). Base `phase4/integration` `04c2e23` (B0 code). Branch `phase4/track-d-optimisation`. Model `muse-ember-1.1`, prompt `b0.3` (unchanged: no prompt edit in this track). Prices are the placeholder table of `config.py` (not verified). Runs: `<worktree>/runs/trd-*` (ignored by Git). Holdout cases: never run or read (every script asserts this).

Scripts (this folder, no API cost): `analyze.py` (per-arm metrics, paired sign-flip tests, difference-in-differences; reuses `audit_b0/ablation/analyze_ablation.py`), `trace_sources.py` (correction and wasted-call sources), `limit_obligations.py`, `facet_thresholds.py`, `targeted_set.py`; drivers `run_regress.sh`, `run_targeted.sh`; configs `configs/`. Results: `b0_reference.json`, `regress_metrics.{json,txt}`, `targeted_metrics.{json,txt}`.

## 1. Starting metrics (B0 setting, `dev-regress` = 37 samples + 42 dev cases)

Reference runs `abl-{on,off}-{1,2}-{s,d}` (copied from `M/runs`, evaluated with harness-v2, no API cost).

| Metric | abl-on-1 | abl-on-2 | abl-off-1 | abl-off-2 |
| --- | --- | --- | --- | --- |
| Accepted | 79/79 | 79/79 | 79/79 | 79/79 |
| Samples = worked plan / dev = B0 | 35/37, 42/42 | 37/37, 42/42 | 36/37, 42/42 | 37/37, 42/42 |
| harness-v2 pass / warn / fail | 21/58/0 | 20/59/0 | 17/62/0 | 19/60/0 |
| Model calls / correction rounds per case | 5.80 / 0.43 | 5.84 / 0.47 | 5.37 / 0.52 | 5.75 / 0.53 |
| Wasted model calls per case (all tool results failed or rejected) | 0.71 | 0.67 | 0.61 | 0.92 |
| Input (cached) / output tokens per case | 89.4k (83.9k) / 5.51k | 89.5k (83.6k) / 5.54k | 82.1k (76.6k) / 5.30k | 86.8k (81.4k) / 5.49k |
| Total cost per case (primary + ScaleDown) | $0.0046 | $0.0046 | $0.0040 | $0.0041 |
| Case latency p50 / p95 (s) | 43.5 / 65.8 | 33.5 / 52.2 | 29.5 / 53.9 | 30.1 / 48.9 |
| Wait before first model call p50 (s) | 10.3 | 3.5 | 0.08 | 0.05 |

harness-v2 warning codes in B0: `INTERNAL_LABEL_IN_TEXT`, `FORECAST_STATUS_CONFIRMED`, `METRIC_UNVERIFIED`, `BREAKDOWN_NO_DIMENSION`, `ORACLE_UNVERIFIED`, `CITATION_SUPERSEDED`. Noise floor (allocation agreement between repeats): 97.5% (on), 98.7% (off).

## 2. Demonstrated opportunities (evidence)

Source: `trace_sources.py` and `limit_obligations.py` on the 300 dev traces of `b0-full-muse-01` (dev only) and on the 8 `abl-*` runs.

| Source of waste | Evidence (B0, 300 dev cases) | Owner |
| --- | --- | --- |
| Rejected `submit_plan` (correction rounds) | 0.38 per case; 234 violations: `PROSE_NUMBER_UNBOUND` 161, `CITATION_UNKNOWN` 30, `DELIVERABLE_MISSING` 15. In new runs 60 of 63 PROSE cases are fixed in 1 round | Track B (prose-number binding is audit root cause 2); not changed here |
| One-cell `GroupCap` that restates an in-force ad limit | 140 items rejected in 31 cases (10%), 0 ever binding; up to 6 retries per case (`case_210`: 7 attempts). Cause: the limit value is a row field, not a quote of the limit's `reason` text; the solver and the verifier already apply every in-force ad limit | H2 |
| `inspect_media` `played_window` on a delivery without segment rows (`NO_SEGMENTS`) | 48 errors in 28 cases; a second `inspect_media` turn followed in 27 of 28 | H3 |
| Advisor blocks the first model call | +7.6 s wait, +8.2 s case latency (ablation, p < 0.001); Toolcall never shown; `allocation_split` always true; 33% shown facets wrong; one failed batch hides all facets | H1 |
| Forced `tool_choice` rejected by Muse (`only "auto"`) | 8 failed requests in 300 dev cases; the flag is learned per case, so each case in final mode repeats one fast HTTP 400 | not changed (below 0.03 calls per case) |
| Context (dossier, tool results) | First call 11.8k input tokens (p50), of which the dossier is about 8k characters (cells table 6.2k). 94% of input tokens are cached ($0.01/M); output tokens are 67% of cost | H4 (measured, no change) |

## 3. Hypotheses, runs and decisions

Design: one code version (this branch) in two arms that differ only in `[advisor] enabled` (`configs/d-on.toml`, `configs/d-off.toml`; `cache = false` so both repeats call ScaleDown live). Order on-1, off-1, on-2, off-2, concurrency 4, 2026-12-13 01:40 to 02:24. Run ids `trd-{on,off}-{1,2}-{s,d}`. All 316 case-runs accepted, no resume.

### H1: ScaleDown integration (kept)

Hypothesis: a non-blocking advisor (deadline 2 s, keep the batches that answered), no Toolcall request, no `allocation_split`, per-facet thresholds and a request-text cache remove most of the advisor's latency cost without any correctness change. Falsified if the on−off latency difference does not fall below the B0 value (+8.2 s) beyond noise, or if any regression rule fails.

Change: `config.py` `[advisor] deadline_s = 2.0`, `toolcall = false`, `cache = true`; `advisor/scaledown.py` (deadline in `_facets`, 7 facets, `FACET_THRESHOLDS`, `shown_facets`, `advisor/2`); `agent/loop.py` (`_advisor_hints` keeps facets after a partial failure; Toolcall only when `toolcall = true`); `pipeline.py` (advisor cache in `<runs>/advisor_cache`). Thresholds: the lowest threshold with precision ≥ 0.7 in the B0 ablation (`facet_thresholds.py`); dropped facets: `allocation_split` (always true), `test_cost_timing` (P 0.44 at 0.6, 0.67 at 0.7 with recall 0.40), `block_reservation` (recall 0.09), `creative_brief` (0/2 right). Caveat: the thresholds are fitted on the same 79 cases.

### H2: redundant ad-limit obligation (kept)

Hypothesis: when `register_obligations` gets a one-cell `GroupCap` that quotes that cell's in-force ad limit and is not stricter, a direct reason (`REDUNDANT_AD_LIMIT`: the limit is already applied; do not register it) ends the retry loop. Falsified if register-only wasted calls do not fall beyond noise.

Change: `obligations/__init__.py` `_restated_ad_limit` (called first in `ground`). The item stays `rejected` exactly as in B0, so legality checks are unchanged. A stricter cap, a request clause and a multi-cell cap keep the normal grounding path (test `test_restated_in_force_ad_limit_is_rejected_with_reason`).

### H3: `NO_SEGMENTS` fallback (kept)

Hypothesis: answering `played_window` without segment rows with the whole-video overview (recorded as mode `overview`, with a note) removes the error and the extra `inspect_media` turn. Falsified if `NO_SEGMENTS` errors do not go to zero.

Change: `tools/__init__.py` `_t_inspect_media`; test `test_played_window_without_segments_falls_back_to_overview`.

### H4: context cut (rejected without a run)

Hypothesis: removing unused dossier or tool-result content lowers cost. Measurement: cached input costs $0.01/M; a 20% dossier cut (about 500 tokens) over 5.8 calls saves about $0.00003 per case (0.7%), below the cost noise (±$0.0001). Every dossier section feeds citations or the solver. Decision: no change; the risk to evidence completeness is larger than the gain.

### Results on `dev-regress` (`regress_metrics.txt`)

| Metric | trd-on-1 | trd-on-2 | trd-off-1 | trd-off-2 |
| --- | --- | --- | --- | --- |
| Samples = worked plan / dev = B0 | 37/37, 42/42 | 37/37, 42/42 | 36/37, 42/42 | 36/37, 42/42 |
| harness-v2 pass / warn / fail | 11/68/0 | 15/64/0 | 15/64/0 | 17/62/0 |
| Model calls / correction rounds | 5.34 / 0.51 | 5.38 / 0.41 | 5.20 / 0.46 | 5.37 / 0.49 |
| Wasted calls per case | 0.51 | 0.44 | 0.51 | 0.52 |
| Limit-GroupCap rejections / `NO_SEGMENTS` per case | 0.16 / 0 | 0.13 / 0 | 0.15 / 0 | 0.08 / 0 |
| Input (cached) / output tokens | 82.2k (76.9k) / 5.37k | 83.4k (78.1k) / 5.26k | 80.2k (75.0k) / 5.26k | 82.8k (77.7k) / 5.38k |
| Total cost per case | $0.0040 | $0.0040 | $0.0039 | $0.0040 |
| Case latency p50 / p95 (s) | 29.2 / 46.4 | 32.0 / 55.3 | 28.8 / 50.0 | 29.6 / 50.4 |
| Wait before first call p50 (s) | 2.03 | 2.03 | 0.05 | 0.04 |
| Hints shown | 12/79 | 9/79 | – | – |

- Allocation agreement: rep1 vs rep2 100% in both arms (noise floor 97.5% to 98.7%); on vs off 98.7%; new off vs B0 off 100%. The one sample miss in the off arm is `case_04` in both repeats; B0 on-1 and off-1 miss the same case.
- harness-v2: 0 fails; every warning code is in the B0 set (no new code). `INTERNAL_LABEL_IN_TEXT` rate 78.2% of case-runs vs 72.5% in the B0 runs (paired +5.7 points, p = 0.11, not above noise; B0 full dev rate 79%). This track does not touch prose or labels (Track B); keep watching it in integration.
- Evidence completeness: distinct row ids retrieved and source ids cited per case show no difference above noise in any contrast (paired p ≥ 0.23).

Paired tests (per case mean of 2 repeats; 5,000 sign flips):

| Contrast | Metric | Difference | p | Noise (rep1 − rep2) |
| --- | --- | --- | --- | --- |
| new on − new off (advisor re-ablation) | case latency | +0.85 s | 0.32 | −2.2 s |
| | wait before first call | +1.88 s | <0.001 | +0.01 s |
| | correct, corrections, calls, tokens, cost | none above noise | ≥ 0.34 | |
| (new on − new off) − (B0 on − B0 off) | case latency | **−7.4 s** | <0.001 | |
| | total cost | **−$0.00052** | 0.004 | |
| new on − B0 on (default setting, B0 → new) | case latency | **−7.7 s** (−20%) | <0.001 | +3.9 s |
| | total cost | **−$0.00061** (−13%) | <0.001 | −$0.00002 |
| | model calls | −0.46 | 0.049 | −0.04 |
| | `NO_SEGMENTS` | −0.11 | 0.006 | |
| new off − B0 off (H2 + H3 without advisor) | wasted calls | **−0.25** | 0.013 | −0.16 |
| | limit-GroupCap rejections | −0.26 | 0.025 | −0.20 |
| | model calls / output tokens / cost / latency | −0.27 / −77 / −$0.0001 / −0.3 s | 0.17 to 0.78 | |

Wasted calls by kind (316 case-runs each): register-only 67 → 5, `submit_plan` 153 → 147, all 230 → 156 (0.73 → 0.49 per case).

Decision H1: kept (latency −7.4 s per case beyond noise, cost −$0.0005, no correctness or evidence effect). H2 and H3: mechanism removed on `dev-regress` (register-only wasted calls −93%, `NO_SEGMENTS` 0); cost and latency effect below the `dev-regress` noise; see the targeted set.

### Results on the targeted set (H2 + H3; `targeted_metrics.txt`)

Set: the 54 dev cases whose B0 trace (`b0-full-muse-01`) has a rejected one-cell GroupCap that quotes an ad limit (31) or a `NO_SEGMENTS` error (28) (`targeted_set.py` → `targeted_cases.json`). Arms (advisor off in both): `b0` = base code `04c2e23` in a detached worktree (`configs/b0ref-off.toml`), `new` = this branch (`configs/d-off.toml`). Interleaved b0-1, new-1, b0-2, new-2, 02:24 to 02:55. Run ids `trd-t-{b0,new}-{1,2}`.

| Metric | b0-1 | b0-2 | new-1 | new-2 | new − b0 (p) | noise |
| --- | --- | --- | --- | --- | --- | --- |
| Allocation = B0 | 54/54 | 54/54 | 54/54 | 54/54 | 0 | |
| harness-v2 fail | 0 | 0 | 0 | 0 | | |
| Model calls per case | 6.20 | 6.06 | 4.46 | 4.78 | **−1.51** (<0.001) | −0.08 |
| Wasted calls per case | 1.19 | 1.00 | 0.13 | 0.19 | **−0.94** (<0.001) | +0.06 |
| Limit-GroupCap rejections / `NO_SEGMENTS` | 1.74 / 0.72 | 1.50 / 0.54 | 0.52 / 0 | 0.43 / 0 | −1.15 / −0.63 (<0.001) | |
| Input tokens per case | 87.7k | 85.0k | 61.2k | 67.1k | **−22.2k** (<0.001) | −1.7k |
| Output tokens per case | 4.97k | 4.91k | 4.23k | 4.43k | **−608** (0.001) | −75 |
| Cost per case | $0.0040 | $0.0038 | $0.0031 | $0.0033 | **−$0.00075, −19%** (<0.001) | −$0.00001 |
| Case latency p50 / p95 (s) | 32.2 / 52.9 | 29.1 / 58.0 | 25.3 / 43.9 | 25.3 / 45.7 | **−5.0 s mean** (<0.001) | +1.1 s |
| Tool calls per case | 11.2 | 11.0 | 8.4 | 9.4 | −2.16 (<0.001) | |
| Distinct row ids retrieved / source ids cited | 10.4 / 10.4 | 9.8 / 9.6 | 7.0 / 9.5 | 9.1 / 9.8 | −2.06 (0.014) / −0.35 (0.20) | |

Every new repeat is better than every b0 repeat on calls, wasted calls, tokens, cost and latency (reproduced). Remaining limit-GroupCap rejections are first attempts that now end at once with `REDUNDANT_AD_LIMIT` (no retry). The drop in retrieved ids comes from re-reads during the old retry loops: the `limits` view falls from 0.59 to 0.34 calls per case and `ad-limit` ids from 1.10 to 0.60; cited ids do not change above noise, allocations are 100% equal and harness-v2 has no fail and no new code (`INTERNAL_LABEL_IN_TEXT` 47/43 → 35/43, `BREAKDOWN_NO_DIMENSION` 2/2 → 3/3, one `FORECAST_STATUS_CONFIRMED` in new-1, all B0 codes).

Decision H2 + H3: kept. Target metric (model calls, wasted calls, cost) improves beyond noise on the targeted set and reproduces; `dev-regress` passes every regression rule.

Rejected alternatives: accept `<limit_id>.<field>` span pointers (as for `request.<field>`): grounding would pass, but the obligation stays redundant and adds a solver constraint the solver already has; a prompt line against restating limits: three other tracks edit the same prompt, and the tool reason alone removes the retries.

## 4. ScaleDown re-ablation (updated) and recommendation

Same design as `audit_b0/ablation` (2 repeats per arm, paired sign-flip test, repeat noise), now on the new integration.

| | B0 integration (on − off) | New integration (on − off) |
| --- | --- | --- |
| Wait before first model call | +7.6 s (p < 0.001) | +1.9 s (p < 0.001; bounded by `deadline_s`) |
| Case latency | +8.2 s (p < 0.001) | +0.9 s (p = 0.32, inside noise) |
| ScaleDown cost per case (metered) | $0.00043 | $0.00003 (answered batches only; cancelled requests are not metered, at most about $0.00008 if billed) |
| Hints shown | 100/158 | 21/158 |
| Correctness, corrections, calls, tokens, citations | no effect | no effect |
| Advisor errors | 14 runs (13 time-outs, one 429) | 137/158 runs with at least one batch after the deadline; 0 HTTP errors |

ScaleDown batch latency in this window: p50 0.9 s for answered batches, but only 160 of 474 batches answered within 2 s (B0 window: p50 1.3 s to 6.3 s per batch). With a short deadline the advisor is nearly free but also nearly silent; with a long deadline (B0) it costs about 8 s per case. In neither form did it change an allocation, a correction round or a citation above noise (4 arm-repeats in B0, 4 here).

Recommendation to the owner: disable (`[advisor] enabled = false`) for the scored run; it removes an external dependency and about 2 s per case with no measured loss. If the advisor must stay, keep the new integration (the default of this branch). The switch works both ways (test `test_enabled_switch_builds_or_skips_advisor`; arms `trd-on` / `trd-off`).

## 5. Full-run throughput (500 cases; analysis only, no run)

- B0 full run: concurrency 12, 1716 s for the first session; no HTTP 429 and no retry-exhaustion from Muse in the 300 dev traces; call latency p50 5.0 s, p95 11.8 s. Effective parallelism = 500 × 39 s / 1716 s ≈ 11.4, so the run was bound by the client cap `max_in_flight = 12` (`llm/openai_compat.py`), not by the provider.
- The adapter retries 429/5xx/time-outs 4 times with jittered exponential backoff (cap 20 s, honours `Retry-After`); the loop then waits 20/45/90 s before it fails the case; failed cases stay resumable. This is sufficient for a single 500-case run.
- Expected wall time with this branch at concurrency 12 (advisor off): 500 × about 31 s / 12 ≈ 22 min (B0 with advisor on ≈ 29 min).
- Not changed: concurrency above 12 needs `max_in_flight` above 12 and a measured Muse concurrency limit; it could not be probed safely while four tracks share the quota.

## 6. Cost of this track's runs

dev-regress runs: $1.25 (8 run halves, 316 case-runs). Targeted runs: $0.77 (4 × 54 case-runs). Total about $2.02 (472 case-runs, no resume needed). Placeholder prices.

## 7. Stop reason

Stopped with evidence of no further meaningful headroom inside this track's scope:
- The largest remaining waste is `submit_plan` correction rounds (147 of 156 wasted calls; 87% `PROSE_NUMBER_UNBOUND`, fixed in one round in 60 of 63 cases). It is a strict output check and belongs to Track B (prose-number binding); loosening it would break the strictness rule.
- Context: cached input is about 20% of cost; a dossier cut gains under 1% (H4).
- Throughput: B0 had no provider throttling at concurrency 12; above 12 needs a provider probe that the shared quota does not allow now.

Open risks: the facet thresholds are fitted on the same 79 cases (heuristic truth); ScaleDown requests cancelled at the deadline may still be billed (not metered); `INTERNAL_LABEL_IN_TEXT` +5.7 points on `dev-regress` (p = 0.11, not above noise, lower on the targeted set).
