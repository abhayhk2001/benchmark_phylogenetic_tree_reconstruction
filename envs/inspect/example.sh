#!/usr/bin/env bash
# Verify the inspection image reads TSV, JSON, FST, and RDS with matching contents.
source "$(dirname "$0")/../../scripts/example_common.sh"
wrap --image inspect --run-id inspect-readers --input "$ROOT/tests/fixtures/inspect" \
  --input "$ROOT/envs/inspect/check_readers.R" --input "$ROOT/envs/inspect/check_readers.py" -- \
  sh -c 'Rscript /inputs/check_readers.R && python3 /inputs/check_readers.py'
o="$ROOT/runs/inspect-readers/out"
need "$o/table.fst" "$o/table.rds" "$o/r_check.json" "$o/py_check.json"
