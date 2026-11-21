#!/usr/bin/env python3
"""Reproduce the prespecified archived-input checks without selecting settings.

  python3 -I scripts/conipher_crosscheck.py
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import canonical as c
import conipher_adapter as adapter
import conipher_panel
import derived_inputs
import phyclone_preprocess as prep

ROOT = Path(__file__).resolve().parent.parent
FIELDS = {"MUT_COPY": "mut_copy", "CCF_OBS": "ccf_obs", "CCF_PHYLO": "ccf_phylo"}


def verify_frequencies(case_dir, prepared_dir):
    """Check each export against canonical observations, independently of archived CCF."""
    _, observations = c.read_case(case_dir)
    observed = {(row["mutation_id"], row["sample_id"]): row for row in observations}
    mapping_rows = prep.table(Path(prepared_dir) / "id_mapping.tsv")
    mapping = {kind: {row["export_id"]: row["canonical_id"] for row in mapping_rows if row["kind"] == kind}
               for kind in ("mutation", "sample")}
    mismatches, checked, seen = {field: 0 for field in FIELDS}, 0, set()
    for row in prep.table(Path(prepared_dir) / "input.tsv"):
        native_key = ":".join(row[field] for field in ("CASE_ID", "CHR", "POS", "REF", "ALT"))
        key = mapping["mutation"][native_key], mapping["sample"][row["SAMPLE"]]
        if key in seen:
            raise adapter.AdapterError("duplicate export observation in frequency cross-check")
        seen.add(key)
        expected = derived_inputs.estimate(observed[key])
        for exported, estimated in FIELDS.items():
            checked += 1
            value = float(row[exported])
            if expected[estimated] is None or not math.isclose(value, expected[estimated], rel_tol=1e-12, abs_tol=1e-12):
                mismatches[exported] += 1
    return {"formula_fields_checked": checked, "formula_mismatches": mismatches,
            "unexplained_derived_differences": sum(mismatches.values())}


def checked_crosscheck(case_dir, prepared_dir, entry, *, root=ROOT):
    record = adapter.crosscheck(case_dir, prepared_dir, entry, root=root)
    record.update(verify_frequencies(case_dir, prepared_dir))
    if record["raw_differences"] or record["unexplained_derived_differences"]:
        raise adapter.AdapterError("archived-input cross-check has unexplained raw/identity or derived differences")
    record["derived_explanation"] = (
        "Every exported MUT_COPY was verified against canonical counts, purity, and normal/tumour CN: "
        "VAF*(p*CN_t+(1-p)*CN_n)/p. Every CCF_OBS/CCF_PHYLO was verified as min(1,MUT_COPY). "
        "All counted archived-field differences are replacement by this declared estimator; "
        "archived multiplicity, fitted/corrected CCF, clusters, and output status are never inputs or selectors."
    )
    return record


def build(root=ROOT):
    root = Path(root)
    panel_path = root / "manifests/conipher_panel.json"
    panel = json.loads(panel_path.read_text())
    conipher_panel.check(panel, root)
    entries = [next(entry for entry in panel["cases"] if entry["unit"] == "CONIPHER_No-Noise"),
               next(entry for entry in panel["cases"] if entry["role"] == "hard-case"),
               next(entry for entry in panel["cases"] if entry["unit"] == "p2_wgs")]
    comparisons = []
    for entry in entries:
        case_dir = root / "data/canonical" / entry["panel_id"]
        prepared = adapter.prepare(case_dir, "estimated-pyclone-vi", panel, root=root)
        comparisons.append(checked_crosscheck(case_dir, prepared, entry, root=root))
    fscrp = next(entry for entry in panel["cases"] if entry["unit"] == "FS-CRP_Loss")
    if any(source["method"] == "conipher" for source in fscrp["source_files"]):
        raise ValueError("FS-CRP archived CONIPHER input unexpectedly exists; review the declared cross-check")
    return {"schema_version": 1, "panel_sha256": c.sha256(panel_path), "comparisons": comparisons,
            "no_archived_input": {"stratum": fscrp["stratum"], "case_id": fscrp["panel_id"],
                "comparison": "unavailable", "reason": "No FS-CRP archived CONIPHER input exists; no agreement claimed."},
            "selection_inputs": "Frozen panel identifiers and fixed estimated bundle-1 partitions only; no archived CCF, clusters, outputs, or pass/fail selection."}


def main():
    try:
        result = build()
        path = ROOT / "runs/conipher-crosscheck.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    except (ValueError, OSError, KeyError) as exc:
        print(f"CONIPHER cross-check failed: {type(exc).__name__}; inspect local exports", file=sys.stderr)
        return 1
    print("CONIPHER cross-check passed: three cases; zero unexplained raw, identity, or derived differences; FS-CRP unavailable")
    return 0


if __name__ == "__main__":
    sys.exit(main())
