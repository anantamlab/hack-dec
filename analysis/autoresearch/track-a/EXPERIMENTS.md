# Track A (Evidence Grounding): experiments

Base `phase4/integration` at `cbe514c`. Model `muse-ember-1.1`; every run uses `track-a.toml` (a copy of `code/configs/muse-ember.toml`; advisor on, as B0), plus a `[paths]` block that points `runs/` and `dataset/` to this worktree. Runs: `runs/ta-<exp>-<rep>-<part>` (not in git; part `t` = breakdown set, `v` = visual set, `s` = 37 samples, `d` = 42 dev-regress cases). Each run used the code of one commit, checked out as a detached snapshot worktree (`wt-track-a-snap-<exp>`). Driver: `run2.sh` (concurrency 4). Tools in this folder: `summ.py` (harness-v2 codes, allocation agreement, primary cost, wall time), `visual_claims.py`, `timestamp_support.py`, `show_recs.py`. Only dev cases and samples were run or read. No holdout row was read: B0 dev numbers come from `runs/ref/b0_dev_output.csv`, which has only the 300 dev rows of `b0-full-muse-01`.

## 1. Starting metrics (B0, harness-v2, no API cost)

| Set | Result |
| --- | --- |
| 300 dev (`b0-full-muse-01`, dev rows only) | 0 fail. Code counts: `INTERNAL_LABEL_IN_TEXT` 237, `BREAKDOWN_NO_DIMENSION` 15, `FORECAST_STATUS_CONFIRMED` 10, `METRIC_UNVERIFIED` 10, `METRIC_SOURCE_DASHBOARD` 1, `CITATION_SUPERSEDED` 1 (the charter numbers repeat exactly) |
| dev-regress, `abl-on-{1,2}` | samples: 35/37 and 37/37 equal to the worked plans; dev 42/42 and 42/42 equal to B0; 0 fail; `BREAKDOWN_NO_DIMENSION` 2 and 1 |
| B0 primary cost per case (dev-regress, 4 runs) | samples 0.00423 / 0.00407 USD; dev 0.00408 / 0.00431 USD; mean 0.00417 USD |
| B0 wall p95 per case | samples 64.9 / 51.9 s; dev 66.8 / 58.2 s |
| Timestamp anchoring (`timestamp_support.py`, 300 dev) | 157/173 cited mm:ss timestamps are inside a frame that the model saw (0.908). Most misses are the start or end of a window, or 00:00 |
| Visual claim on an ad that was not inspected (`visual_claims.py`, 300 dev) | 19/300 cases |

Areas that are already strong (checked, not changed): `CITATION_NOT_VISIBLE`, `CITATION_OTHER_CASE` and `UNKNOWN_ID` are 0 in all B0 dev rows. `test_no_leakage_over_all_537_requests` passes. A/B credit: the harness and the audit find no defect. Comparison interpretation has no code in harness-v2 and no audit finding outside the cases below.

## 2. Demonstrated opportunities (checked again on dev data)

| # | Mechanism | Evidence | Dev reach |
| --- | --- | --- | --- |
| O1 | `_snapshot_roles` makes the newest row current, also an "Operational dashboard export" (rolling count that includes duplicates and pending checks) | `case_323`: the metric row has 27 (dashboard); the decision uses the signed 13 | 1 dev case. The whole dataset has only 2 such rows |
| O2 | Evidence is keyed by scope. Nothing names the dimension that differs, so the model writes "scope breakdown" | B0 rationales, for example `case_234` ("the breakdown that matters is scope by ad") | 26 dev cases ask "which breakdown"; B0 fails 15 (B0 rerun: 17) |
| O3 | The contact sheet uses the midpoints of 8 slices. The first frame is at window start + W/16, so the opening shot and the window edges are never shown | `case_328` ("opening car interior"; the video opens on an airport walk), `case_391` (whole-window claim) | 45 dev cases use `played_window`; 149 use `overview` |
| O4 | Creative claims without inspection; on-image text not read; a creative opinion overrides the outcome definition | `case_580`, `case_595`, `case_519` | proxy 19/300 |

## 3. Hypotheses, runs and decisions

### H1: report authority before date (O1). Decision: rejected (evaluator conflict)

