# P5-11, P5-21, P5-22: verify evidence (2026-12-13)

Branch `phase5/verify-evidence` from `main` @ 578bc91. Offline only; no live runs.

## Hypotheses

- P5-11: `record_judgments` accepts any `M/D/J/O` + digits id, so a compliant judgment can cite an observation that does not exist, and the verifier accepts a funded cell under a binding `PlacementRequirement` with no evidence of that cell's creative.
- P5-21: `inspect_media` does not check that `delivery_id` is a delivery of `ad_id`, and samples `[min start, max end]` of the segment rows, so the gap between disjoint segments is sampled. Whole-video fallback frames are not marked.
- P5-22: the `timestamp_citation` deliverable is met by any `mm:ss` text (`99:59` passes); cited times are not checked against the video length, the cited played window, or the ad that owns the cited segments (`case_268`).

## Reproduction (before the fix)

`code/tests/test_p5_verify_evidence.py` against 578bc91 code: 9 failed, 1 passed (the text-only control). Output: `before.txt`.

## Change

- `code/orchestrate/tools/__init__.py`
  - `record_judgments`: `M/D/J` ids must exist in the ledger; `O` ids must be registered; other refs must be surfaced (as before).
  - `inspect_media`: a `delivery_id` that is not a delivery of the ad gives `ToolError DELIVERY_MISMATCH` with the ad's delivery ids (no image is used). The played window is the union of the delivery's segment intervals (`_union`); `media.sample` already takes a list of windows. Every video frame of a delivery request has `in_played_window`; whole-video fallback frames are `false`, and the note and the contact-sheet label say so.
  - `submit_plan`: passes `media_durations` (ad id -> longest video duration, `MediaService.probe`) to `verify`.
- `code/orchestrate/verify/__init__.py`
  - `parse_timestamps` (mm:ss, mm:ss.mmm, h:mm:ss; ms from the start of the original video; clock times with AM/PM are not timestamps; whole seconds have 1000 ms rounding slack).
  - PlacementRequirement: a compliant judgment must cite ledger ids that exist; for an ad with media it must cite an `M` observation of that ad, or of the same media file (shared asset). Text-only ads: any resolving ref (copy row). Code `OBL_PLACEMENT_COMPLIANCE`.
  - `creative_timestamps`: a time past the end of the recommendation ad's video (duration, extended to the ad's last segment `end_ms`) is hard `CITATION_UNKNOWN`, and such a reference does not satisfy `timestamp_citation`. Advisories (non-blocking): a time outside the played windows of the cited segments' deliveries (`CITATION_NOT_VISIBLE`), and cited segments that all belong to another ad (`CITATION_UNKNOWN`).
  - No new verdict codes (the contract is frozen); advisory severity uses the `severity=` override.
- `code/CONTRACTS.md`: one sentence on the new checks.

## False-positive replay

`replay.py <code_dir> <out.json> <media_cache>` rebuilds each recorded accepted final plan: fresh sandbox, the attempt's `register_obligations` calls, the attempt's recorded ledger, then `submit_plan` (dry run) with a `MediaService`. Runs: int-p41-1/2-d, int-p41-1/2-s, cmp-p41-1..3, int-rep581-1..5, p45-int-s, p45-int-cmp, p5fix-1/2, rt-* (holdout ids skipped; 6 rt plans skipped because their sandbox digest differs, i.e. a modified dataset).

| Step | Plans | Accepted |
|---|---|---|
| Base code 578bc91 | 883 | 883 |
| First version (all checks hard) | 883 | 873 |
| Final version | 883 | 883 |

First-version rejections and judgement:

