# Phase 5 integration review

Reviewed `phase5/integration` at `93e7a54` against `578bc91`. The review used recorded dev runs and an offline verifier check. It excluded the 200 holdout IDs. No model calls or code changes.

## Freeze blockers

1. **Judge the signed render before solving.** `p5-int-1-d/case_52` left $150 unallocated after judging the historical, uncropped image. The registered obligation correctly specified the cleared top 76%. Ask the agent to inspect a contractually specified crop or trim and judge that render before calling the solver. The crop tool already supports this. The same clearance occurs in `case_457`, which funded in both Phase 5 runs. `code/orchestrate/agent/prompts.py:25`, `:31`, `code/orchestrate/tools/__init__.py:314`, `:518`, `code/orchestrate/agent/loop.py:244`.
2. **Check hard timestamp bounds against the referenced video.** `_beyond_video` uses the ad receiving the edit. It runs before the verifier checks which ad owns the evidence. A valid `00:14` citation from an 18-second source fails when the recipient is 10.005 seconds long. The verifier also emits the intended advisory, but keeps the hard rejection. This can force a correction loop if the agent repeats the valid citation. The challenge permits borrowed creative ideas. Resolve the source before checking its duration, and use an advisory when the source is ambiguous. There were zero such hard rejections in 600 dev case-runs. Earlier replays identified valid borrowed citations in `case_216` and `case_126`. `code/orchestrate/verify/__init__.py:465`, `:565`, `:584`, `:595`, `problem_statement.md:42`, `analysis/redteam_p5/fixes/verify-evidence/EXPERIMENTS.md:44`. [Offline reproduction](repro_timestamps.py).

## Case 52

All five traces have the same sandbox digest. The signed `ad-limit_703` and `ad-limit_704` clear the top 76% for the next Nashik placement. They retain the supplied caption and CTA and exclude artwork showing another store address. The historical pilot used the full image.

Trace numbers below count JSONL lines. The provider left the separate reasoning field empty in all five traces. The comparison uses assistant messages, tool arguments, judgment notes, and final allocations.

| Run | Inspection and decision | Final funding |
| --- | --- | --- |
| `p5-int-1-d` | Lines 4–6 request uncropped overviews. Line 9 locates the Sambhajinagar address in the excluded portion and registers the crop. Line 11 says it will record compliance “for the uncropped artwork”. It queues the solve before the judgments. Line 12 excludes both scope 191 cells. Line 13 records both as `non_compliant`. Lines 17 and 19 accept the empty draft. | $0. Unallocated $150. `ORACLE_REGRET`. |
| `p5-int-2-d` | Lines 4–8 request comparison and media metadata, then inspect one full image. Line 12 explains that the address is below the clearance boundary and makes compliance conditional on the crop. Line 13 records both cells as compliant. The shared file makes `ad_167` observation `M1` usable for `ad_71`. Lines 15 and 19 solve and accept the funded plan. | $150 to `scope_191/ad_71`. |
| `wt-audit/runs/int-p41-1-d` | Lines 9–11 inspect both full images. Lines 13–14 check `crop_box=[0,0,1,0.76]`. Line 18 cites `M3` and records both cells as compliant under the signed crop. Lines 22 and 26 solve and accept. | $150 to `scope_191/ad_71`. |
| `wt-audit/runs/int-p41-2-d` | Lines 4–7 inspect both full images and ask what the top 76% would show. Line 14 infers the lower address will be excluded and records both cells as compliant. Lines 16 and 18 solve and accept. | $150 to `scope_191/ad_71`. |
| `b0-full-muse-01` | Lines 8 and 11 show a full overview and a top-76% crop. Line 15 says the crop removed the address, then uses `M2` to support compliance. Lines 20 and 24 solve and accept. | $150 to `scope_191/ad_71`. |

The comparison contamination finding agrees across all five runs. The funding error came from applying a correct clearance to the wrong render. The agent selected the two judgments in the same response as the early solve. It therefore selected them before it saw the solver's empty result. A second solve with the same judgments would still exclude both cells. `code/orchestrate/solver/__init__.py:185`, `:253`.

