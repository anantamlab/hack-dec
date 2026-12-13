# Render-line A/B (case_52 regression follow-up)

## 2026-12-13 11:05–11:20 IST

Hypothesis: the case_52 abstention in `p5-int-1-d` comes from judging the full source image when the signed clearance (`ad-limit_703`) clears only the top 76% render. A prompt line "judge the cleared render (crop / window / version), not content outside it" would prevent it.

Prevalence: 1 distinct crop-render clearance text in `ad_limits` (the Nashik storefront photo, used by case_52 and case_595); about 6 other texts name a cut or a version of the artwork.

Setup: `render_ab.py` patches `SYSTEM_PROMPT` in memory only (p5.0 + one line before the inspect_media line; `PROMPT_VERSION` suffix `-render`). Same config as the integration runs. Dev and sample ids only (holdout assertions from `../live.py`).

| Arm | Runs | case_52 funded as B0 | case_595 funded as B0 | crop calls on 52/595 |
| --- | --- | --- | --- | --- |
| control p5.0 | p5-render-c1, c2 | 2/2 | 2/2 | 1, 1 |
| render line | p5-render-r1, r2, r3 | 3/3 | 2/2 | 2, 1, 1 |
| render line, 30 compliance dev cases | p5-render-cmp | – | – | 30/30 equal to B0 |

All case_52 records with the p5.0 prompt: 3/4 fund (p5-int-1-d abstained). p4.1 2/2, B0 1/1.

Decision: REJECT. The control does not reproduce the failure (2/2), so the line shows no gain beyond noise; the charter requires a reproduced improvement. The line also does no measurable harm (30/30), but an unmeasured prompt change before the freeze adds risk. Residual risk: the over-strict creative-compliance reading occurs at about 1 per 600 dev case-runs in both p4.1 and p5.0.

## 2026-12-13 11:35–11:50 IST: full run after the independent review (blocker 1)

Reason: the independent review (`../review_p5/REVIEW.md`) lists "judge the signed render before solving" as a freeze blocker. This run measures the render line on the full dev set so that the owner decision has data. Code: working tree at `c67b934` (p5.0 + blocker-2 verifier fix) + the render line in memory. `run_full.sh`: 300 dev cases (concurrency 10) and 37 samples (concurrency 4), one repeat, the same pattern as `p5-int-*`. `compare_full.py` → `metrics_full.json`.

| Metric | p5.0 run 1 / 2 | render line (`p5-render-full-*`) |
| --- | --- | --- |
| Dev pass / warn / fail | 287/12/1 · 288/12/0 | 287/12/1 |
| Dev fail | case_52 ORACLE_REGRET ($150 unallocated) | **case_451 ORACLE_ILLEGAL** (funds a cell the oracle marks non-compliant) |
| Dev allocation equal to B0 | 299 · 300 | 299 (case_52 funded) |
| Agreement with p5.0 run 1 / 2 | – | 99.33% / 99.67% |
| Samples equal to worked plans | 36 · 37 | 37 |
| Cost per dev case | $0.00360 · $0.00349 | $0.00344 |
| p95 dev (s) | 46.6 · 50.5 | 59.9 (B0 66.7; +15% limit 76.7) |
| New warning codes vs p5.0 | – | none (ORACLE_ILLEGAL is a fail code, new vs p4.1 and p5.0) |
| Traces with a CITATION_UNKNOWN rejection | 2 · 6 | 2 (+2 samples) |

case_451 (trace line 22): Q3 says placement approval needs "Cozy Cottage unboxing or gift-focused copy". The agent judged ad_51 compliant from gift *visuals* and ad_50 non-compliant with the note "Copy is not gift-focused". ad_50 funded in B0, both p4.1 and both p5.0 runs (5/5). No clearance or render is involved, so the render line has no plausible causal role; this is the same placement-judgment variance as case_581 and case_52, but in the illegal direction.

Decision: REJECT stands. The line fixed case_52 in this run, but it shows no gain beyond noise (1/600 → 0/300), and its only full run has a fail. Under the charter (zero fails, gain beyond noise) it is not accepted. The trade-off goes to the owner (`../FREEZE_READINESS.md` section 6).
