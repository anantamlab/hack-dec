#!/usr/bin/env bash
# Track B driver: one repeat of an arm = samples (-s) + dev-regress dev 42 (-d) + targeted (-t).
# usage: bash run.sh <arm> <rep>   (config: configs/<arm>.toml). Concurrency 4. Resume failed runs (max 2).
set -u
W=C:/Users/arsat/OneDrive/Desktop/hack-dec/wt-track-b-output
T=$W/analysis/autoresearch/track-b
M=C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26
export ORCH_ENV_FILE=C:/Users/arsat/.hack-dec/secrets.env
PY=$M/code/.venv/Scripts/python.exe
arm=$1; rep=$2; CFG=$T/configs/$arm.toml
cd $W/code
for part in ${PARTS:-s d t}; do
  id=tb-$arm-$rep-$part
  if [ $part = s ]; then REQ=../dataset/sample_marketing_requests.csv; CASES=();
  elif [ $part = d ]; then REQ=../dataset/marketing_requests.csv; CASES=(--cases "$(paste -sd, $T/sets/regress_dev.txt)");
  else REQ=../dataset/marketing_requests.csv; CASES=(--cases "$(paste -sd, $T/sets/targeted.txt)"); fi
  echo "$(date -Iseconds) START $id" >> $T/logs/driver.log
  $PY main.py --config $CFG run --requests $REQ "${CASES[@]}" --run-id $id --output $W/runs/$id/output.csv --concurrency 4 > $T/logs/$id.log 2>&1
  rc=$?; n=0
  while [ $rc -ne 0 ] && [ $n -lt 2 ]; do n=$((n+1)); echo "$(date -Iseconds) RESUME$n $id rc=$rc" >> $T/logs/driver.log
    $PY main.py --config $CFG resume --run-id $id > $T/logs/$id.resume$n.log 2>&1; rc=$?; done
  echo "$(date -Iseconds) END $id rc=$rc" >> $T/logs/driver.log
done
echo "$(date -Iseconds) DONE $arm $rep" >> $T/logs/driver.log