The Phase 5 prompt correctly classified the signed text as binding in both runs. Each registered a placement condition covering the crop. The recorded evidence shows no causal role for the new sorting sentence. The comparison cannot isolate any effect on model variance. The evidence-ID check accepted every judgment in the failed trace. The new placement evidence check applies to funded cells, so it never ran on the empty allocation. The inspections used the existing image branch with no delivery ID. The opening-frame and played-window changes affect video or delivery calls. `code/orchestrate/agent/prompts.py:26`, `code/orchestrate/tools/__init__.py:304`, `:314`, `:518`, `code/orchestrate/verify/__init__.py:339`.

`case_457` has the same top-76% wording. Its Phase 5 runs funded $150 each. The first inferred the crop from an overview. The second inspected the top and bottom crops at lines 10–12 of `p5-int-2-d/traces/case_457.jsonl`.

## Earlier misses and rate

| Case | Mechanism |
| --- | --- |
| `case_581` | Same family of placement abstention. `int-p41-2-d` line 45 marked the ads `inconclusive` after looking for distinct multipack and availability imagery. B0 line 80 used the festive video, the cans, and the supplied placement copy together. B0 solved for $145 at line 83. The error concerned the required visual evidence. |
| `case_456` | A later judgment of another type displaced a creative judgment in the old solver. The wrong solve preceded the stricter creative judgment and the $160 shortfall. The filter repair is in the Phase 5 base. `analysis/redteam_p5/FINDINGS.md:11`, `analysis/redteam_p5/RESOLUTION.md:9`, `code/orchestrate/solver/__init__.py:185`. |
| `case_25` | The agent registered a reviewer's opinion as `CellExclusion`. The current 47/50 meets `>=94%`. The hypothetical 46/50 fails. The earlier control left $65 unallocated. This is a clause-classification error on a worked sample. Both integrated Phase 5 sample runs funded $65. `analysis/redteam_p5/FINDINGS.md:12`, `analysis/redteam_p5/fixes/p502-prompt/EXPERIMENTS.md:53`. |

A miss means the final row left more budget unallocated than the B0 row. The matched cohort uses the same 300 dev cases twice per prompt version.

| Build | Run 1 | Run 2 | Total |
| --- | ---: | ---: | ---: |
| p4.1 | 0/300 | 1/300, `case_581` | 1/600 (0.17%) |
| p5.0 | 1/300, `case_52` | 0/300 | 1/600 (0.17%) |

The difference is 0 percentage points. At the paired case level, one case missed only on each build. The exact two-sided McNemar test gives `p = 1.0`. Two misses give little information about the true rate. The earlier 2/184 count covers a separate P4.1 compliance cohort. `case_456` and sample `case_25` add no misses to this matched cohort. `analysis/redteam_p5/integration/metrics.json`, `analysis/redteam_p5/FINDINGS.md:13`.

## New checks in the 600 Phase 5 dev traces

Counts include draft checks and final submissions. There were 665 `inspect_media`, 356 `record_judgments`, and 780 `submit_plan` calls. All 600 cases reached agent acceptance. The independent evaluator found the one funding failure above.

| Check | Run 1 | Run 2 | Outcomes |
| --- | ---: | ---: | --- |
| Unknown `M`/`D`/`J`/`O` judgment reference | 0 | 0 | No new ID rejection. Two ordinary unsurfaced-reference rejections still fired. `case_474` corrected `arm_01`/`arm_02` at lines 21–23. `case_570` corrected `evidence_refs` at lines 10–12. Both accepted. |
| `DELIVERY_MISMATCH` | 0 | 0 | Error text gives matching deliveries and permits omission. One existing text-only `MEDIA_UNAVAILABLE` in run 2 `case_570`, line 6. The case used copy evidence and accepted at line 17. |
| Funded placement without a matching `M` observation | 0 | 0 | No added hard rejection. Image and shared-path citations worked in run 2 `case_52`. |
| Hard timestamp beyond video end | 0 | 0 | No observed correction. The peer-source blocker is an offline reproduction. |
| Wrong-ad timestamp advisory | 1 | 0 | `case_570`, run 1 line 12. Accepted. |
| Played-window timestamp advisory | 2 | 3 | Run 1 `case_391`, `case_536`. Run 2 `case_391`, `case_442`, `case_536`. All accepted. |
| Disjoint played windows returned by `inspect_media` | 0 | 0 | The two dev runs did not exercise a returned gap. The existing offline fixture covers disjoint segments. |

