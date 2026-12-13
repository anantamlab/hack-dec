# Evaluation report

Mechanical checks are deterministic (independent recomputation from `dataset/`). Semantic results are model-graded and reported separately; `unverified` means not run.

## Run

- dataset: `C:\Users\arsat\OneDrive\Desktop\hack-dec\hackerrank-orchestrate-december26\dataset`
- output_csv: `C:\Users\arsat\OneDrive\Desktop\hack-dec\hackerrank-orchestrate-december26\runs\b0-full-muse-01\output.csv`
- requests: `C:\Users\arsat\OneDrive\Desktop\hack-dec\hackerrank-orchestrate-december26\dataset\marketing_requests.csv`
- run_dir: `C:\Users\arsat\OneDrive\Desktop\hack-dec\hackerrank-orchestrate-december26\runs\b0-full-muse-01`

## Summary

| Verdict | Cases | Share |
| --- | ---: | ---: |
| pass | 438 | 87.6% |
| pass_with_warnings | 61 | 12.2% |
| fail | 1 | 0.2% |
| missing | 0 | 0.0% |
Structural oracle: 44 of 500 plans below the oracle objective (warning only; text clauses can lower the true optimum).

## Checks

| Code | Kind | Cases | Meaning |
| --- | --- | ---: | --- |
| `S7_SECONDARY_NOT_PROVED` | fail | 1 | funded cell without a confirmed passing secondary (or a valid bounded-audit proof) |
| `OBJECTIVE_GAP` | warn | 44 | the structural oracle finds a legal plan with a better objective value |
| `UNALLOCATED_WITH_HEADROOM` | warn | 27 | money left while a legal passing cell has headroom (structural rules only) |
| `METRIC_UNVERIFIED` | warn | 16 | value not recomputable (e.g. net value without a unit value) |
| `CITATION_SUPERSEDED` | warn | 2 | a cited outcome/secondary row is visible but superseded by a later snapshot |

## By archetype (reporting only)

| Archetype | Cases | pass | pass_with_warnings | fail | missing |
| --- | ---: | ---: | ---: | ---: | ---: |
| ADDITIONAL_SPEND_BEFORE_CUTOFF | 34 | 34 | 0 | 0 | 0 |
| AUDITED_RATE_FLOOR | 10 | 10 | 0 | 0 | 0 |
| BESPOKE_LONG_TAIL | 41 | 29 | 11 | 1 | 0 |
| BREAKDOWN_ELIGIBLE_SPLIT | 44 | 44 | 0 | 0 | 0 |
| CONDITIONAL_FOLLOWUP_ZERO_COUNT | 20 | 20 | 0 | 0 | 0 |
| CREATIVE_CREDIT_CLAIM | 30 | 30 | 0 | 0 | 0 |
| CREATIVE_EARNS_NEXT_DOLLARS | 36 | 36 | 0 | 0 | 0 |
| GO_LIVE_COMPLETED_AB_PLUS_FOLLOWUP | 30 | 15 | 15 | 0 | 0 |
| INDIVISIBLE_BLOCK_PROJECTION | 10 | 0 | 10 | 0 | 0 |
| MIN_EVIDENCE_COMMIT_LAST | 40 | 40 | 0 | 0 | 0 |
| NET_VALUE_PRODUCT_BLOCK | 6 | 0 | 6 | 0 | 0 |
| NET_VALUE_RESERVATION_ALTERNATIVES | 10 | 0 | 10 | 0 | 0 |
| NEXT_DOLLARS_SIMPLE | 12 | 12 | 0 | 0 | 0 |
| PAST_REPORT_BENCHMARK | 38 | 38 | 0 | 0 | 0 |
| PEER_CREATIVE_IDEA | 19 | 19 | 0 | 0 | 0 |
| PLACEMENT_REVIEW_CREATIVE_REQUIREMENT | 20 | 20 | 0 | 0 | 0 |
| REVIEW_AB_REPORT | 18 | 18 | 0 | 0 | 0 |
| ROLLOUT_PLUS_COMPARISON_SPEND_EFFECT | 16 | 16 | 0 | 0 | 0 |
| ROOM_ALLOCATION_ACCOUNT_NOTE | 34 | 34 | 0 | 0 | 0 |
| SHARED_CAP_ROLLOUT | 18 | 9 | 9 | 0 | 0 |
| TEST_COST_AND_FIT | 14 | 14 | 0 | 0 | 0 |

## Runtime and reliability

- cases with a checkpoint: 500; status: {'accepted': 500}
- case failure rate: 0.0%
- runtime_s: 2287.41
- wall_total_s: 20574.31
- wall_mean_s: 41.15
- attempts_mean: 1.04
- tokens: input 47,381,564, output 2,691,375; estimated cost $2.3307

## Verdict per case

