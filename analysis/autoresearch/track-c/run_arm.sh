#!/usr/bin/env bash
# Track C run driver: run_arm.sh <config-name> <run-id> <requests-csv> [cases]
# Runs the agent from this worktree's code/ (concurrency 4), one resume on error, then harness-v2.
set -u
T=C:/Users/arsat/OneDrive/Desktop/hack-dec/wt-track-c-safety
M=C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26
R=C:/Users/arsat/OneDrive/Desktop/hack-dec/track-c-runs
export ORCH_ENV_FILE=C:/Users/arsat/.hack-dec/secrets.env
PY=$M/code/.venv/Scripts/python.exe
CFG=$T/analysis/autoresearch/track-c/configs/$1.toml
ID=$2; REQ=$3; CASES=(); [ $# -ge 4 ] && CASES=(--cases "$4")
mkdir -p $R/logs
cd ${CODE_ROOT:-$T}/code
$PY main.py --config $CFG run --requests $REQ "${CASES[@]}" --run-id $ID --output $R/runs/$ID/output.csv --concurrency 4 > $R/logs/$ID.log 2>&1
rc=$?
if [ $rc -ne 0 ]; then $PY main.py --config $CFG resume --run-id $ID > $R/logs/$ID.resume.log 2>&1; rc=$?; fi
$PY main.py --config $CFG evaluate --run-id $ID --requests $REQ > $R/logs/$ID.eval.log 2>&1
echo "$ID rc=$rc eval=$?"