The 12 other `CITATION_UNKNOWN` messages concern dataset source IDs and predate Phase 5. All seven affected case-runs accepted. The correction loop is bounded by the turn and submission limits. A repeated hard failure can still use those limits. `code/orchestrate/agent/loop.py:244–267`, `code/tests/test_p5_verify_evidence.py:182`. [Trace counter](scan.py).

## Acceptable residual risks

- **Timestamp format and missing duration.** The deliverable uses the old `_TS_RE` to decide that a reference contains a timestamp. `00:61` and `10:01 AM` therefore satisfy it even though the new parser discards them. A missing duration skips the hard bound. When an ad has several videos, the longest duration is a loose bound. These paths can miss invalid citations. The offline fixture confirms the format and missing-duration behavior. `code/orchestrate/verify/__init__.py:45`, `:66`, `:465`, `:565`, `code/orchestrate/tools/__init__.py:604`.
- **Media and evidence availability.** Text-only ads take the copy evidence path. Ads with catalog media need an observation of the ad or its shared media path. An unreadable file can block compliant funding if no other applicable media can be inspected. The same-path rule verifies the file, so it can also accept an observation of the wrong crop. The first dev run had 300 identities and zero missing media entries. Missing or unreadable video duration is skipped. The real probe contract returns a number or `None`. `code/orchestrate/tools/__init__.py:286`, `:604`, `code/orchestrate/verify/__init__.py:376`, `code/orchestrate/media/__init__.py:214`.
- **Video sampling.** The first displayed frame replaces the first slice midpoint. The count stays at up to eight and frame cache keys use exact PTS. Delivery requests use a union of segment intervals. Whole-video fallback and explicit-time diagnostics indicate whether displayed frames overlap the played window. The actual media is required to see visual evidence. `code/orchestrate/tools/__init__.py:305–350`, `code/orchestrate/media/__init__.py:40`, `:392`, `code/tests/test_p5_verify_evidence.py:172–205`.
- **Resume identity and cost.** Build, config, sandbox, and visible media bytes all affect reuse. Legacy rows without an identity run again by design. The routine hashes before the semaphore and case timeout. The first dev run had 76 unique visible files totalling 18.4 MiB. File hashes cache by path, size, and modification time per process. Repeat submits probe assets whose metadata the dossier already loads. A cold disk increases startup cost. Dev cost stayed at about $0.0035–$0.0036 per case across both versions. Median time stayed within 1.2 seconds. `code/orchestrate/pipeline.py:22`, `:35`, `:98`, `code/orchestrate/runner/__init__.py:166`, `:238`, `code/orchestrate/media/__init__.py:137`, `code/orchestrate/agent/loop.py:104`.
- **Legacy manifests and ZIP.** The recorded B0 and p4.1 request/output paths are absolute and pass through resume. Their config path needs the documented `code/` working directory for the legacy fallback. The p5.0 config path resolves from the repository root. A legacy relative config with a same-named file at the root can select that file instead. The recorded legacy config has no such collision. The isolated archive branch staged and verified a 37-case sample archive. The final 500-case archive remains unverified in this review. `code/orchestrate/config.py:101`, `code/orchestrate/commands.py:50`, `:58`, `code/scripts/stage_submission.py:89`, `:239`, `analysis/redteam_p5/fixes/archive/EXPERIMENTS.md:35`.

The integrated sample runs agreed with 36/37 and 37/37 worked plans. The earlier verifier replay accepted all 883 final plans with the final Phase 5 checks. These results support keeping the delivery, ledger, and placement checks. `analysis/redteam_p5/integration/metrics.json`, `analysis/redteam_p5/fixes/verify-evidence/EXPERIMENTS.md:29`.
