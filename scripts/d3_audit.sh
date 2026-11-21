#!/usr/bin/env bash
# Run the D3 eligibility audit in the inspect image and copy its aggregate report to reports/.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
python3 -I "$ROOT/scripts/run_in_env.py" --force --image inspect --run-id d3-audit --memory 6g \
  --input "$ROOT/data/raw/D3" --input "$ROOT/scripts/d3_audit.R" -- Rscript /inputs/d3_audit.R
cp "$ROOT/runs/d3-audit/out/d3_eligibility.json" "$ROOT/runs/d3-audit/out/d3_eligibility.md" "$ROOT/reports/"
cat "$ROOT/reports/d3_eligibility.md"