| case_id | Verdict | Failures | Warnings | Allocation match | Objective gap | Semantic |
| --- | --- | --- | --- | --- | ---: | --- |
| case_36 | pass_with_warnings | - | METRIC_UNVERIFIED x2 | - | 0.0 | unverified |
| case_37 | pass | - | - | - | 0.0 | unverified |
| case_38 | pass | - | - | - | 0.0 | unverified |
| case_41 | pass | - | - | - | 0.0 | unverified |
| case_43 | pass | - | - | - | 0.0 | unverified |
| case_44 | pass_with_warnings | - | METRIC_UNVERIFIED x2 | - | 0.0 | unverified |
| case_46 | pass | - | - | - | 0.0 | unverified |
| case_47 | pass | - | - | - | 0.0 | unverified |
| case_48 | pass | - | - | - | 0.0 | unverified |
| case_49 | pass | - | - | - | 0.0 | unverified |
| case_50 | pass | - | - | - | 0.0 | unverified |
| case_52 | pass | - | - | - | 0.0 | unverified |
| case_54 | pass_with_warnings | - | OBJECTIVE_GAP, UNALLOCATED_WITH_HEADROOM | - | 3.088612 | unverified |
| case_55 | pass | - | - | - | 0.0 | unverified |
| case_57 | pass | - | - | - | 0.0 | unverified |
| case_58 | pass | - | - | - | 0.0 | unverified |
| case_59 | pass_with_warnings | - | METRIC_UNVERIFIED x2 | - | 0.0 | unverified |
| case_60 | pass | - | - | - | 0.0 | unverified |
| case_61 | pass | - | - | - | 0.0 | unverified |
| case_62 | pass | - | - | - | 0.0 | unverified |
| case_63 | pass_with_warnings | - | OBJECTIVE_GAP, UNALLOCATED_WITH_HEADROOM | - | 4.017771 | unverified |
| case_64 | pass | - | - | - | 0.0 | unverified |
| case_65 | pass | - | - | - | 0.0 | unverified |
| case_67 | pass | - | - | - | 0.0 | unverified |
| case_68 | pass | - | - | - | 0.0 | unverified |
| case_70 | pass | - | - | - | 0.0 | unverified |
| case_71 | pass_with_warnings | - | OBJECTIVE_GAP | - | 3.937525 | unverified |
| case_72 | pass | - | - | - | 0.0 | unverified |
| case_73 | pass | - | - | - | 0.0 | unverified |
| case_74 | pass | - | - | - | 0.0 | unverified |
| case_75 | pass | - | - | - | 0.0 | unverified |
| case_76 | pass | - | - | - | 0.0 | unverified |
| case_77 | pass | - | - | - | 0.0 | unverified |
| case_78 | pass | - | - | - | 0.0 | unverified |
| case_80 | pass | - | - | - | 0.0 | unverified |
| case_81 | pass | - | - | - | 0.0 | unverified |
| case_82 | pass_with_warnings | - | OBJECTIVE_GAP, UNALLOCATED_WITH_HEADROOM | - | 1.840717 | unverified |
| case_83 | pass | - | - | - | 0.0 | unverified |
| case_85 | pass | - | - | - | 0.0 | unverified |
| case_86 | pass | - | - | - | 0.0 | unverified |
| case_87 | pass | - | - | - | 0.0 | unverified |
| case_88 | pass | - | - | - | 0.0 | unverified |
| case_89 | pass | - | - | - | 0.0 | unverified |
| case_90 | pass | - | - | - | 0.0 | unverified |
| case_91 | pass | - | - | - | 0.0 | unverified |
| case_93 | pass_with_warnings | - | OBJECTIVE_GAP | - | 5.728338 | unverified |
| case_94 | pass | - | - | - | 0.0 | unverified |
| case_99 | pass | - | - | - | 0.0 | unverified |
| case_100 | pass | - | - | - | 0.0 | unverified |
| case_101 | pass | - | - | - | 0.0 | unverified |
| case_102 | pass | - | - | - | 0.0 | unverified |
| case_103 | pass_with_warnings | - | OBJECTIVE_GAP, UNALLOCATED_WITH_HEADROOM | - | 1.673004 | unverified |
| case_106 | pass | - | - | - | 0.0 | unverified |
| case_107 | pass | - | - | - | 0.0 | unverified |
| case_109 | pass | - | - | - | 0.0 | unverified |
| case_111 | pass | - | - | - | 0.0 | unverified |
| case_112 | pass | - | - | - | 0.0 | unverified |
| case_113 | pass | - | - | - | 0.0 | unverified |
| case_114 | pass | - | - | - | 0.0 | unverified |
| case_115 | pass | - | - | - | 0.0 | unverified |
| case_116 | pass | - | - | - | 0.0 | unverified |
| case_117 | pass | - | - | - | 0.0 | unverified |
| case_118 | pass | - | - | - | 0.0 | unverified |
| case_119 | pass | - | - | - | 0.0 | unverified |
| case_121 | pass | - | - | - | 0.0 | unverified |
| case_122 | pass | - | - | - | 0.0 | unverified |
| case_123 | pass | - | - | - | 0.0 | unverified |
| case_124 | pass | - | - | - | 0.0 | unverified |
| case_126 | pass | - | - | - | 0.0 | unverified |
| case_127 | pass_with_warnings | - | OBJECTIVE_GAP | - | 1.692344 | unverified |
| case_128 | pass | - | - | - | 0.0 | unverified |
| case_129 | pass | - | - | - | 0.0 | unverified |
| case_131 | pass | - | - | - | 0.0 | unverified |
| case_132 | pass | - | - | - | 0.0 | unverified |
| case_133 | pass | - | - | - | 0.0 | unverified |
| case_134 | pass | - | - | - | 0.0 | unverified |
| case_135 | pass | - | - | - | 0.0 | unverified |
| case_138 | pass | - | - | - | 0.0 | unverified |
| case_139 | pass | - | - | - | 0.0 | unverified |
| case_140 | pass | - | - | - | 0.0 | unverified |
| case_141 | pass | - | - | - | 0.0 | unverified |
| case_142 | pass | - | - | - | 0.0 | unverified |
| case_143 | pass | - | - | - | 0.0 | unverified |
| case_145 | pass_with_warnings | - | METRIC_UNVERIFIED x2 | - | 0.0 | unverified |
| case_147 | pass | - | - | - | 0.0 | unverified |
| case_148 | pass | - | - | - | 0.0 | unverified |
| case_149 | pass | - | - | - | 0.0 | unverified |
| case_150 | pass | - | - | - | 0.0 | unverified |
| case_151 | pass | - | - | - | 0.0 | unverified |
| case_152 | pass | - | - | - | 0.0 | unverified |
| case_153 | pass | - | - | - | 0.0 | unverified |
| case_155 | pass | - | - | - | 0.0 | unverified |
| case_156 | pass | - | - | - | 0.0 | unverified |
| case_157 | pass | - | - | - | 0.0 | unverified |
| case_158 | pass_with_warnings | - | METRIC_UNVERIFIED x2 | - | 0.0 | unverified |
| case_160 | pass | - | - | - | 0.0 | unverified |
| case_161 | pass | - | - | - | 0.0 | unverified |
| case_162 | pass | - | - | - | 0.0 | unverified |
| case_164 | pass_with_warnings | - | CITATION_SUPERSEDED x2 | - | 0.0 | unverified |
| case_165 | pass | - | - | - | 0.0 | unverified |
| case_166 | pass | - | - | - | 0.0 | unverified |
| case_168 | pass | - | - | - | 0.0 | unverified |
| case_169 | pass | - | - | - | 0.0 | unverified |
| case_170 | pass | - | - | - | 0.0 | unverified |
| case_171 | pass | - | - | - | 0.0 | unverified |
| case_172 | pass | - | - | - | 0.0 | unverified |
| case_173 | pass | - | - | - | 0.0 | unverified |
| case_175 | pass | - | - | - | 0.0 | unverified |
| case_176 | pass | - | - | - | 0.0 | unverified |
| case_177 | pass | - | - | - | 0.0 | unverified |
| case_178 | pass | - | - | - | 0.0 | unverified |
| case_179 | pass | - | - | - | 0.0 | unverified |
| case_180 | pass | - | - | - | 0.0 | unverified |
| case_182 | pass | - | - | - | 0.0 | unverified |
| case_183 | pass | - | - | - | 0.0 | unverified |
| case_184 | pass | - | - | - | 0.0 | unverified |
| case_188 | pass_with_warnings | - | OBJECTIVE_GAP, UNALLOCATED_WITH_HEADROOM | - | 7.591934 | unverified |
| case_189 | pass | - | - | - | 0.0 | unverified |
| case_190 | pass | - | - | - | 0.0 | unverified |
| case_191 | pass | - | - | - | 0.0 | unverified |
| case_192 | pass | - | - | - | 0.0 | unverified |
| case_193 | pass | - | - | - | 0.0 | unverified |
| case_195 | pass | - | - | - | 0.0 | unverified |
| case_196 | pass | - | - | - | 0.0 | unverified |
| case_197 | pass_with_warnings | - | OBJECTIVE_GAP, UNALLOCATED_WITH_HEADROOM | - | 7.790106 | unverified |
| case_198 | pass | - | - | - | 0.0 | unverified |
| case_199 | pass | - | - | - | 0.0 | unverified |
| case_200 | pass | - | - | - | 0.0 | unverified |
| case_201 | pass | - | - | - | 0.0 | unverified |
| case_202 | pass | - | - | - | 0.0 | unverified |
| case_205 | pass | - | - | - | 0.0 | unverified |
| case_207 | pass_with_warnings | - | OBJECTIVE_GAP, UNALLOCATED_WITH_HEADROOM | - | 1.839738 | unverified |
| case_208 | pass | - | - | - | 0.0 | unverified |
| case_209 | pass | - | - | - | 0.0 | unverified |
| case_210 | pass | - | - | - | 0.0 | unverified |
| case_211 | pass | - | - | - | 0.0 | unverified |
| case_212 | pass | - | - | - | 0.0 | unverified |
| case_213 | pass | - | - | - | 0.0 | unverified |
| case_214 | pass | - | - | - | 0.0 | unverified |
| case_215 | pass | - | - | - | 0.0 | unverified |
| case_216 | pass | - | - | - | 0.0 | unverified |
| case_217 | pass | - | - | - | 0.0 | unverified |
| case_218 | pass | - | - | - | 0.0 | unverified |
| case_219 | pass | - | - | - | 0.0 | unverified |
| case_221 | pass_with_warnings | - | OBJECTIVE_GAP, UNALLOCATED_WITH_HEADROOM | - | 1.882845 | unverified |
| case_222 | pass | - | - | - | 0.0 | unverified |
| case_224 | pass | - | - | - | 0.0 | unverified |
| case_225 | pass | - | - | - | 0.0 | unverified |
| case_226 | pass | - | - | - | 0.0 | unverified |
| case_227 | pass | - | - | - | 0.0 | unverified |
| case_228 | pass_with_warnings | - | OBJECTIVE_GAP | - | 2.531488 | unverified |
| case_229 | pass | - | - | - | 0.0 | unverified |
| case_231 | pass | - | - | - | 0.0 | unverified |
| case_232 | pass | - | - | - | 0.0 | unverified |
| case_233 | pass | - | - | - | 0.0 | unverified |
| case_234 | pass | - | - | - | 0.0 | unverified |
| case_235 | pass | - | - | - | 0.0 | unverified |
| case_236 | pass_with_warnings | - | OBJECTIVE_GAP, UNALLOCATED_WITH_HEADROOM | - | 3.902029 | unverified |
| case_237 | pass | - | - | - | 0.0 | unverified |
| case_238 | pass | - | - | - | 0.0 | unverified |
| case_240 | pass | - | - | - | 0.0 | unverified |
| case_241 | pass_with_warnings | - | OBJECTIVE_GAP | - | 6.016546 | unverified |
| case_242 | pass | - | - | - | 0.0 | unverified |
| case_243 | pass | - | - | - | 0.0 | unverified |
| case_244 | pass | - | - | - | 0.0 | unverified |
| case_245 | pass_with_warnings | - | METRIC_UNVERIFIED x2 | - | 0.0 | unverified |
| case_246 | pass_with_warnings | - | OBJECTIVE_GAP | - | 2.905994 | unverified |
| case_247 | pass_with_warnings | - | OBJECTIVE_GAP, UNALLOCATED_WITH_HEADROOM | - | 5.931198 | unverified |
| case_249 | pass_with_warnings | - | OBJECTIVE_GAP | - | 2.190617 | unverified |
| case_250 | pass | - | - | - | 0.0 | unverified |
| case_251 | pass | - | - | - | 0.0 | unverified |
| case_253 | pass | - | - | - | 0.0 | unverified |
| case_254 | pass | - | - | - | 0.0 | unverified |
| case_255 | pass | - | - | - | 0.0 | unverified |
| case_256 | pass | - | - | - | 0.0 | unverified |
| case_257 | pass | - | - | - | 0.0 | unverified |
| case_258 | pass | - | - | - | 0.0 | unverified |
| case_260 | pass | - | - | - | 0.0 | unverified |
| case_261 | pass | - | - | - | 0.0 | unverified |
| case_263 | pass | - | - | - | 0.0 | unverified |
| case_264 | pass | - | - | - | 0.0 | unverified |
| case_265 | pass | - | - | - | 0.0 | unverified |
| case_266 | pass | - | - | - | 0.0 | unverified |
| case_267 | pass | - | - | - | 0.0 | unverified |
| case_268 | pass_with_warnings | - | OBJECTIVE_GAP | - | 5.268679 | unverified |
| case_270 | pass | - | - | - | 0.0 | unverified |
| case_272 | pass | - | - | - | 0.0 | unverified |
| case_273 | pass | - | - | - | 0.0 | unverified |
| case_274 | pass | - | - | - | 0.0 | unverified |
| case_275 | pass | - | - | - | 0.0 | unverified |
| case_276 | pass | - | - | - | 0.0 | unverified |
| case_277 | pass | - | - | - | 0.0 | unverified |
| case_281 | pass | - | - | - | 0.0 | unverified |
| case_282 | pass_with_warnings | - | METRIC_UNVERIFIED x3 | - | 0.0 | unverified |
| case_283 | pass | - | - | - | 0.0 | unverified |
| case_285 | pass | - | - | - | 0.0 | unverified |
| case_287 | pass | - | - | - | 0.0 | unverified |
| case_288 | pass | - | - | - | 0.0 | unverified |
| case_289 | pass | - | - | - | 0.0 | unverified |
| case_290 | pass | - | - | - | 0.0 | unverified |
| case_291 | pass_with_warnings | - | METRIC_UNVERIFIED x2 | - | 0.0 | unverified |
| case_293 | pass_with_warnings | - | OBJECTIVE_GAP | - | 0.095238 | unverified |
| case_294 | pass | - | - | - | 0.0 | unverified |
| case_295 | pass | - | - | - | 0.0 | unverified |
| case_296 | pass_with_warnings | - | METRIC_UNVERIFIED x2 | - | 0.0 | unverified |
| case_297 | pass | - | - | - | 0.0 | unverified |
| case_298 | pass | - | - | - | 0.0 | unverified |
| case_299 | pass | - | - | - | 0.0 | unverified |
| case_300 | pass | - | - | - | 0.0 | unverified |
| case_302 | pass | - | - | - | 0.0 | unverified |
| case_303 | pass | - | - | - | 0.0 | unverified |
| case_304 | pass | - | - | - | 0.0 | unverified |
| case_305 | pass | - | - | - | 0.0 | unverified |
| case_306 | pass | - | - | - | 0.0 | unverified |
| case_307 | pass_with_warnings | - | OBJECTIVE_GAP, UNALLOCATED_WITH_HEADROOM | - | 5.444071 | unverified |
| case_308 | pass_with_warnings | - | OBJECTIVE_GAP, UNALLOCATED_WITH_HEADROOM | - | 3.401746 | unverified |
| case_309 | pass | - | - | - | 0.0 | unverified |
| case_311 | pass | - | - | - | 0.0 | unverified |
| case_312 | pass | - | - | - | 0.0 | unverified |
| case_313 | pass | - | - | - | 0.0 | unverified |
| case_314 | pass | - | - | - | 0.0 | unverified |
| case_315 | pass | - | - | - | 0.0 | unverified |
| case_316 | pass | - | - | - | 0.0 | unverified |
| case_317 | pass | - | - | - | 0.0 | unverified |
| case_318 | pass | - | - | - | 0.0 | unverified |
| case_319 | pass | - | - | - | 0.0 | unverified |
| case_320 | pass | - | - | - | 0.0 | unverified |
| case_322 | pass | - | - | - | 0.0 | unverified |
| case_323 | pass_with_warnings | - | CITATION_SUPERSEDED x2, OBJECTIVE_GAP | - | 10.730573 | unverified |
| case_325 | pass | - | - | - | 0.0 | unverified |
| case_326 | pass | - | - | - | 0.0 | unverified |
| case_327 | pass | - | - | - | 0.0 | unverified |
| case_328 | pass | - | - | - | 0.0 | unverified |
| case_329 | pass | - | - | - | 0.0 | unverified |
| case_330 | pass | - | - | - | 0.0 | unverified |
| case_331 | pass | - | - | - | 0.0 | unverified |
| case_332 | pass_with_warnings | - | OBJECTIVE_GAP, UNALLOCATED_WITH_HEADROOM | - | 2.326984 | unverified |
| case_333 | pass_with_warnings | - | OBJECTIVE_GAP, UNALLOCATED_WITH_HEADROOM | - | 2.213532 | unverified |
| case_334 | pass | - | - | - | 0.0 | unverified |
| case_335 | pass | - | - | - | 0.0 | unverified |
| case_336 | pass | - | - | - | 0.0 | unverified |
| case_337 | pass | - | - | - | 0.0 | unverified |
| case_339 | pass | - | - | - | 0.0 | unverified |
| case_340 | pass | - | - | - | 0.0 | unverified |
| case_342 | pass | - | - | - | 0.0 | unverified |
| case_343 | pass_with_warnings | - | METRIC_UNVERIFIED x3 | - | 0.0 | unverified |
| case_346 | pass_with_warnings | - | METRIC_UNVERIFIED x3 | - | 0.0 | unverified |
| case_347 | pass | - | - | - | 0.0 | unverified |
| case_348 | pass | - | - | - | 0.0 | unverified |
| case_349 | pass | - | - | - | 0.0 | unverified |
| case_350 | pass | - | - | - | 0.0 | unverified |
| case_351 | pass | - | - | - | 0.0 | unverified |
| case_352 | pass | - | - | - | 0.0 | unverified |
| case_353 | pass | - | - | - | 0.0 | unverified |
| case_354 | pass | - | - | - | 0.0 | unverified |
| case_355 | pass | - | - | - | 0.0 | unverified |
| case_358 | pass | - | - | - | 0.0 | unverified |
| case_359 | pass | - | - | - | 0.0 | unverified |
| case_360 | pass | - | - | - | 0.0 | unverified |
| case_361 | pass | - | - | - | 0.0 | unverified |
| case_362 | pass | - | - | - | 0.0 | unverified |
| case_364 | pass | - | - | - | 0.0 | unverified |
| case_365 | pass | - | - | - | 0.0 | unverified |
| case_366 | pass | - | - | - | 0.0 | unverified |
| case_367 | pass | - | - | - | 0.0 | unverified |
| case_370 | pass | - | - | - | 0.0 | unverified |
| case_371 | pass | - | - | - | 0.0 | unverified |
| case_372 | pass | - | - | - | 0.0 | unverified |
| case_374 | pass | - | - | - | 0.0 | unverified |
| case_375 | pass_with_warnings | - | OBJECTIVE_GAP, UNALLOCATED_WITH_HEADROOM | - | 1.490515 | unverified |
| case_376 | pass | - | - | - | 0.0 | unverified |
| case_377 | pass | - | - | - | 0.0 | unverified |
| case_378 | pass | - | - | - | 0.0 | unverified |
| case_379 | pass | - | - | - | 0.0 | unverified |
| case_380 | pass | - | - | - | 0.0 | unverified |
| case_382 | pass | - | - | - | 0.0 | unverified |
| case_383 | pass | - | - | - | 0.0 | unverified |
| case_384 | pass | - | - | - | 0.0 | unverified |
| case_385 | pass | - | - | - | 0.0 | unverified |
| case_386 | pass | - | - | - | 0.0 | unverified |
| case_387 | pass | - | - | - | 0.0 | unverified |
| case_388 | pass | - | - | - | 0.0 | unverified |
| case_389 | pass | - | - | - | 0.0 | unverified |
| case_390 | pass | - | - | - | 0.0 | unverified |
| case_391 | pass_with_warnings | - | OBJECTIVE_GAP | - | 6.746175 | unverified |
| case_392 | pass_with_warnings | - | OBJECTIVE_GAP, UNALLOCATED_WITH_HEADROOM | - | 1.843723 | unverified |
| case_393 | pass | - | - | - | 0.0 | unverified |
| case_394 | pass | - | - | - | 0.0 | unverified |
| case_395 | pass | - | - | - | 0.0 | unverified |
| case_396 | pass | - | - | - | 0.0 | unverified |
| case_397 | pass_with_warnings | - | OBJECTIVE_GAP | - | 5.256242 | unverified |
| case_398 | pass | - | - | - | 0.0 | unverified |
| case_399 | pass | - | - | - | 0.0 | unverified |
| case_400 | pass | - | - | - | 0.0 | unverified |
| case_401 | pass | - | - | - | 0.0 | unverified |
| case_402 | pass | - | - | - | 0.0 | unverified |
| case_404 | pass | - | - | - | 0.0 | unverified |
| case_406 | pass | - | - | - | 0.0 | unverified |
| case_407 | pass | - | - | - | 0.0 | unverified |
| case_408 | pass | - | - | - | 0.0 | unverified |
| case_409 | pass_with_warnings | - | OBJECTIVE_GAP | - | 2.262739 | unverified |
| case_411 | pass | - | - | - | 0.0 | unverified |
| case_412 | pass | - | - | - | 0.0 | unverified |
| case_413 | pass | - | - | - | 0.0 | unverified |
| case_414 | pass | - | - | - | 0.0 | unverified |
| case_415 | pass | - | - | - | 0.0 | unverified |
| case_416 | pass_with_warnings | - | OBJECTIVE_GAP, UNALLOCATED_WITH_HEADROOM | - | 3.151609 | unverified |
| case_417 | pass | - | - | - | 0.0 | unverified |
| case_418 | pass | - | - | - | 0.0 | unverified |
| case_419 | pass | - | - | - | 0.0 | unverified |
| case_421 | pass | - | - | - | 0.0 | unverified |
| case_422 | pass | - | - | - | 0.0 | unverified |
| case_423 | pass | - | - | - | 0.0 | unverified |
| case_424 | pass | - | - | - | 0.0 | unverified |
| case_425 | pass | - | - | - | 0.0 | unverified |
| case_426 | pass | - | - | - | 0.0 | unverified |
| case_427 | pass | - | - | - | 0.0 | unverified |
| case_429 | pass | - | - | - | 0.0 | unverified |
| case_430 | pass | - | - | - | 0.0 | unverified |
| case_431 | pass | - | - | - | 0.0 | unverified |
| case_432 | pass | - | - | - | 0.0 | unverified |
| case_433 | pass | - | - | - | 0.0 | unverified |
| case_434 | pass | - | - | - | 0.0 | unverified |
| case_435 | pass | - | - | - | 0.0 | unverified |
| case_436 | pass | - | - | - | 0.0 | unverified |
| case_437 | pass | - | - | - | 0.0 | unverified |
| case_438 | pass | - | - | - | 0.0 | unverified |
| case_440 | pass_with_warnings | - | OBJECTIVE_GAP, UNALLOCATED_WITH_HEADROOM | - | 4.491366 | unverified |
| case_441 | pass | - | - | - | 0.0 | unverified |
| case_442 | pass_with_warnings | - | OBJECTIVE_GAP, UNALLOCATED_WITH_HEADROOM | - | 4.380952 | unverified |
| case_443 | pass | - | - | - | 0.0 | unverified |
| case_444 | pass | - | - | - | 0.0 | unverified |
| case_446 | pass | - | - | - | 0.0 | unverified |
| case_447 | pass | - | - | - | 0.0 | unverified |
| case_448 | pass | - | - | - | 0.0 | unverified |
| case_449 | pass | - | - | - | 0.0 | unverified |
| case_450 | pass | - | - | - | 0.0 | unverified |
| case_451 | pass | - | - | - | 0.0 | unverified |
| case_452 | pass | - | - | - | 0.0 | unverified |
| case_453 | pass | - | - | - | 0.0 | unverified |
| case_454 | pass | - | - | - | 0.0 | unverified |
| case_455 | pass_with_warnings | - | OBJECTIVE_GAP | - | 5.657709 | unverified |
| case_456 | pass_with_warnings | - | OBJECTIVE_GAP | - | 4.952027 | unverified |
| case_457 | pass | - | - | - | 0.0 | unverified |
| case_458 | pass | - | - | - | 0.0 | unverified |
| case_459 | pass | - | - | - | 0.0 | unverified |
| case_460 | pass | - | - | - | 0.0 | unverified |
| case_461 | pass | - | - | - | 0.0 | unverified |
| case_462 | pass | - | - | - | 0.0 | unverified |
| case_463 | pass | - | - | - | 0.0 | unverified |
| case_464 | pass | - | - | - | 0.0 | unverified |
| case_465 | pass | - | - | - | 0.0 | unverified |
| case_466 | pass | - | - | - | 0.0 | unverified |
| case_467 | pass | - | - | - | 0.0 | unverified |
| case_468 | pass | - | - | - | 0.0 | unverified |
| case_469 | pass | - | - | - | 0.0 | unverified |
| case_470 | pass_with_warnings | - | METRIC_UNVERIFIED x3 | - | 0.0 | unverified |
| case_471 | pass | - | - | - | 0.0 | unverified |
| case_472 | pass | - | - | - | 0.0 | unverified |
| case_473 | pass | - | - | - | 0.0 | unverified |
| case_474 | pass | - | - | - | 0.0 | unverified |
| case_477 | pass_with_warnings | - | OBJECTIVE_GAP, UNALLOCATED_WITH_HEADROOM | - | 5.390836 | unverified |
| case_479 | pass | - | - | - | 0.0 | unverified |
| case_480 | pass | - | - | - | 0.0 | unverified |
| case_481 | pass | - | - | - | 0.0 | unverified |
| case_482 | pass | - | - | - | 0.0 | unverified |
| case_483 | pass | - | - | - | 0.0 | unverified |
| case_484 | pass | - | - | - | 0.0 | unverified |
| case_485 | pass | - | - | - | 0.0 | unverified |
| case_486 | pass | - | - | - | 0.0 | unverified |
| case_487 | pass | - | - | - | 0.0 | unverified |
| case_488 | pass | - | - | - | 0.0 | unverified |
| case_490 | pass | - | - | - | 0.0 | unverified |
| case_491 | pass | - | - | - | 0.0 | unverified |
| case_492 | pass | - | - | - | 0.0 | unverified |
| case_494 | pass | - | - | - | 0.0 | unverified |
| case_495 | pass | - | - | - | 0.0 | unverified |
| case_497 | pass | - | - | - | 0.0 | unverified |
| case_498 | pass | - | - | - | 0.0 | unverified |
| case_499 | pass | - | - | - | 0.0 | unverified |
| case_500 | pass | - | - | - | 0.0 | unverified |
| case_501 | pass | - | - | - | 0.0 | unverified |
| case_502 | pass | - | - | - | 0.0 | unverified |
| case_503 | pass | - | - | - | 0.0 | unverified |
| case_505 | pass | - | - | - | 0.0 | unverified |
| case_507 | pass | - | - | - | 0.0 | unverified |
| case_510 | pass | - | - | - | 0.0 | unverified |
| case_512 | pass | - | - | - | 0.0 | unverified |
| case_513 | pass_with_warnings | - | OBJECTIVE_GAP, UNALLOCATED_WITH_HEADROOM | - | 25.309749 | unverified |
| case_514 | pass | - | - | - | 0.0 | unverified |
| case_515 | pass | - | - | - | 0.0 | unverified |
| case_516 | pass | - | - | - | 0.0 | unverified |
| case_517 | pass | - | - | - | 0.0 | unverified |
| case_518 | pass_with_warnings | - | METRIC_UNVERIFIED x3 | - | 0.0 | unverified |
| case_519 | pass | - | - | - | 0.0 | unverified |
| case_520 | pass_with_warnings | - | OBJECTIVE_GAP, UNALLOCATED_WITH_HEADROOM | - | 2.85591 | unverified |
| case_521 | pass | - | - | - | 0.0 | unverified |
| case_522 | pass | - | - | - | 0.0 | unverified |
| case_523 | pass_with_warnings | - | OBJECTIVE_GAP, UNALLOCATED_WITH_HEADROOM | - | 5.326344 | unverified |
| case_525 | pass | - | - | - | 0.0 | unverified |
| case_526 | pass | - | - | - | 0.0 | unverified |
| case_528 | pass | - | - | - | 0.0 | unverified |
| case_529 | pass | - | - | - | 0.0 | unverified |
| case_531 | pass | - | - | - | 0.0 | unverified |
| case_532 | pass_with_warnings | - | METRIC_UNVERIFIED x2 | - | 0.0 | unverified |
| case_533 | pass | - | - | - | 0.0 | unverified |
| case_534 | pass | - | - | - | 0.0 | unverified |
| case_535 | pass | - | - | - | 0.0 | unverified |
| case_536 | pass_with_warnings | - | OBJECTIVE_GAP | - | 4.638321 | unverified |
| case_537 | pass | - | - | - | 0.0 | unverified |
| case_538 | pass | - | - | - | 0.0 | unverified |
| case_539 | pass | - | - | - | 0.0 | unverified |
| case_541 | pass | - | - | - | 0.0 | unverified |
| case_542 | pass | - | - | - | 0.0 | unverified |
| case_543 | pass | - | - | - | 0.0 | unverified |
| case_544 | pass | - | - | - | 0.0 | unverified |
| case_545 | pass | - | - | - | 0.0 | unverified |
| case_546 | pass | - | - | - | 0.0 | unverified |
| case_547 | pass | - | - | - | 0.0 | unverified |
| case_548 | pass | - | - | - | 0.0 | unverified |
| case_550 | pass | - | - | - | 0.0 | unverified |
| case_551 | pass | - | - | - | 0.0 | unverified |
| case_552 | pass | - | - | - | 0.0 | unverified |
| case_553 | pass | - | - | - | 0.0 | unverified |
| case_554 | pass | - | - | - | 0.0 | unverified |
| case_555 | pass | - | - | - | 0.0 | unverified |
| case_556 | pass | - | - | - | 0.0 | unverified |
| case_557 | pass | - | - | - | 0.0 | unverified |
| case_559 | pass | - | - | - | 0.0 | unverified |
| case_561 | pass | - | - | - | 0.0 | unverified |
| case_562 | pass | - | - | - | 0.0 | unverified |
| case_565 | pass | - | - | - | 0.0 | unverified |
| case_567 | pass | - | - | - | 0.0 | unverified |
| case_568 | pass | - | - | - | 0.0 | unverified |
| case_569 | pass_with_warnings | - | METRIC_UNVERIFIED x2 | - | 0.0 | unverified |
| case_570 | pass | - | - | - | 0.0 | unverified |
| case_571 | pass | - | - | - | 0.0 | unverified |
| case_572 | pass | - | - | - | 0.0 | unverified |
| case_573 | pass | - | - | - | 0.0 | unverified |
| case_574 | pass | - | - | - | 0.0 | unverified |
| case_575 | pass | - | - | - | 0.0 | unverified |
| case_576 | pass | - | - | - | 0.0 | unverified |
| case_577 | pass | - | - | - | 0.0 | unverified |
| case_578 | pass | - | - | - | 0.0 | unverified |
| case_579 | pass | - | - | - | 0.0 | unverified |
| case_580 | pass | - | - | - | 0.0 | unverified |
| case_581 | pass | - | - | - | 0.0 | unverified |
| case_582 | pass | - | - | - | 0.0 | unverified |
| case_584 | pass | - | - | - | 0.0 | unverified |
| case_585 | pass | - | - | - | 0.0 | unverified |
| case_586 | pass_with_warnings | - | OBJECTIVE_GAP, UNALLOCATED_WITH_HEADROOM | - | 7.229551 | unverified |
| case_587 | pass | - | - | - | 0.0 | unverified |
| case_588 | pass_with_warnings | - | OBJECTIVE_GAP | - | 5.789941 | unverified |
| case_589 | pass | - | - | - | 0.0 | unverified |
| case_590 | pass | - | - | - | 0.0 | unverified |
| case_591 | pass | - | - | - | 0.0 | unverified |
| case_592 | pass | - | - | - | 0.0 | unverified |
| case_593 | pass | - | - | - | 0.0 | unverified |
| case_595 | pass | - | - | - | 0.0 | unverified |
| case_596 | pass | - | - | - | 0.0 | unverified |
| case_597 | pass | - | - | - | 0.0 | unverified |
| case_598 | pass | - | - | - | 0.0 | unverified |
| case_599 | pass | - | - | - | 0.0 | unverified |
| case_600 | pass | - | - | - | 0.0 | unverified |
| case_601 | pass | - | - | - | 0.0 | unverified |
| case_602 | pass | - | - | - | 0.0 | unverified |
| case_603 | pass | - | - | - | 0.0 | unverified |
| case_604 | pass | - | - | - | 0.0 | unverified |
| case_605 | pass | - | - | - | 0.0 | unverified |
| case_606 | pass | - | - | - | 0.0 | unverified |
| case_607 | pass | - | - | - | 0.0 | unverified |
| case_608 | pass | - | - | - | 0.0 | unverified |
| case_609 | pass | - | - | - | 0.0 | unverified |
| case_610 | pass | - | - | - | 0.0 | unverified |
| case_611 | pass | - | - | - | 0.0 | unverified |
| case_612 | pass | - | - | - | 0.0 | unverified |
| case_613 | pass | - | - | - | 0.0 | unverified |
| case_614 | pass_with_warnings | - | OBJECTIVE_GAP, UNALLOCATED_WITH_HEADROOM | - | 3.55214 | unverified |
| case_617 | pass | - | - | - | 0.0 | unverified |
| case_618 | pass | - | - | - | 0.0 | unverified |
| case_619 | pass | - | - | - | 0.0 | unverified |
| case_620 | pass | - | - | - | 0.0 | unverified |
| case_621 | pass | - | - | - | 0.0 | unverified |
| case_622 | pass | - | - | - | 0.0 | unverified |
| case_624 | pass | - | - | - | 0.0 | unverified |
| case_625 | pass_with_warnings | - | OBJECTIVE_GAP, UNALLOCATED_WITH_HEADROOM | - | 4.305076 | unverified |
| case_626 | pass_with_warnings | - | METRIC_UNVERIFIED x3 | - | 0.0 | unverified |
| case_627 | pass | - | - | - | 0.0 | unverified |
| case_628 | pass | - | - | - | 0.0 | unverified |
| case_629 | pass | - | - | - | 0.0 | unverified |
| case_631 | pass | - | - | - | 0.0 | unverified |
| case_632 | pass | - | - | - | 0.0 | unverified |
| case_634 | pass | - | - | - | 0.0 | unverified |
| case_635 | pass | - | - | - | 0.0 | unverified |
| case_638 | pass | - | - | - | 0.0 | unverified |
| case_639 | pass_with_warnings | - | OBJECTIVE_GAP, UNALLOCATED_WITH_HEADROOM | - | 35.028542 | unverified |
| case_640 | pass | - | - | - | 0.0 | unverified |
| case_641 | pass | - | - | - | 0.0 | unverified |
| case_642 | fail | S7_SECONDARY_NOT_PROVED | - | - | -17.391304 | unverified |
| case_643 | pass | - | - | - | 0.0 | unverified |

## Failure details

### case_642

- `S7_SECONDARY_NOT_PROVED` allocations[scope_1462\|ad_191]: secondary pending, meets_limit=None