- Hypothesis: if an operational-export row cannot displace a settled row of the same series, then `METRIC_SOURCE_DASHBOARD` goes to 0 and the metric row shows the signed count.
- Change (exp1, `f781579`): `gateway._snapshot_roles(..., authority_field="measurement_definition")`; the dossier marks the row "superseded: operational export".
- Runs `ta-e1-1-t`, `ta-e1-2-t`: `METRIC_SOURCE_DASHBOARD` 1 → 0 in both runs. But `case_323` now gets the hard fail `METRIC_VALUE` (expected 27, observed 13).
- Root cause (evaluator defect, not changed): harness-v2 `METRIC_VALUE` (`harness.py` ~l.695) and `CITATION_SUPERSEDED` (~l.798) compute the current outcome by date only, so they expect the dashboard count. `METRIC_SOURCE_DASHBOARD` (`v2.py` l.149) warns on that same count. No metric row can satisfy both checks. The acceptance rule "zero fails" therefore blocks every fix of O1.
- Other facts: the effect is limited to 1 dev case (and 1 holdout case, per the audit). The B0 allocation was already correct. Removed in exp2. Owner action: make `METRIC_VALUE`/`CITATION_SUPERSEDED` use the same authority rule as `METRIC_SOURCE_DASHBOARD`; then H1 can come back with one commit (`f781579`, gateway and dossier parts).

### H2: name the differing delivery dimension (O2). Decision: kept

- Hypothesis: if the dossier lists the scope dimensions that differ, labels each cell with them, and one prompt line asks for the dimension, then `BREAKDOWN_NO_DIMENSION` on the 26 dev breakdown cases falls from about 15 to at most 3, in two runs. Allocations stay the same.
- Change: `dossier.differing_dimensions()`; a line "Delivery dimensions that differ between these scopes: ..."; cell headings `### scope_x x ad_y (Northeast, desktop, web)`; one prompt line (`prompts.py`, section "Creative and comparison work"). Tests: `test_track_a_evidence.py::test_differing_dimensions_*`.
- Targeted set (`targeted_cases.json`): the 26 dev cases whose question matches `/which breakdown/i` (the harness-v2 trigger; selected by the question, not by failure), plus `case_323`.

| Run | `BREAKDOWN_NO_DIMENSION` | Allocation = B0 | Fails | Primary cost / case |
| --- | ---: | ---: | ---: | ---: |
| B0 (`b0-full`, dev rows) | 15/26 | - | 0 | - |
| B0 rerun `ta-b0ctl-1-t` | 17/26 | 27/27 | 0 | 0.00214 |
| `ta-e1-1-t` | 0/26 | 27/27 | 1 (H1 conflict, `case_323`) | 0.00268 |
| `ta-e1-2-t` | 0/26 | 27/27 | 1 (same) | 0.00232 |

- Quality check by hand (not only the keyword): `case_169` "The device/OS breakdown within the same Northeast audience reverses the ad ranking"; `case_234` "device/OS (mobile/iOS vs desktop/web) ... ad_114 wins on desktop while ad_113 is cheaper on mobile"; `case_519` names country/region, device, OS and language. The audit marked `case_519` as a decision error ("breakdown" answered with the outcome definition); that answer is now the country x device split.
- dev-regress with exp1 code (H1 does not touch any dev-regress case; checked: `case_323` is the only dev or sample case with an operational-export row):

| Run | Agreement | Fails | New code | `BREAKDOWN_NO_DIMENSION` | Cost / case | Wall p95 |
| --- | --- | ---: | --- | ---: | ---: | ---: |
| `ta-e1-1-s` | 35/37 worked (same 2 as B0: `case_04`, `case_25`), 37/37 vs `abl-on-1-s` | 0 | none | 0 | 0.00475 | 56.8 s |
| `ta-e1-2-s` | 35/37 worked, 37/37 vs rep 1 | 0 | none | 0 | 0.00435 | 70.9 s |
| `ta-e1-1-d` | 42/42 vs B0 | 0 | none | 0 (B0: 2, 1) | 0.00450 | 67.2 s |
| `ta-e1-2-d` | 42/42 vs B0 | 0 | none | 0 | 0.00421 | 64.2 s |

  Cost per case on dev-regress: 0.00445 vs B0 0.00417 (+6.7%). p95: 64.8 vs 60.5 s on average (+7%). Both are within +15%.
- Watched, not attributed: `INTERNAL_LABEL_IN_TEXT` (the target of another track) on samples is 28 and 32 vs B0 26 and 26. On dev it is 35 and 31 vs B0 28, 31 and 36 (`b0-full`). The new hits are D labels in the rationale of cases without a breakdown question. This is inside the B0 spread on dev.

### H3: window-edge contact sheets (O3). Decision: rejected (acceptance rule; promising, needs a larger check)

