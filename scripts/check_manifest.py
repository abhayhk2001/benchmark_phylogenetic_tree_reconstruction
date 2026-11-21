#!/usr/bin/env python3
"""Validate manifests/sources.json: required fields, planned assets, excluded assets.

Exit 0 when every planned D1/D2/D3 asset and every excluded asset has a complete entry.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSET_FIELDS = ["id", "collection", "source", "filename", "url", "size", "checksum", "role",
                "status", "local_path", "extract"]
SOURCE_FIELDS = ["record_id", "concept_id", "version", "doi", "licence", "usage", "citation"]
PLANNED = {
    "D1": ["README.md", "Pairtree.tar.gz", "CONIPHER_No-Noise.tar.gz", "CONIPHER_Noise.tar.gz",
           "Copy_Number_Error.tar.gz", "FS-CRP_Loss.tar.gz"],
    "D2": ["HGSOC.tar.gz"],
    "D3": ["figurecode.zip", "20221123_TRACERx421_mutation_table_region.fst",
           "20221109_TRACERx421_scna_table.fst", "20221109_TRACERx421_phylogenetic_trees.rds",
           "20221109_TRACERx421_all_patient_df.rds", "20221109_TRACERx421_all_tumour_df.rds",
           "20221109_TRACERx421_mutation_table.fst", "2022-10-14_clinicohistopathological_data.fst"],
}
EXCLUDED = ["TSSB_High.tar.gz", "TSSB_Low.tar.gz"]


def main(path=ROOT / "manifests" / "sources.json"):
    m = json.loads(Path(path).read_text())
    errors = []
    for sid, src in m["sources"].items():
        errors += [f"source {sid}: missing {f}" for f in SOURCE_FIELDS if not src.get(f)]
    by_name = {}
    for a in m["assets"]:
        errors += [f"asset {a.get('id')}: missing {f}" for f in ASSET_FIELDS if f not in a or a[f] in ("", None)]
        if a.get("source") not in m["sources"]:
            errors.append(f"asset {a.get('id')}: unknown source {a.get('source')}")
        if not isinstance(a.get("size"), int) or a["size"] <= 0:
            errors.append(f"asset {a.get('id')}: bad size")
        if not a.get("checksum") or not all(len(v) >= 32 for v in a["checksum"].values()):
            errors.append(f"asset {a.get('id')}: bad checksum")
        if not str(a.get("local_path", "")).startswith("data/"):
            errors.append(f"asset {a.get('id')}: local_path must be under data/ (git-ignored)")
        by_name[(a["collection"], a["filename"])] = a
    for coll, names in PLANNED.items():
        for n in names:
            a = by_name.get((coll, n))
            if not a:
                errors.append(f"planned asset missing: {coll}/{n}")
            elif a["status"] != "selected":
                errors.append(f"planned asset not selected: {coll}/{n}")
    for n in EXCLUDED:
        a = next((a for (c, f), a in by_name.items() if f == n), None)
        if not a or a["status"] != "excluded":
            errors.append(f"excluded asset not recorded as excluded: {n}")
    sel = [a for a in m["assets"] if a["status"] == "selected"]
    print(f"{len(m['assets'])} assets ({len(sel)} selected, {sum(a['size'] for a in sel) / 1e9:.2f} GB; "
          f"{len(m['assets']) - len(sel)} excluded), {len(m['sources'])} sources")
    for e in errors:
        print("ERROR:", e)
    print("manifest OK" if not errors else f"{len(errors)} error(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
