#!/usr/bin/env python3
"""Check native invariance of unconsumed columns using the official toy fixture.

  python3 -I scripts/conipher_checks.py
"""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import canonical as c
import conipher_adapter as adapter
import conipher_panel
import phyclone_preprocess as prep
import run_conipher as runner

ROOT = Path(__file__).resolve().parent.parent


def main():
    panel = json.loads((ROOT / "manifests/conipher_panel.json").read_text())
    conipher_panel.check(panel, ROOT)
    runner.require_parity()
    baseline = json.loads((ROOT / "runs/conipher_path_parity.json").read_text())["signatures"]["primary"]
    source = ROOT / "envs/src/CONIPHER/inst/extdata/input_table.tsv"
    checks = []
    for column, value in (("ACF", "0.25"), ("PLOIDY", "87"), ("COPY_NUMBER_A", "9"), ("COPY_NUMBER_B", "7")):
        rows = prep.table(source)
        fields = list(rows[0])
        for row in rows:
            row[column] = value
        directory = ROOT / "data/derived/conipher-invariance" / column
        directory.mkdir(parents=True, exist_ok=True)
        content = adapter.tsv(fields, rows)
        target = directory / "input.tsv"
        if target.exists() and target.read_text() != content:
            raise ValueError("invariance fixture changed; refusing overwrite")
        target.write_text(content)
        settings = {**runner.DEFAULTS, "phase": "validation", "check": "unconsumed-column-invariance", "column": column}
        run_id = f"conipher-invariance-{column.lower()}"
        command = runner.r_command(f"/inputs/{column}/input.tsv", "CRUK", runner.DEFAULTS, 6001)
        output = runner.execute(panel, "validation", "inference", run_id + "-inference", [directory], command, settings, 6001)
        extraction_id = f"{run_id}-extractor-{c.sha256(ROOT / 'scripts/conipher_extract.R')[:12]}"
        native = runner.extract(panel, "validation", extraction_id, output, settings)
        checks.append({"column": column, "input_sha256": c.sha256(target),
            "passed": json.loads(json.dumps(runner.parity_signature(native))) == baseline,
            "execution_records": [f"runs/{run_id}-inference/execution.json", f"runs/{extraction_id}-extraction/execution.json"]})
    result = {"passed": all(row["passed"] for row in checks), "seed": 6001,
        "source_sha256": c.sha256(source), "checks": checks,
        "compared": "native default/alternative trees, final mutation assignments, merges and removals"}
    (ROOT / "runs/conipher_invariance.json").write_text(json.dumps(result, indent=2) + "\n")
    if not result["passed"]:
        raise ValueError("unconsumed-column invariance failed")
    print("All four unconsumed-column invariance checks passed.")


if __name__ == "__main__":
    main()
