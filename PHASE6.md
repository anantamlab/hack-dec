# Phase 6 freeze and execution handover

Frozen on 2026-12-13 in the private repository `anantamlab/hack-dec`. This record supersedes the earlier freeze status in the development README. The final scored execution is pending.

| Item | Frozen value |
| --- | --- |
| Production commit on main at freeze | `c88f1de24b59246b506fb41172e2db312034fc33` |
| [Immutable release](https://github.com/anantamlab/hack-dec/releases/tag/final-p5.0-harness-v2.1) | `final-p5.0-harness-v2.1`, annotated tag `b81b4c52f010d34e4e78df17cdf297e024cd773c` |
| Runner build / effective config | `e6b8f52a228ea11d` / `6e2807c80aa69b22` |
| Production | Muse Ember 1.1 (`muse-ember-1.1`), OpenAI-compatible `https://api.meta.ai/v1`, `MUSE_API_KEY`, medium reasoning, 16,000 output tokens, 180 s timeout |
| Agent | p5.0, 14 turns, 2 corrections, 1,200 s, 600,000 tokens, estimated USD 0.50 cap and 24 images per case. ScaleDown off. Seed 0. |
| Verification | harness-v2.1 with an independent supplementary claim check. No semantic model calls. |
| Runtime | Python 3.11.15. All 23 runtime pins matched the execution environment. |

[Manifest](phase6-manifest.json) records Git trees, component commits, full SHA-256 hashes, settings, dependency versions and artifact identities. The runner hashes the orchestrate package with LF normalization. The behavior hash includes the prompt version and excludes paths and concurrency. Both displayed IDs use the first 16 hex digits. File hashes use Git bytes. The local checkout has 35 dataset text files with CRLF instead of LF. The manifest identifies those files and gives alternate hashes for the selected inputs. Keep the existing inputs intact.

Freeze the entire tagged tree, including architecture, tools, solver, verifier, prompts, schemas, dependency locks, output contracts and evaluator. Only freeze documentation follows the tag on main. The code and dataset trees must stay identical. Do not move the tag. The private remote is `anantamlab`. The `origin` remote is the public starter repository.

PRs 1–30 were merged. No open fork PR remained at freeze. PR 30's head `db68e5896d29ca937da55e1353330c8e94433a45` has the same tree as the freeze. Reused hosted [Tests](https://github.com/anantamlab/hack-dec/actions/runs/49105306937) and [Architecture checks](https://github.com/anantamlab/hack-dec/actions/runs/49105306962). The existing local integration record reports 901 passing tests (`log.txt`, Phase 5.7). No local CI, test rerun, experiment or scored call was needed for this freeze.

## Evidence and limits

Keep the historical analysis, investigations, development transcript, all sessions, checkpoints and raw traces unchanged. The private backup `$HOME/.hack-dec/phase6/pre-freeze.zip` contains the original log, AGENTS.md, B0 CSV and the local runs. All 6,745 entries matched the sources. Other worktrees, coding-session exports and the external sealed folder stay in place. Keep these files private. Continue the log in the private submission copy `$HOME/.hack-dec/phase6/log.txt`. It starts with the exact tracked log. This avoids committing new transcript data. Log each user turn and session per AGENTS.md, including failed attempts, decisions, redactions and omissions.

**Holdout disclosure.** Read [the exposure record](analysis/HOLDOUT_EXPOSURE.md). All 500 inputs informed design. B0 ran and was scored on all 500 before the 300/200 split. After the split, reviewers labeled 69 B0 holdout rows. The oracle used all 500 requests and B0 rows. Reports exposed aggregates, IDs and three case details. A test fixture contained a holdout row until Phase 5.5. Sealed validation informed the case_642 evaluator correction. Two evaluator rules handle holdout-only wording. Two agent changes addressed holdout-only defect classes involving quoted test totals and clearances. The dashboard rule also affects one holdout request. No post-B0 agent build had run on holdout by freeze. No post-split case-level holdout result selected a tuning or stopping decision. Report the split as development overfitting evidence with known exposure and possible optimism. Never claim an unseen or independent test of new request families.

The final integrated build has no full live measurement. Sampling and placement judgment vary. Timestamp advice can miss a wrong-ad citation. Mixed signed funnel and dashboard groups can differ across checks. Rounded calculator inputs may shift forecasts by 0.01. Only `proved_optimal=true` establishes optimality. The oracle checks optimization within known wording. It cannot establish general legality. Prose, media, some value metrics, forecast formulas and test/edit correspondence can remain unverified. Prices are placeholders. Pattern redaction requires human review. See [limitations](code/README.md#known-limitations) and [prior evidence](analysis/redteam_p5/dashboard_rows/EXPERIMENTS.md).

## Instructions for Opus 5.5 High Fast

You supervise execution, verification and submission preparation. Muse Ember 1.1 makes every production decision. Do not change code, prompts, settings, model, dependencies, tools, evaluator, input data or output decisions. No AutoResearch, probes, ablations, tuning, local CI, extra samples, score shopping or reruns for quality. Never create missing evidence or replace a row. Do not upload or submit without explicit authorization.

### Official requirements

Use [the statement](problem_statement.md), [field guide](dataset/output_json.md), [submission rules](SUBMISSION.md) and [trace instructions](agent_trace_instructions.md). Verify the selected December 2026 HackerRank Orchestrate page or live Orchestrate MCP context for current slots, limits, deadlines with time zones and interview instructions. A live December URL and deadline were unavailable at freeze. Do not assume dates. Preserve time for packaging, review and the AI interview after submission.

For 30 campaigns, use only eligible ads, placements, brief and evidence available by `as_of`. Check the primary metric, secondary limit, creative evidence, comparisons and citations. Account for rollout spending plus unallocated budget. Assess proposed test arms, fees, remaining funds, delivery and reporting deadlines separately. Evaluate retrieval, reasoning and decisions for every request. Produce exactly three uploads.

1. `output.csv` at repository root, with the eight columns of `dataset/output.csv` in order. One row per scored ID, 500 total. Each JSON cell is an array of objects, possibly empty.
2. `code.zip` with runnable code directly at root, tools, prompts, evaluator, config templates, pins, setup and reproduction README, scored traces and reports under `evaluation/`. Exclude credentials, dataset copies, installs, caches, unrelated files, other submissions and nested archives.
3. `chat_transcript.zip` with only `log.txt` and `agent-trace.zip` at root. The inner ZIP contains coding sessions. Scored traces belong in the code archive.

### Preflight and execution

Use Windows PowerShell in this private checkout on clean main. Run each block separately. Stop on unexpected errors. Confirm the official budget, time available, quota and absence of other model traffic first. Preserve the B0 copy. Check for earlier final attempts before starting. A completed run must never be started twice.

```powershell
$ErrorActionPreference = 'Stop'
$tag = 'final-p5.0-harness-v2.1'
$private = Join-Path $HOME '.hack-dec/phase6'
$run = 'final-p50-01'
if ((git rev-parse "$tag^{commit}") -ne 'c88f1de24b59246b506fb41172e2db312034fc33') { throw 'Tag mismatch' }
if ((git branch --show-current) -ne 'main' -or (git status --porcelain)) { throw 'Check main' }
git diff --exit-code --quiet $tag HEAD -- . ':(exclude)PHASE6.md' ':(exclude)phase6-manifest.json' ':(exclude)log.txt'
if ($LASTEXITCODE) { throw 'Source drift' }
if (Test-Path code/config.toml) { throw 'Unexpected override' }
if (Test-Path "runs/$run") { throw 'Inspect existing run for recovery' }
if ((Get-FileHash output.csv).Hash -ne 'e69edccae782ce92289df420737ca7e0c571656dbf5f8ea8922d3ba4b778660d') { throw 'Identify and preserve existing output first' }
Copy-Item output.csv "$private/b0-output.csv" -ErrorAction Stop
$env:ORCH_ENV_FILE = Join-Path $HOME '.hack-dec/secrets.env'
Remove-Item Env:AUDIT_SEALED_DIR,Env:ORCH_CONFIG -ErrorAction SilentlyContinue
Set-Location code
$py = (Resolve-Path .venv/Scripts/python.exe).Path
$r = "../runs/$run"
@'
import json, os, hashlib, importlib.metadata as md, sys
from pathlib import Path
from orchestrate.config import load_settings
from orchestrate.pipeline import build_digest, config_digest
m=json.loads(Path('../phase6-manifest.json').read_bytes())
s=load_settings('configs/muse-ember.toml')
assert sys.version.split()[0]==m['python'] and os.getenv('MUSE_API_KEY') and not os.getenv('AUDIT_SEALED_DIR')
assert s.model_dump(mode='json')==m['settings'] and build_digest()==m['build_digest'] and config_digest(s)==m['config_digest']
assert all(md.version(k)==v for k,v in m['pins']['requirements.txt'].items())
for f,h in m['sha256'].items():
    if f=='log.txt': continue  # The submission log includes later review entries.
    assert hashlib.sha256((Path('..')/f).read_bytes()).hexdigest() in (h,m['local_CRLF_sha256'].get(f)),f
'@ | & $py -B -
if ($LASTEXITCODE) { throw 'Preflight failed' }
```

Run only after preflight. Keep the PowerShell session in `code/`. Use 10 workers if the current quota allows. Both 300-case p5f development runs used 10. Their p95 was 53–54 seconds per case. B0 used 12 with no observed Muse 429, 1,716 s in its initial session and two resumes. The adapter limits calls in flight to 12. No assured provider RPM or TPM was established. Use 8 or fewer before starting if shared or constrained. Do not probe. Historical development estimates of 4.7 calls and USD 0.0035 per case imply about 2,350 calls and USD 1.75 for 500. These are planning estimates only.

```powershell
& $py main.py --config configs/muse-ember.toml run --requests ../dataset/marketing_requests.csv --run-id $run --output ../output.csv --concurrency 10
$runExit = $LASTEXITCODE
```

### Recovery

Check `invocation.json` and `run.json` in `$r`. Require all requests, no case filter, no partial output and the recorded build, config, model, prompt and chosen concurrency. The manifest may record the documentation merge SHA. Verify its production trees. Watch case files and errors without reading holdout decisions for feedback. Exit 0 requires fresh complete output. Exit 2 means a contract issue. Stop and document it. Exit 3 means unaccepted cases. A prior root CSV can still be B0.

For transient provider failure, allow the built-in adapter retries and 20/45/90 s backoffs. Wait for quota recovery. Confirm the old process has stopped. Preserve the entire run directory privately before recovery. Check usage first if interrupted. A hard kill can lose in-memory calls. Never edit manifests or checkpoints. Resume reads the original invocation and concurrency. It reuses accepted cases only when build, config, evidence, media and file identities match.

```powershell
& $py main.py resume --run-id $run
$runExit = $LASTEXITCODE
```

Stop on identity drift, persistent contract failures or missing usage. If recovery cannot preserve accounting, retain the failed attempt. Use a new ID only for an invalid or incomplete execution when authorized and within budget. Never mix runs or retry valid decisions after seeing scores.

### Final evaluation and independent reconciliation

Require exit 0, `run.json` status `complete`, 500 accepted checkpoints and equal SHA-256 for root and run CSV before opening sealed annotations. Preserve the output hash. Do not use `--semantic` or partial CSV. The following commands produce both required reports in the run directory. The standalone `report` command would overwrite a tracked placeholder. Do not use it.

```powershell
if ($runExit -ne 0 -or (Get-FileHash ../output.csv).Hash -ne (Get-FileHash "$r/output.csv").Hash) { throw 'Incomplete or stale output' }
if ((Get-Content "$r/run.json" -Raw | ConvertFrom-Json).status -ne 'complete') { throw 'Incomplete run' }
$cases = @(Get-ChildItem "$r/cases" -Filter '*.json')
if ($cases.Count -ne 500 -or @($cases | Where-Object { (Get-Content $_.FullName -Raw -Encoding UTF8 | ConvertFrom-Json).status -ne 'accepted' }).Count) { throw 'Check checkpoints' }
& $py -m orchestrate.llm.usage $r
if ($LASTEXITCODE) { throw 'Usage mismatch' }
$env:AUDIT_SEALED_DIR = Join-Path $HOME '.hack-dec/sealed/audit_b0_holdout'
if (!(Test-Path "$env:AUDIT_SEALED_DIR/annotations.holdout.json")) { throw 'Sealed annotations missing' }
try {
  & $py main.py --config configs/muse-ember.toml evaluate --run-id $run --requests ../dataset/marketing_requests.csv --output-csv ../output.csv --harness-version 2.1
  $evalExit = $LASTEXITCODE
} finally { Remove-Item Env:AUDIT_SEALED_DIR }
if ($evalExit -notin 0,1 -or !(Test-Path "$r/evaluation.json")) { throw 'Evaluator failure' }
& $py -m evaluation.supplementary --requests ../dataset/marketing_requests.csv --output-csv ../output.csv --run-dir $r --json "$r/supplementary.json" --append-report "$r/evaluation.md"
if ($LASTEXITCODE) { throw 'Supplementary check failed' }
```

Check that exit 1 reflects actual failed or missing verdicts, never an exception or stale report. Preserve all verdicts. Append the supplementary section exactly once to a fresh harness report. It has its own statuses. A zero process exit does not mean every claim is correct. Keep the sealed file external. Explain the oracle coverage difference without it. Report separate 300/200 and overall results using the frozen split. Include the exposure disclosure above.

Run the following independent read-only audit from `code/`. It uses only the standard library. Investigate every failed assertion. Never change a CSV, trace, claim or usage record to clear a check.

```powershell
@'
import csv, json, math, sys, collections
from pathlib import Path
D=Path('../dataset')
R=Path(sys.argv[1])
def rows(f):
    with f.open(encoding='utf-8-sig',newline='') as a:
        return list(csv.DictReader(a))
def read(f): return json.loads((R/f).read_bytes())
def lines(f): return [json.loads(x) for x in (R/f).read_bytes().splitlines() if x.strip()]
ids=[x['case_id'] for x in rows(D/'marketing_requests.csv')]
out=rows(R/'output.csv')
assert len(ids)==len(set(ids))==500 and [x['case_id'] for x in out]==ids
assert (R/'output.csv').read_bytes()==Path('../output.csv').read_bytes()
assert list(out[0])==next(csv.reader((D/'output.csv').read_text(encoding='utf-8-sig').splitlines()))
m=read('run.json')
assert m['case_ids']==ids and m['status']=='complete' and not m['partial']
assert (m['model'],m['prompt_version'],m['config_digest'],m['build_digest'])==('muse-ember-1.1','p5.0','6e2807c80aa69b22','e6b8f52a228ea11d')
for folder,ext in [('cases','json'),('traces','jsonl')]:
    assert {p.stem for p in (R/folder).glob('*.'+ext)}==set(ids)
v,s=read('evaluation.json'),read('supplementary.json')
for a in (v,s):
    assert collections.Counter(x['case_id'] for x in a)==collections.Counter(ids)
    print(collections.Counter(x['verdict'] for x in a))
    report=(R/'evaluation.md').read_text(encoding='utf-8')
    for x in a: assert ('| '+x['case_id']+' | '+x['verdict']+' |') in report
u=read('usage.json')
by=collections.defaultdict(list)
for a in lines('usage_records.jsonl'):
    assert a['purpose']=='agent' and a['model']==m['model']
    by[a['case_id']].append(a)
assert set(by)==set(u['per_case'])==set(ids)
fields='input_tokens cached_input_tokens output_tokens reasoning_tokens image_tokens cost_usd'.split()
def totals(records,b):
    assert b['calls']==len(records)
    assert b['errors']==sum(bool(a['error']) for a in records)
    assert b['cached_calls']==sum(bool(a['cached']) for a in records)
    for k in fields:
        val=sum(a['usage'].get(k,0) for a in records if not a['cached'] and not a['error'])
        assert math.isclose(val,b[k],abs_tol=1e-6),k
for row in out:
    i=row['case_id']
    a=read('cases/'+i+'.json')
    assert a['case_id']==i and a['status']=='accepted' and a['row']==row,i
    assert a['identity']['build']==m['build_digest'] and a['identity']['config']==m['config_digest']
    for k,x in row.items():
        if k.endswith('_json'):
            y=json.loads(x)
            assert isinstance(y,list) and all(isinstance(o,dict) for o in y)
    t=lines('traces/'+i+'.jsonl')
    assert t[-1].get('event')=='case_end' and t[-1]['status']=='accepted' and t[-1]['attempt']==a['attempts'],i
    assert any(e.get('kind')=='start' and e['case_id']==i and e['attempt']==a['attempts'] and e['sandbox_digest']==a['sandbox_digest'] for e in t),i
    calls=[e for e in t if (e.get('kind') or e.get('event')) in ('assistant','llm_error','llm_capability')]
    assert len(calls)==len(by[i])>0,i
    totals(by[i],u['per_case'][i])
allcalls=sum(by.values(),[])
assert len(u['per_model'])==1
totals(allcalls,u['overall'])
totals(allcalls,next(iter(u['per_model'].values())))
split=json.loads(Path('../analysis/audit_b0/split.json').read_bytes())
assert len(split['dev'])==300 and len(split['holdout'])==200 and set(split['dev'])|set(split['holdout'])==set(ids)
for label in ('dev','holdout'):
    print(label,[collections.Counter(x['verdict'] for x in a if x['case_id'] in split[label]) for a in (v,s)])
print('case_323',[x['verdict'] for a in (v,s) for x in a if x['case_id']=='case_323'])
print('claims',collections.Counter(c['status'] for x in s for c in x['claims']))
print('usage',u['overall'])
'@ | & $py -B - $r
if ($LASTEXITCODE) { throw 'Reconciliation failed' }
```

Cross-check every case's reasons, supporting trace step numbers and retrieval evidence against its actual trace. Review all failures, warnings, incorrect and unverified claims. Report exceptions separately. Confirm each harness row and supplementary row appears once. Reject missing, duplicated or unrelated evidence. Confirm `case_323` at 2026-01-29 uses delivery_1061 signed `outcome-report_2200` (13 on Jan 28). The earlier signed 23 and dashboard `outcome-report_5211` (27) are superseded. Check metric math, citations, trace and both verdicts. Never require the dashboard value. Report any discrepancy without a retry.

Compare `usage_report.md` with the ledger and reconciled trace totals, including all attempts, errors and cached calls. Check provider, model, calls, input, cached input, output, reasoning and image counts. Total tokens equal input plus output. Divide total tokens and estimated USD by 500 for means. Avoid double counting subcategories. Use recorded costs. The adapter uses provider cost when supplied, otherwise USD 0.10/0.01/0.50 per million uncached input/cached input/output. Identify estimates and any unaccounted calls. Never present an estimate as an invoice.

### Package and verify

From `code/`, use fresh staging paths. Preserve earlier archives before starting. The staged report must be the run report with its appended section. The staging tool copies the run reports, scored traces and run, usage and evaluation JSON. Retain supplementary JSON and the raw usage ledger privately.

```powershell
& $py scripts/stage_submission.py --run-id $run
if ($LASTEXITCODE) { throw 'Staging failed' }
& $py scripts/stage_submission.py --verify ../code.zip
if ($LASTEXITCODE) { throw 'Code archive failed' }
```

Export all relevant coding sessions, including Claude Code, Codex/T3, worktrees, delegates, freeze and execution, under `$private/agent-trace/<tool>/<session>/`. Export only this challenge. Preserve structured calls and outputs. Exclude credentials, unrelated history, settings, auth files and sealed annotations. Log unavailable exports, substitutions, omissions and redaction counts. Review text, paths, attachments and binaries privately. Run the redactor on copies, then update the private log and repeat into a new empty stage if the log changed. Never package originals.

```powershell
$stage = Join-Path $private 'review-final'
& $py scripts/redact_transcript.py --out $stage "$private/log.txt" "$private/agent-trace"
if ($LASTEXITCODE) { throw 'Redaction failed' }
```

After manual review, run the following block. Compare the final archive contents to the approved staging files. Never bypass a scan failure. Preserve the originals and escalate any conflict.

```powershell
$root = (Resolve-Path ..).Path
Push-Location $stage
try {
  & $py -m zipfile -c agent-trace.zip agent-trace
  if ($LASTEXITCODE) { throw 'Trace ZIP failed' }
  & $py -m zipfile -c "$root/chat_transcript.zip" log.txt agent-trace.zip
  if ($LASTEXITCODE) { throw 'Transcript ZIP failed' }
} finally { Pop-Location }
@'
from zipfile import ZipFile
from pathlib import Path
from io import BytesIO
import sys
r=Path(sys.argv[1])
def check(z):
    assert not z.testzip() and len(z.namelist())==len(set(z.namelist()))
    assert all(not Path(n).is_absolute() and '..' not in Path(n).parts for n in z.namelist())
with ZipFile('../code.zip') as z:
    check(z)
    for f in ['evaluation.md','usage_report.md']:
        assert z.read('evaluation/'+f)==(r/f).read_bytes()
    t=list((r/'traces').glob('*.jsonl'))
    assert len(t)==500 and {n for n in z.namelist() if n.startswith('evaluation/traces/')}=={'evaluation/traces/'+p.name for p in t}
    for p in t: assert z.read('evaluation/traces/'+p.name)==p.read_bytes()
with ZipFile('../chat_transcript.zip') as z:
    check(z)
    assert set(z.namelist())=={'log.txt','agent-trace.zip'} and z.read('log.txt').strip()
    with ZipFile(BytesIO(z.read('agent-trace.zip'))) as a:
        check(a)
        assert any(not f.is_dir() for f in a.infolist()) and all(n.startswith('agent-trace/') for n in a.namelist())
'@ | & $py -B - $r
if ($LASTEXITCODE) { throw 'ZIP audit failed' }
Get-FileHash ../code.zip,../output.csv,../chat_transcript.zip -Algorithm SHA256
Get-Item ../code.zip,../output.csv,../chat_transcript.zip | Select-Object Name,Length
git status --short
```

Inspect extracted layout, setup, reproduction command, model choice, evaluation method, dated development claims, exposure statement and privacy. Confirm the CSV hash still matches the run. Return paths, sizes, SHA-256, counts, verdicts, cost basis, unresolved risks and any missing exports. Keep submission artifacts out of Git. Present manual upload or authorized Orchestrate MCP upload. Obtain explicit confirmation before final submission. Check the separate interview deadline.

### Contingency

Preserve B0 intact. If a complete, reconciled final run cannot finish, stop before scoring or submitting any substitute. Report the blocker and seek owner approval for a clearly labeled B0 fallback. Never choose based on better holdout scores. Never patch a partial run with B0 rows.

Verify `$HOME/.hack-dec/contingency/b0-full-muse-01.zip` and its `b0-full-muse-01/output.csv` against `private_artifacts_sha256` in the manifest. Extract only to fresh private storage. Cross-check the 500 ordered IDs, reports, traces and usage against `analysis/baseline_b0/contingency_b0.json` and the original run. Recover the historical source from `baseline-b0`. Its three session commits were `24d013d5ad747f62f5fb2e54f4783f83d03bca0a`, `9ca339cb32418ed586a1f6107d7adeb0f82cad86` and `1fdfd6697f699350c585332cd2cc068fd36c0810`. Disclose b0.3, config `92378958ddf73e07`, harness-v1 (438 pass, 61 warnings, 1 fail), mid-run fixes, rebuilt usage and estimated early ScaleDown usage. The archive is historical evidence, not a ready submission. Do not attribute it to p5.0. Keep any later verification separate. If provenance, complete accounting, reproduction or current submission rules cannot be satisfied, report the gap and stop.
