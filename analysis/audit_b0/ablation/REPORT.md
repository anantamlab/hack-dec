# ScaleDown advisor ablation (advisor on vs off)

Written by the parent from the ablation subagent's returned report (the subagent could not write `.md` files); numbers unchanged. Date 2026-12-13 (+05:30). Subject: `baseline-b0` (main `8b449bd`), `muse-ember-1.1`. Nothing under `M/code` or `M/dataset` changed. Runs: `M/runs/abl-*` (ignored by Git).

## 1. Design

| Item | Value |
| --- | --- |
| Arms | `on` = `configs/abl-on.toml` (B0 setting), `off` = `configs/abl-off.toml` |
| Difference | Only `[advisor] enabled` (`diff`: line 9 `true` / `false`) |
| Same in both | Model, prompt `b0.3`, tools, limits, seed 0, provider default temperature, concurrency 8 |
| Repeats | 2 per arm, order on-1, off-1, on-2, off-2 (samples, then dev) |
| Run ids | `abl-{on,off}-{1,2}-{s,d}` (`-s` 37 samples, `-d` 42 dev cases) |
| Driver / analysis | `run_ablation.sh` (run, resume, evaluate), `analyze_ablation.py` → `metrics.json` |
| Cases | 37 samples + 42 dev cases (2 per archetype, `split.json` dev, `random.Random(7)`, `dev_cases.json`); the script asserts no holdout case |

Run health: 79/79 accepted in all 4 arm-repeats. One resume (`abl-on-2-d case_200`, `corrections_exhausted`, accepted on resume). One HTTP 429, from ScaleDown. 6 primary call errors, all retried.

## 2. Per-arm results (79 cases each)

| Metric | on-1 | on-2 | off-1 | off-2 |
| --- | --- | --- | --- | --- |
| Samples equal to worked plan (±$1) | 35/37 | 37/37 | 36/37 | 37/37 |
| Dev allocation equal to B0 | 42/42 | 42/42 | 42/42 | 42/42 |
| harness-v1, samples (pass/warn/fail) | 35/2/0 | 37/0/0 | 36/1/0 | 37/0/0 |
| harness-v1, dev | 34/8/0 | 34/8/0 | 33/9/0 | 34/8/0 |
| Correction rounds per case | 0.43 | 0.47 | 0.52 | 0.53 |
| Primary model calls per case | 5.80 | 5.84 | 5.37 | 5.75 |
| Input tokens per case (cached) | 89.4k (83.9k) | 89.5k (83.6k) | 82.1k (76.6k) | 86.8k (81.4k) |
| Output tokens per case | 5.51k | 5.54k | 5.30k | 5.49k |
| Primary cost per case | $0.0041 | $0.0042 | $0.0040 | $0.0041 |
| ScaleDown cost per case | $0.00042 | $0.00045 | 0 | 0 |
| Case latency p50 / p95 (s) | 43.5 / 65.8 | 33.6 / 52.4 | 30.0 / 53.9 | 30.2 / 49.0 |
| Wait before first model call p50 (s) | 10.3 | 3.5 | 0.08 | 0.05 |
| Advisor failures | 14 (13 time-outs, 1 HTTP 429) | 0 | – | – |
| Tool calls per case | 10.86 | 10.30 | 10.05 | 9.95 |
| Distinct row ids retrieved per case | 9.96 | 9.70 | 8.63 | 8.82 |
| Distinct source ids cited per case | 11.28 | 10.87 | 11.05 | 10.76 |

Prices are placeholders (not verified). Total ablation spend about $1.37. Sample mismatches (`case_04` on-1 and off-1, `case_25` on-1) had no hint shown.

## 3. Noise floor and paired test

Allocation agreement: on-1 vs on-2 97.5%, off-1 vs off-2 98.7%, on vs off 98.7% to 100%; dev cases 100% in every pair.

Paired sign-flip permutation test (per case mean of 2 repeats, on minus off; 20,000 permutations). Noise contrast = repeat 1 minus repeat 2.

| Metric | on − off | p | rep1 − rep2 (noise) | p (noise) |
| --- | --- | --- | --- | --- |
| Correct | −0.006 | 1.0 | −0.019 | 0.50 |
| Correction rounds | −0.076 | 0.20 | −0.025 | 0.73 |
| Model calls | +0.26 | 0.22 | −0.21 | 0.35 |
| Input tokens | +5,020 | 0.15 | −2,355 | 0.49 |
| Primary cost (USD) | +0.00014 | 0.36 | −0.00009 | 0.60 |
| Case latency (s) | **+8.2** | <0.001 | +4.9 | <0.001 (on arm only) |
| Wait before first call (s) | **+7.6** | <0.001 | +3.7 | <0.001 (on arm only) |
| Tool calls | +0.58 | 0.07 | +0.33 | 0.31 |
| Row ids retrieved | +1.10 | 0.09 | +0.04 | 0.95 |

Only latency differs above noise. The loop waits for the advisor before the first model call (`orchestrate/agent/loop.py:120-128`).

## 4. What the advisor returns

- Advisor called live in all 158 on-arm case-runs, never in the off arm (trace `start` event and `usage.json`). No cache.
- Hint shown in 100/158: any advisor error drops all facets (`_advisor_hints` returns `None` on `error`); 44 runs had no facet ≥ 0.6.
- Shown facets (heuristic truth from `analysis/raw/request_flags.json`): 46% right, 33% wrong, 21% `allocation_split` (true for every case). Low precision: `creative_element` 0.38, `minimum_evidence` 0.33, `test_cost_timing` 0.44, `comparison_review` 0.50. `block_reservation` recall 0.09.
- Not repeatable: facet scores move by up to 0.29 on the same text; same hinted set in 52/65 pairs.
- Tool suggestion: `get_evidence` in 153/158; never shown to the agent (`loop.py:78-84`).
- Wrong or doubtful hints changed the path in 5 runs (extra `inspect_media` or obligation calls); none changed an allocation. Right hints were followed 70/88 vs 65/88 without the hint. The agent text never refers to a hint.

## 5. Conclusion

No measurable value above noise; measurable cost (+7.6 s per case, +10% cost at placeholder prices, an external dependency with 14 failures in one repeat). Options for the owner:

1. Disable (`[advisor] enabled = false`), keep the switch.
2. Keep, after integration fixes, then repeat this ablation: (a) do not block the first model call (deadline about 2 s); (b) drop the Toolcall request or show it; (c) keep facets that answered when one batch fails; (d) drop `allocation_split`, raise thresholds of low-precision facets.

Limits: 2 repeats, 79 cases; an effect below about 2 cases in 79 cannot be excluded; dev allocations were fully stable, so they cannot show a decision effect; facet truth is heuristic.