| Plan | Check | Judgement | Action |
|---|---|---|---|
| int-p41-1-d case_176, case_283 | `10:01` past the end | false positive: a clock time in a peer image ("10:01 AM") | AM/PM times are not timestamps |
| int-p41-1-d case_249 | `00:10.005` past 10000 ms | false positive: the segment row ends at 10005 ms | end = max(duration, last segment end) |
| cmp-p41-3 case_455 | placement judgment without an M id of ad_217 | false positive: cites M2 of ad_216, the same image file; the requirement is about body copy | accept an observation of the same media file |
| cmp-p41-3 case_391, p45-int-cmp case_391 | played window | false positive: a proposed edit to the opening (00:02.795) of the master video; the segment is cited for the kept table shot | advisory |
| p45-int-cmp case_216 | played window | false positive: the time is in ad_194's cited window | window = union over all cited segments; no flag now |
| cmp-p41-1 case_216, p45-int-cmp case_126 | other-ad segments | false positive: an element borrowed from the other arm's video for a follow-up test | advisory |
| cmp-p41-2 case_268 | other-ad segments | true defect (an ad_203 edit attached to ad_202), low impact | advisory (cannot be told apart from the two above) |

Final: 0 new rejections in 883 plans. 238 plans (244 funded cells) were under a binding PlacementRequirement and all pass the M-id rule. 0 recorded `record_judgments` refs are missing from the ledger; 0 of 341 recorded `inspect_media` calls with a delivery name another ad's delivery. Five plans get the new advisories (`replay_summary.json`).

The eight out-of-window endpoints of `media_trace.json`: the advisories flag 5 (cmp-p41-1 case_216, cmp-p41-2 case_268, p45-int-cmp case_126, cmp-p41-3 case_391, p45-int-cmp case_391); the hard checks reject 0. p45-int-cmp case_216 is inside the union of its cited windows; case_86 (two runs) cites no same-ad segment in the recommendation itself (media_trace used the row-level evidence refs). Only case_268 is a real defect.

## Commands

```
cd code
<venv python> -m pytest -q -p no:cacheprovider tests/test_p5_verify_evidence.py
<venv python> ../analysis/redteam_p5/fixes/verify-evidence/replay.py <base code> base.json <cache>
<venv python> ../analysis/redteam_p5/fixes/verify-evidence/replay.py . new.json <cache>
<venv python> -m pytest -q -p no:cacheprovider
```

## Decision

Keep the hard checks that have 0 false positives on 883 plans: ledger ids in judgments, M-id evidence for placement compliance, delivery/ad match and union windows in `inspect_media`, timestamps past the video end. The played-window and other-ad checks are advisories: as hard checks they would reject 5 plans, of which 4 are legitimate.

## Follow-up: review P5 blocker 2 (parent agent, 2026-12-13 ~11:30 IST)

Defect (`review_p5/REVIEW.md`, `review_p5/repro_timestamps.py`): `_beyond_video` used only the duration of the recommendation ad. A valid `00:14` citation of an 18 s source video (ad_12) failed against the 10.005 s recipient (ad_13): hard `CITATION_UNKNOWN` + `DELIVERABLE_MISSING`. Second defect: the `timestamp_citation` deliverable used the loose `_TS_RE`, so `00:61` and `10:01 AM` satisfied it.

Fix (`code/orchestrate/verify/__init__.py`): the bound is the longest video among the recipient ad and every ad the recommendation cites (segment, delivery or ad ids in `source_ids`; ad ids in the reference text), with segment rows that end later. An unknown duration of any candidate ad disables the hard bound. The deliverable needs a timestamp that `_stamps` parses.

Tests: `test_timestamp_bound_uses_the_cited_source_video`, `test_timestamp_deliverable_needs_a_parseable_timestamp` (both fail on 93e7a54 for the borrowed-scene and `00:61` paths). Full suite: 814 passed, 13 skipped, 1 xfailed.

Replay (`replay.py`, now also the four p5.0 integration runs): base 93e7a54 vs fixed tree, 1557 accepted plans, 1557/1557 accepted in both, 0 per-plan differences (6 skipped: modified-dataset rt runs).
