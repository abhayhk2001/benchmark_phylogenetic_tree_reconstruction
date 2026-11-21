#!/usr/bin/env python3
"""Build role-separated inventories of the extracted D1/D2 archives (Zenodo 15065504).

Archive layout (record README): <archive>/data_archive/<trial>/{ground_truth, program_inputs/<method>,
program_outputs/<method>}. Roles assigned per file:

  simulated_truth   D1 ground_truth/*                  (never a method input; protocol 5.3)
  real_reference    D2 ground_truth/*                  (single-cell-supported reference; protocol 6.3)
  program_input     program_inputs/<method>/*          (observations converted per method)
  study_cluster     D2 program_inputs files carrying the original study's clusters (protocol 6.1)
  archived_cluster  D1 program_inputs files carrying archived PyClone-VI v0.1.6 clusters (protocol 5.1)
  archived_output   program_outputs/<method>/*         (archived runs; adapter verification only)
  documentation     anything else

D2's nested per-configuration archives (p<N>_wgs[_t].tar.gz) are first extracted with the same
validated extractor as acquisition. Writes reports/inventory_<C>_files.tsv,
reports/inventory_<C>.tsv (one row per case) and reports/inventory_summary.json.

  python3 -I scripts/inventory.py [--collection D1|D2 ...]
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import acquire  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
STRATA = {
    "Pairtree": ("primary", "pearsim/pairtree"),
    "CONIPHER_No-Noise": ("primary", "conipher-clean"),
    "CONIPHER_Noise": ("primary", "conipher-noise"),
    "Copy_Number_Error": ("robustness", "copy-number-error"),
    "FS-CRP_Loss": ("robustness", "mutation-loss (PhyClone-originated FS-CRP generator; report separately)"),
}
CLUSTER_FILES = {"params.json", "clusters.tsv", "clusters.tsv.gz", "results.tsv"}
HGSOC_CONFIGS = {f"p{p}_{c}" for p in (2, 3, 9) for c in ("wgs", "wgs_t")}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def classify(collection: str, rel_parts: tuple[str, ...]) -> tuple[str, str]:
    """Return (role, method) for a path relative to the trial directory."""
    if not rel_parts:
        return "documentation", ""
    top = rel_parts[0]
    method = rel_parts[1] if len(rel_parts) > 2 else ""
    if top == "ground_truth":
        return ("simulated_truth" if collection == "D1" else "real_reference"), ""
    if top == "program_inputs":
        name = rel_parts[-1]
        if method == "pyclone-vi" or name in CLUSTER_FILES and method in ("pairtree", "orchard", "phyclone_outliers"):
            return ("archived_cluster" if collection == "D1" else "study_cluster"), method
        return "program_input", method
    if top == "program_outputs":
        return "archived_output", method
    return "documentation", ""


def extract_nested_d2(base: Path, log) -> list[Path]:
    roots = []
    for arc in sorted(base.glob("HGSOC/*.tar.gz")):
        target = arc.parent / "configs" / acquire.archive_stem(arc.name)
        acquire.extract(arc, target, sha256(arc), log)
        roots.append(target)
    return roots


def trials(archive_dir: Path):
    for da in sorted(archive_dir.rglob("data_archive")):
        if da.is_dir():
            for t in sorted(p for p in da.iterdir() if p.is_dir()):
                yield t


def parse_case(name: str) -> dict:
    m = re.match(r"sim_K(\d+)_S(\d+)_T(\d+)_M(\d+)(?:_G(\d+))?_run(\d+)", name)
    return dict(zip(["K", "S", "T", "M", "G", "run"], m.groups())) if m else {}


def inventory(collection: str, log) -> dict:
    base = ROOT / "data" / "extracted" / collection
    if not base.exists():
        raise SystemExit(f"{base} missing: run scripts/acquire.py --collection {collection} first")
    if collection == "D2":
        units = [(p.name, p) for p in extract_nested_d2(base, log)]
    else:
        units = [(p.name, p) for p in sorted(base.iterdir()) if p.is_dir() and p.name in STRATA]
    files_out = ROOT / "reports" / f"inventory_{collection}_files.tsv"
    cases_out = ROOT / "reports" / f"inventory_{collection}.tsv"
    files_out.parent.mkdir(exist_ok=True)
    case_rows, role_counts = [], collections.Counter()
    truth_named_inputs = 0  # input/cluster files whose names suggest simulated truth
    with open(files_out, "w") as ff:
        ff.write("collection\tunit\tcase\trole\tmethod\trelative_path\tbytes\n")
        for unit, udir in units:
            for t in trials(udir):
                counts = collections.Counter()
                status = {}
                for f in sorted(p for p in t.rglob("*") if p.is_file()):
                    rel = f.relative_to(t).parts
                    role, method = classify(collection, rel)
                    counts[role] += 1
                    if role in ("program_input", "archived_cluster", "study_cluster") and \
                            re.search(r"truth|ground", rel[-1], re.I):
                        truth_named_inputs += 1
                    role_counts[role] += 1
                    if role == "archived_output" and rel[-1] == "exit.status":
                        status[method] = f.read_text().strip() or "empty"
                    ff.write(f"{collection}\t{unit}\t{t.name}\t{role}\t{method}\t"
                             f"{f.relative_to(base)}\t{f.stat().st_size}\n")
                row = {"collection": collection, "unit": unit, "case": t.name}
                if collection == "D1":
                    row["family_type"], row["stratum"] = STRATA[unit]
                    row.update(parse_case(t.name))
                else:
                    m = re.match(r"p(\d+)_(wgs_t|wgs)$", unit)
                    row["patient"] = m.group(1) if m else ""
                    row["configuration"] = {"wgs": "WGS", "wgs_t": "WGS+targeted"}.get(m.group(2) if m else "", unit)
                for r in ("simulated_truth", "real_reference", "program_input", "study_cluster",
                          "archived_cluster", "archived_output", "documentation"):
                    row[f"n_{r}"] = counts.get(r, 0)
                row["archived_status"] = ";".join(f"{k}={v}" for k, v in sorted(status.items()))
                case_rows.append(row)
    cols = list(dict.fromkeys(k for r in case_rows for k in r))
    with open(cases_out, "w") as fh:
        fh.write("\t".join(cols) + "\n")
        for r in case_rows:
            fh.write("\t".join(str(r.get(c, "")) for c in cols) + "\n")

    summary = {"collection": collection, "cases": len(case_rows), "files_by_role": dict(role_counts),
               "cases_by_unit": dict(collections.Counter(r["unit"] for r in case_rows))}
    checks = {}
    if collection == "D1":
        checks["all_strata_present"] = set(summary["cases_by_unit"]) == set(STRATA)
        checks["every_case_has_truth"] = all(r["n_simulated_truth"] > 0 for r in case_rows)
        checks["every_case_has_inputs"] = all(r["n_program_input"] > 0 for r in case_rows)
        summary["truth_named_input_files"] = truth_named_inputs
        checks["no_truth_under_inputs"] = truth_named_inputs == 0
    else:
        configs = {r["unit"] for r in case_rows}
        patients = sorted({r["patient"] for r in case_rows})
        summary["patients"] = patients
        summary["configurations"] = sorted(configs)
        checks["six_configs_three_patients"] = configs == HGSOC_CONFIGS and patients == ["2", "3", "9"]
        checks["two_configs_per_patient"] = all(
            sum(r["patient"] == p for r in case_rows) == 2 for p in patients)
        checks["references_present"] = all(r["n_real_reference"] > 0 for r in case_rows)
        checks["study_clusters_present"] = all(r["n_study_cluster"] > 0 for r in case_rows)
    summary["checks"] = checks
    summary["ok"] = all(checks.values())
    log(f"{collection}: {len(case_rows)} cases, roles {dict(role_counts)}, checks {checks}")
    return summary


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--collection", action="append", choices=["D1", "D2"])
    args = ap.parse_args(argv)
    out = ROOT / "reports" / "inventory_summary.json"
    summaries = json.loads(out.read_text()) if out.exists() else {}
    for c in args.collection or ["D1", "D2"]:
        summaries[c] = inventory(c, print)
    out.write_text(json.dumps(summaries, indent=2))
    return 0 if all(s["ok"] for s in summaries.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
