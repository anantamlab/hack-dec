#!/usr/bin/env bash
# Review P5 blocker 1: the render arm on all 300 dev cases + 37 samples (one repeat), same concurrency as p5-int runs.
# Working tree = p5.0 + blocker-2 verifier fix. Holdout ids are excluded by live.request_subset assertions.
set -u
cd "$(dirname "$0")/../../.." || exit 1
PY=code/.venv/Scripts/python.exe
DEV=$($PY -c "
import csv,json
dev=set(json.load(open('analysis/audit_b0/split.json'))['dev'])
print(' '.join(r['case_id'] for r in csv.DictReader(open('dataset/marketing_requests.csv',encoding='utf-8')) if r['case_id'] in dev))")
SMP=$($PY -c "
import csv
print(' '.join(r['case_id'] for r in csv.DictReader(open('dataset/sample_marketing_requests.csv',encoding='utf-8'))))")
( RENDER_CONCURRENCY=10 $PY analysis/redteam_p5/render_ab/render_ab.py render p5-render-full-d $DEV > runs/p5-render-full-d.log 2>&1; echo "dev rc=$?" ) &
( RENDER_CONCURRENCY=4 $PY analysis/redteam_p5/render_ab/render_ab.py render p5-render-full-s $SMP > runs/p5-render-full-s.log 2>&1; echo "samples rc=$?" ) &
wait
echo ALL DONE
