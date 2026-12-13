#!/usr/bin/env bash
# Runs the advisor ablation: on-1, off-1, on-2, off-2; each = 37 samples (-s) + 42 dev cases (-d).
# Concurrency 8. Failed cases are continued with `resume` (max 2). Then `evaluate` per run.
set -u
A=C:/Users/arsat/OneDrive/Desktop/hack-dec/wt-audit/analysis/audit_b0/ablation
M=C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26
export ORCH_ENV_FILE=C:/Users/arsat/.hack-dec/secrets.env
PY=$M/code/.venv/Scripts/python.exe
DEV=$(python -c "import json;print(','.join(json.load(open('$A/dev_cases.json'))['cases']))" 2>/dev/null || $PY -c "import json;print(','.join(json.load(open('$A/dev_cases.json'))['cases']))")
cd $M/code
for rep in 1 2; do for arm in on off; do for part in s d; do
  id=abl-$arm-$rep-$part
  if [ $part = s ]; then REQ=../dataset/sample_marketing_requests.csv; CASES=(); else REQ=../dataset/marketing_requests.csv; CASES=(--cases "$DEV"); fi
  echo "$(date -Iseconds) START $id" >> $A/logs/driver.log
  $PY main.py --config $A/configs/abl-$arm.toml run --requests $REQ "${CASES[@]}" --run-id $id --output $M/runs/$id/output.csv --concurrency 8 > $A/logs/$id.log 2>&1
  rc=$?; n=0
  while [ $rc -ne 0 ] && [ $n -lt 2 ]; do n=$((n+1)); echo "$(date -Iseconds) RESUME$n $id rc=$rc" >> $A/logs/driver.log
    $PY main.py resume --run-id $id > $A/logs/$id.resume$n.log 2>&1; rc=$?; done
  echo "$(date -Iseconds) END $id rc=$rc" >> $A/logs/driver.log
  $PY main.py evaluate --run-id $id --requests $REQ > $A/logs/$id.eval.log 2>&1
  echo "$(date -Iseconds) EVAL $id rc=$?" >> $A/logs/driver.log
done; done; done
echo "$(date -Iseconds) ALL DONE" >> $A/logs/driver.log
