#!/usr/bin/env bash
# Track D dev-regress runs: arms on/off (same code, only [advisor] enabled differs), 2 repeats,
# order on-1, off-1, on-2, off-2; each = 37 samples (-s) + 42 dev cases (-d). Concurrency 4.
# Failed cases are continued with `resume` (max 2). Then `evaluate` (harness-v2) per run.
set -u
W=C:/Users/arsat/OneDrive/Desktop/hack-dec/wt-track-d-optimisation
D=$W/analysis/autoresearch/track-d
export ORCH_ENV_FILE=C:/Users/arsat/.hack-dec/secrets.env
PY=C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26/code/.venv/Scripts/python.exe
DEV=$($PY -c "import json;print(','.join(json.load(open('$W/analysis/audit_b0/ablation/dev_cases.json'))['cases']))")
cd $W/code
for rep in ${REPS:-1 2}; do for arm in on off; do for part in s d; do
  id=trd-$arm-$rep-$part
  if [ $part = s ]; then REQ=../dataset/sample_marketing_requests.csv; CASES=(); else REQ=../dataset/marketing_requests.csv; CASES=(--cases "$DEV"); fi
  echo "$(date -Iseconds) START $id" >> $D/logs/driver.log
  $PY main.py --config $D/configs/d-$arm.toml run --requests $REQ "${CASES[@]}" --run-id $id --output $W/runs/$id/output.csv --concurrency 4 > $D/logs/$id.log 2>&1
  rc=$?; n=0
  while [ $rc -ne 0 ] && [ $n -lt 2 ]; do n=$((n+1)); echo "$(date -Iseconds) RESUME$n $id rc=$rc" >> $D/logs/driver.log
    $PY main.py resume --run-id $id > $D/logs/$id.resume$n.log 2>&1; rc=$?; done
  echo "$(date -Iseconds) END $id rc=$rc" >> $D/logs/driver.log
  $PY main.py evaluate --run-id $id --requests $REQ > $D/logs/$id.eval.log 2>&1
done; done; done
echo "$(date -Iseconds) ALL DONE" >> $D/logs/driver.log
