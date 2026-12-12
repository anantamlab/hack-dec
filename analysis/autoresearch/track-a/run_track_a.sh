#!/usr/bin/env bash
# Track A driver: run.sh <exp-tag> <rep> <part: t|s|d>; concurrency 4; resume up to 2 times; then evaluate.
set -u
W=C:/Users/arsat/OneDrive/Desktop/hack-dec/wt-track-a-evidence
M=C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26
T=$W/analysis/autoresearch/track-a
export ORCH_ENV_FILE=C:/Users/arsat/.hack-dec/secrets.env PYTHONIOENCODING=utf-8
PY=$M/code/.venv/Scripts/python.exe
tag=$1; rep=$2; part=$3; id=ta-$tag-$rep-$part
case $part in
  t) REQ=$W/runs/ref/dev_requests.csv; CASES=(--cases "$($PY -c "import json;print(','.join(json.load(open('$T/targeted_cases.json'))['cases']))")") ;;
  s) REQ=$W/dataset/sample_marketing_requests.csv; CASES=() ;;
  d) REQ=$W/runs/ref/regress42_requests.csv; CASES=() ;;
esac
mkdir -p $T/logs; cd $W/code
echo "$(date -Iseconds) START $id" >> $T/logs/driver.log
$PY main.py --config $T/track-a.toml run --requests $REQ "${CASES[@]}" --run-id $id --output $W/runs/$id/output.csv --concurrency 4 > $T/logs/$id.log 2>&1
rc=$?; n=0
while [ $rc -ne 0 ] && [ $n -lt 2 ]; do n=$((n+1)); echo "$(date -Iseconds) RESUME$n $id rc=$rc" >> $T/logs/driver.log
  $PY main.py --config $T/track-a.toml resume --run-id $id >> $T/logs/$id.log 2>&1; rc=$?; done
echo "$(date -Iseconds) END $id rc=$rc" >> $T/logs/driver.log
$PY main.py --config $T/track-a.toml evaluate --run-id $id --requests $REQ > $T/logs/$id.eval.log 2>&1
echo "$(date -Iseconds) EVAL $id rc=$?" >> $T/logs/driver.log