- Hypothesis: if the contact sheet includes the first and last displayed frames of the window (12 frames, edge-inclusive spacing), then cited timestamps fall on frames that the model saw. Opening-shot claims become correct (`case_328`), and no allocation changes.
- Change: `MediaService.sample(..., edges=True)`; `inspect_media` overview/played_window uses `VIDEO_SHEET_FRAMES = 12, edges=True`; the tool note says that the sheet shows samples only (whole-window claims hold only where a frame shows them; use mode `times`). Tests: `test_sample_edges_shows_window_opening_and_closing_frames`, `test_inspect_media_played_window_sheet_uses_window_edges`.
- Spacing: played window W: first frame at window start (B0: +W/16); spacing W/11 (B0: W/8). For a 15 s video, 1.36 s (B0: 1.9 s).
- Visual set (`video_cases.json`, 30 cases): `case_328`, `case_391` + 8 random dev cases with `played_window` in B0 (seed 7), plus the 19 proxy cases and `case_595`. The proxy part is selected by a B0 defect, so B0 reruns on the same set (`ta-b0ctl-{1,2}-v`) are the control for regression to the mean.

| Run (code) | Anchored timestamps | `case_328` opening shot right | `case_391` "throughout the window" claim | `case_595` reads wrong-city footer | Visual-claim proxy | Fails | Alloc = B0 | Cost / case |
| --- | --- | --- | --- | --- | ---: | ---: | --- | ---: |
| `b0-full` dev rows | 33/35 | no ("car interior") | yes | no | 19/30 (selection) | 0 | - | - |
| `ta-b0ctl-1-v` (B0) | 37/37 | no ("car interior at 00:02") | no | no | 5/30 | 0 | 30/30 | 0.00442 |
| `ta-b0ctl-2-v` (B0) | 36/41 | no ("car interior at 00:02") | no | no | 4/30 | 0 | 30/30 | 0.00387 |
| `ta-e2-1-v` (H2+H3+H4) | 52/52 | yes (airport, 00:00) | yes | yes | 1/30 | 0 | 30/30 | 0.00445 |
| `ta-e2-2-v` (H2+H3+H4) | 36/36 | yes | no | no | 4/30 | 0 | 30/30 | 0.00401 |
| `ta-e3-1-v` (H2+H3) | 43/43 | yes (airport, 00:00) | no | no | 3/30 | 0 | 30/30 | 0.00396 |
| `ta-e3-2-v` (H2+H3) | 37/37 | yes (airport, 00:00) | yes | no | 3/30 | 1 (`case_52`, see below) | 29/30 | 0.00415 |

- Anchoring: B0 reruns 73/78 (the 5 misses are window edges: `case_391` 8.895 s, `case_268`, `case_536`); H3 runs 168/168. In all four H3 runs, `case_328` names the real opening shot (airport walk at 00:00); in all three B0 runs it names a car interior at 00:02. The audit truth is: airport walk and hug at 0 to 2.5 s; car interior at about 3 s. Mechanism: the B0 first frame is at +W/16, and the H3 first frame is at the window start.
- No effect: the whole-window claim in `case_391` (B0 1/3, H3 2/4). The model still writes "throughout" when a frame at 00:04.9 shows the phone screen. The tool note does not stop this. The visual-claim proxy does not change.
- Over-strict creative compliance (found in the regression runs): `ta-e3-2-v` `case_52` and `ta-e3-2-d` `case_451` each have an `ORACLE_REGRET` fail. In both cases the model left the whole budget unallocated: it judged that the creative as shipped did not meet the placement clause, while every other run funded the legal optimum. `case_52` is an image case (H3 does not change the image path). `case_451` is a video case (unboxing *or* gift-focused copy; the run said the copy is not gift-focused). Repeat runs of both cases (`ta-{e3,b0,e1}cc-{1,2,3}-x`, `ta-{e3,b0}c52-{3,4,5}-x`):

| Arm | `case_52` funded | `case_451` funded | Unfunded total |
| --- | --- | --- | --- |
| B0 (`b0-full`, controls, repeats; `abl-*` for `case_451`) | 9/9 | 8/8 | 0/17 |
| H2 only (exp1 runs and `e1cc` repeats) | 3/3 | 5/5 | 0/8 |
| H2 + H3 (exp3 runs and repeats; exp2 also funded `case_52` 2/2) | 7/8 | 4/5 | 2/13 |

  2/13 against 0/25 is not significant (Fisher p about 0.1), and the trace gives no causal link to the frames. But the dev-regress run `ta-e3-2-d` has a harness-v2 fail and oracle regret, and the charter rule is absolute.
- Decision: rejected for this PR. The code is in `88def2d`/`d9aad63` (`MediaService.sample(edges=True)`, `VIDEO_SHEET_FRAMES = 12`, tool note, 2 tests). Next step for the owner: run H3 without the tool note (edge sampling only), with at least 4 dev-regress repeats and the two compliance cases x5, before it goes in.

