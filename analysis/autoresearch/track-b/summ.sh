#!/usr/bin/env bash
# Track B: summarize one repeat (ev = harness-v2 codes, agree = allocation agreement + cost/latency, submits).
# usage: bash summ.sh <arm> <rep> <out_dir>
W=C:/Users/arsat/OneDrive/Desktop/hack-dec/wt-track-b-output
T=$W/analysis/autoresearch/track-b
M=C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26
PY=$M/code/.venv/Scripts/python.exe
arm=$1; rep=$2; O=$3
for part in s d t; do
  id=tb-$arm-$rep-$part; R=$W/runs/$id
  if [ $part = s ]; then REQ=$W/dataset/sample_marketing_requests.csv; REF=$W/dataset/sample_output.csv; else REQ=$W/dataset/marketing_requests.csv; REF=$M/runs/b0-full-muse-01/output.csv; fi
  OUT=$R/output.csv; [ -f $OUT ] || OUT=$R/output.partial.csv
  echo "== $id"
  $PY $T/ev.py $OUT $REQ all $O/$id
  $PY $T/agree.py $R $REF
  $PY $T/trace_submits.py $R all $O/$id.submits.json
done
