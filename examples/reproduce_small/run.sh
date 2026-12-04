#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
python3 -I examples/reproduce_small/run.py