### H4: prompt line "visual claims only from inspected media; read on-image text; no creative override of the outcome definition" (O4). Decision: rejected

- Hypothesis: the line lowers the visual-claim proxy and fixes the on-image-text miss (`case_595`), beyond B0 rerun noise.
- Runs (exp2 = H2 + H3 + H4, `88def2d`): `ta-e2-1-v`, `ta-e2-2-v`. Proxy 1/30 and 4/30, against the B0 reruns 5/30 and 4/30. The drop from 19/20 in `b0-full` is mostly regression to the mean. `case_595` reads the wrong-city footer in 1 of 2 runs (B0 reruns: 0 of 2). `case_580` is grounded in both arms in the reruns (the B0 defect did not repeat).
- Decision: no effect beyond noise. The line is removed in exp3 (`d9aad63`). Rejected alternatives: an automatic check that rejects a recommendation without an M id (that would make code judge prose; B0 has no such verifier field and the proxy is noisy); a forced crop of every image (more image tokens for 1 demonstrated case).

## 4. Final package: H2 only

Code against `cbe514c`: `code/orchestrate/agent/dossier.py` (`differing_dimensions`, the "Delivery dimensions that differ" line, cell headings), one prompt line in `code/orchestrate/agent/prompts.py` (its own line, after the language-comparison line), and `code/tests/test_track_a_evidence.py`. `gateway`, `media` and `tools` are the same as B0. `PROMPT_VERSION` is not changed (other tracks edit the same prompt).

Acceptance evidence: the exp1 runs (`f781579` = H1 + H2). H1 changes only sandboxes with an operational-export row. Among the 37 samples and 300 dev cases this is only `case_323`, which is in no dev-regress run, so the dev-regress runs of exp1 measure exactly the final code.

| Criterion | Result |
| --- | --- |
| Target metric beyond noise, reproduced | `BREAKDOWN_NO_DIMENSION` 0/26 and 0/26 against B0 15/26 and 17/26 |
| dev-regress allocation agreement | samples 35/37 and 35/37 against the worked plans (B0 35/37, 37/37; same 2 cases); dev 42/42 and 42/42 against B0 |
| harness-v2 fails / new codes / oracle regret | 0 / none / none in the 4 dev-regress runs |
| Cost per case, p95 wall | +6.7%, +7% (limit +15%) |
| Tests | `pytest -q`: 747 passed, 13 skipped; new tests in `test_track_a_evidence.py` |

Exp3 dev-regress runs (H2 + H3), for the record: `ta-e3-1-s` 36/37 against the worked plans, `ta-e3-2-s` 36/37, `ta-e3-1-d` 42/42, `ta-e3-2-d` 41/42 (the `case_451` fail above). `BREAKDOWN_NO_DIMENSION` 0 in all 4 runs.

## 5. Cost of Track A runs

32 runs, 601 case runs (all on dev cases or samples), 2.72 USD recorded in total (primary model + advisor; the config says that the prices are placeholders), 56.4M input tokens (mostly cached) and 3.3M output tokens. Evaluator runs had no API cost.

## 6. Stop reason

- O2 is closed: the breakdown code went from about 60% of breakdown cases to 0 in 2 runs, with no regression.
- O1 cannot be fixed under the frozen harness-v2 (contradicting checks; see H1). The evaluator defect is reported.
- O3: H3 fixes the opening-frame error and anchors every timestamp. But it did not pass the absolute dev-regress rule, and the remaining defect (whole-window wording) did not respond to the tool note. It goes to the owner with a concrete next test.
- O4: the prompt line had no effect beyond B0 rerun noise; reruns of B0 already fix `case_580`. `case_595` (on-image text) stays an open risk: B0 reruns 0/3, exp2 1/2.
- The hard stop is 05:30 +05:30. Further H3 variants need at least 4 dev-regress repeats (about 70 min) plus the PR work, so they do not fit before the stop.

## 7. Evaluator defects (harness-v2 is frozen; not changed)

1. `METRIC_VALUE` (hard) and `CITATION_SUPERSEDED` take the newest row as current, also an "Operational dashboard export". `METRIC_SOURCE_DASHBOARD` (warn) flags the same count. For `case_323` no metric row can pass both (runs `ta-e1-1-t`, `ta-e1-2-t`: expected 27, observed 13).
2. `CASE_ORDER` (advisory) fires on every subset run that uses `--cases` with the full request file. This is an artefact, not an agent defect.
