# Phase 5.7 agent 1: creative citations (review HIGH-1)

## Change
- `code/orchestrate/assemble/__init__.py`: `build_row` now cites every creative `source_ids` entry in
  `evidence_refs_json`. Draft `evidence_refs` stay first, unchanged, in order. Then each creative id that is
  not yet cited follows, in recommendation order, then id order (deduplicated). Its `detail` is the model's own
  `element` and `reference` text (`"video opening: 00:03–00:04"`), with no new words.
- The creative row keeps one `source_id` (the first id), as the contract requires. Column names and JSON
  shapes do not change.
- Post-serialization check `creative_citation_gaps(draft, row)`: every draft creative id must be in
  `evidence_refs_json`, and each creative row must keep its first id. On a gap, `build_row` raises
  `AssemblyError("CREATIVE_CITATION_DROPPED")`. `submit_plan` reports that as a hard `OUTPUT_CONTRACT` violation.
- Tests: `code/tests/test_p57_creative_citations.py` (5 tests). Full suite: 863 passed, 13 skipped, 1 xfailed.

## Replay (offline, no model calls)
`replay.py <code_dir> <out.json> <media_cache_copy>`. It rebuilds each case state from the trace:
- the attempt's `register_obligations` calls
- the recorded ledger
- `submit_plan` (not a dry run) on the last accepted non-dry-run plan

Then it compares the assembled row with the recorded `output.csv`. Only dev cases are used (`split.json`).

| | p5f-1-d | p5f-2-d |
|---|---|---|
| dev cases replayed / accepted again | 300 / 300 | 300 / 300 |
| rows whose `evidence_refs_json` changed | 114 | 112 |
| evidence refs added | 185 | 198 |
| (case, id) pairs dropped by the old code, now restored | 92 in 60 cases | 109 in 66 cases |
| ids absent from the whole old row text | 31 in 20 cases | 35 in 20 cases |
| ids absent from the whole new row text | 0 | 0 |
| old evidence refs kept as a prefix, same order | all rows | all rows |
| non-evidence column differences | 1 (`case_323` `decision_metrics_json`) | 1 (same) |

`case_323` difference: commit `df8fb61` changed it after the runs (`a dashboard export row never replaces a
settled outcome count`). With that commit, the metric changed from 27 outcomes / 4.14 to 13 / 8.6. This change
did not cause it. All other columns are byte-identical, including allocations, `unallocated_budget_usd`,
`creative_recommendations_json` and `rationale`.

## Creative references without an `ad_`/`delivery_`/`video-segment_` id in the recorded `evidence_refs_json`

| class | p5f-1-d | p5f-2-d |
|---|---|---|
| cases in scope | 64 | 69 |
| (a) fixed by this change (the creative `source_ids` held such an id) | 47 | 48 |
| (b) grounded by another valid citation | 17 | 21 |
| (c) not grounded | 0 | 0 |

(b) contains 38 cases and 56 references. In 55 references, the recommendation names an ad. That ad's own
deliveries have `outcome-report` or `secondary-report` rows, and those rows are cited (sometimes also
`ab-test`, `ad-limit` or `scope` rows). One reference is a new idea (null ad). It cites outcome reports, and
its reference describes a planning-deck row, not creative content.

## Fabrication measurement (600 accepted dev drafts)
- Quoted copy lines in `reference`: 205 in total.
  - 62 match the cited ads' `ad_copy`/`cta` verbatim.
  - 4 match only after a case, space or end-punctuation normalization.
  - 138 do not match the copy text, and the cited ads have media. On-screen or spoken text can be the source,
    so a check on copy text alone cannot decide them.
  - 1 does not match and has no ad: it is a new-idea recommendation that proposes a new line.
  - Measured fabrication among checkable quotes (text-only ads): 0.
- Timestamps: no hard out-of-video timestamps (the verifier rejects these). No played-window advisories. One
  advisory (`p5f-1-d/case_570`): the timestamp is attached to `ad_12`, but the cited segment belongs to `ad_13`.

## Rules
No new rejection rule was added:
- Quote rule: on dev it has 0 true positives. It cannot check 138 of 205 quotes (media ads). A quoted proposed
  line is legal text, so a rule could reject a valid holdout plan.
- Timestamp rule: the existing `CITATION_UNKNOWN`/`CITATION_NOT_VISIBLE` checks already cover it. Dev has 0
  hard cases and 1 advisory.
