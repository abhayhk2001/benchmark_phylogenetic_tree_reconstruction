#!/usr/bin/env python3
"""Lock the main-benchmark evaluation panels before any method runs on them.

  python3 -I scripts/evaluation_panels.py create    # write manifests/evaluation_panels.json once
  python3 -I scripts/evaluation_panels.py check [--case ID [--panel NAME]]

Selection is outcome-blind (design D7): it reads only the grid manifest, the qualification,
amendment and input-policy manifests, and archived directory names. It never opens a path
under runs/, data/reference/ or an archived program_outputs/ directory.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
from pathlib import Path
import re
import secrets
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import d1_grid

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = Path("manifests/evaluation_panels.json")
D3_MANIFEST = Path("manifests/d3_panel.json")
D3_RESOLUTION = Path("data/d3/panel_resolution.json")
SCHEMA_VERSION = 1
GRID_MANIFEST = d1_grid.MANIFEST
QUALIFICATION_MANIFESTS = d1_grid.SEED_SOURCES
ADMISSIBLE_N = (20, 30)

UNCERTAINTY_CELLS = ("anchor", "clones-5", "clones-20", "samples-2", "samples-8", "depth-100", "depth-1000")
UNCERTAINTY_ALLOCATION = (9, 9, 9, 9, 8, 8, 8)
UNCERTAINTY_PER_FAMILY = 60
UNCERTAINTY_SCOPE = {
    "covers": "protocol §11.4: clone counts 5/10/20, biopsy counts 2/8 (4 at the anchor), depth 100/1000",
    "excluded": {
        "samples-16": "costliest under B count replicates; samples 2/8 already span the factor",
        "structure-linear": "excluded by §5.4 (structure is a primary-grid factor, not an uncertainty factor)",
        "structure-broad": "excluded by §5.4 (structure is a primary-grid factor, not an uncertainty factor)",
        "clones-40": "scalability cell; costliest under B count replicates",
    },
}

ARCHIVE = Path("data/extracted/D1")
STRATA = {"CONIPHER_Noise": 30, "Copy_Number_Error": 30, "FS-CRP_Loss": 30}
STRATUM_ORDER = "lexicographic lineage identifier"

D2_PATIENTS = ("p2", "p3", "p9")
D2_CONFIGURATIONS = ("wgs", "wgs_t")
D3_REFUSAL = "D3 (TRACERx421) is academic-use only and outside this change; every D3 identifier is refused"
CASE_ID = re.compile(r"\bD[123]-[A-Za-z0-9_.\-]+")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def panel_hash(manifest):
    return hashlib.sha256(canonical_json({k: v for k, v in manifest.items() if k != "panel_sha256"})
                          .encode()).hexdigest()


# Lineages (docs/d1_grid.md, "Archived lineage rule").

def lineage(case_id):
    """The lineage of an archived D1 case identifier, or None for D2/D3."""
    match = (re.fullmatch(r"D1-(CONIPHER_No-Noise|CONIPHER_Noise|Copy_Number_Error|FS-CRP_Loss)-([A-Za-z0-9_.]+)", case_id)
             or re.fullmatch(r"D1-(Pairtree)-([A-Za-z0-9_.]+(?:-first[0-9]+)?)", case_id))
    if not match:
        if case_id.startswith(("D2-", "D3-")):
            return None
        raise ValueError(f"unrecognised case identifier: {case_id}")
    family, name = match.groups()
    if family == "CONIPHER_No-Noise":
        return f"conipher:{name}"
    if family == "Copy_Number_Error":
        stem = re.fullmatch(r"(.+)_error_[0-9.]+", name)
        if not stem:
            raise ValueError(f"unrecognised Copy_Number_Error identifier: {case_id}")
        return f"conipher:{stem.group(1)}"
    if family == "CONIPHER_Noise":
        return f"conipher-noise:{name}"
    if family == "FS-CRP_Loss":
        run = re.fullmatch(r"loss_prop_[0-9.]+_(run[0-9]+)", name)
        if not run:
            raise ValueError(f"unrecognised FS-CRP_Loss identifier: {case_id}")
        return f"fs-crp:{run.group(1)}"
    return f"pairtree:{name.split('-')[0]}"


def _case_ids(value, found, key=None):
    if isinstance(value, dict):
        for name, item in value.items():
            if CASE_ID.fullmatch(name):
                found.add(name)
            _case_ids(item, found, name)
    elif isinstance(value, list):
        for item in value:
            _case_ids(item, found, key)
    elif isinstance(value, str) and key in ("case_id", "case", "cases", "id") and CASE_ID.fullmatch(value):
        found.add(value)


def qualification_cases(root=ROOT):
    """Every archived case identifier named in a qualification, amendment or input-policy manifest."""
    cases = set()
    for source in QUALIFICATION_MANIFESTS:
        _case_ids(json.loads((Path(root) / source).read_text()), cases)
    return cases


def _text_lineage(reference):
    """Lineage of any identifier-like text (a run id or suffixed label), by its longest parseable prefix."""
    parts = reference.split("-")
    for end in range(len(parts), 2, -1):
        try:
            return lineage("-".join(parts[:end]))
        except ValueError:
            continue
    if reference.startswith(("D2-", "D3-")):
        return None
    raise ValueError(f"unrecognised case reference in a qualification manifest: {reference}")


def qualification_lineages(root=ROOT):
    """Lineages touched by any qualification manifest: structured case ids plus every textual reference,
    so a case named only inside a run id or label is still excluded."""
    lineages = {lineage(case) for case in qualification_cases(root)}
    for source in QUALIFICATION_MANIFESTS:
        lineages |= {_text_lineage(ref) for ref in CASE_ID.findall((Path(root) / source).read_text())}
    return sorted(lin for lin in lineages if lin)


def archived_cases(family, root=ROOT):
    """Archived case identifiers from directory names only; nothing inside a tumour is opened."""
    directory = Path(root) / ARCHIVE / family / "data_archive"
    return sorted(f"D1-{family}-{entry.name}" for entry in directory.iterdir() if entry.is_dir())


# Panels.

def supported_cells(grid, family):
    decisions = grid.get("cell_decisions", {}).get(family, {})
    return [cell["id"] for cell in grid["cells"] if decisions.get(cell["id"], {}).get("decision") != "unsupported"]


def primary_panel(grid, n=None):
    """Slots 0..N-1 of each supported cell, per family (the grid's prefix rule)."""
    n = grid["slots"] if n is None else n
    if not (ADMISSIBLE_N[0] <= n <= ADMISSIBLE_N[1]) or n > grid["slots"]:
        raise ValueError(f"N must be within {ADMISSIBLE_N[0]}..{ADMISSIBLE_N[1]}")
    return {family: {cell: [d1_grid.case_id(d1_grid.tumour_id(family, cell, slot)) for slot in range(n)]
                     for cell in supported_cells(grid, family)}
            for family in d1_grid.FAMILIES}


def allocation(available):
    """Declared counts for the available uncertainty cells, redistributed by declared order if needed."""
    if list(available) == list(UNCERTAINTY_CELLS):
        return dict(zip(UNCERTAINTY_CELLS, UNCERTAINTY_ALLOCATION))
    if not available:
        raise ValueError("no supported uncertainty cell")
    base, extra = divmod(UNCERTAINTY_PER_FAMILY, len(available))
    counts = {cell: base + (index < extra) for index, cell in enumerate(available)}
    if max(counts.values()) > ADMISSIBLE_N[0]:
        raise ValueError("redistribution would exceed the smallest admissible prefix")
    return counts


def uncertainty_panel(grid):
    families = {}
    for family in d1_grid.FAMILIES:
        supported = set(supported_cells(grid, family))
        available = [cell for cell in UNCERTAINTY_CELLS if cell in supported]
        counts = allocation(available)
        dropped = [cell for cell in UNCERTAINTY_CELLS if cell not in supported]
        families[family] = {
            "allocation": counts,
            "redistribution": ({"unsupported": dropped, "rule": "60 over the remaining declared cells in declared "
                                "order; the first 60 mod k cells get one extra"} if dropped else None),
            "tumours": [d1_grid.case_id(d1_grid.tumour_id(family, cell, slot))
                        for cell in available for slot in range(counts[cell])],
        }
    return {"cells": list(UNCERTAINTY_CELLS), "declared_allocation": list(UNCERTAINTY_ALLOCATION),
            "scope": UNCERTAINTY_SCOPE, "families": families, "d2": d2_panel()}


def robustness_panels(root=ROOT, excluded=None):
    excluded = qualification_lineages(root) if excluded is None else sorted(excluded)
    panels = {}
    for family, count in STRATA.items():
        grouped = {}
        for case in archived_cases(family, root):
            grouped.setdefault(lineage(case), []).append(case)
        eligible = sorted(lin for lin in grouped if lin not in excluded)
        if len(eligible) < count:
            raise ValueError(f"{family}: only {len(eligible)} held-out lineages for {count}")
        chosen = eligible[:count]
        panels[family] = {"lineages": count, "provisional_with_n": True, "order": STRATUM_ORDER,
                          "excluded_lineages": sorted(set(excluded) & set(grouped)),
                          "selected": {lin: grouped[lin] for lin in chosen}}
    return panels


def d2_panel(configurations=None):
    """The three D2 patients, each with both assay configurations (paired)."""
    if configurations is None:
        configurations = [f"D2-{p}_{c}-{p}" for p in D2_PATIENTS for c in D2_CONFIGURATIONS]
    patients = {}
    for case in configurations:
        if case.startswith("D3-"):
            raise ValueError(f"{case}: {D3_REFUSAL}")
        match = re.fullmatch(r"D2-(p[0-9]+)_([a-z_]+)-(p[0-9]+)", case)
        if not match or match.group(1) != match.group(3) or match.group(2) not in D2_CONFIGURATIONS:
            raise ValueError(f"unrecognised D2 configuration: {case}")
        patients.setdefault(match.group(1), []).append(case)
    if sorted(patients) != sorted(D2_PATIENTS):
        raise ValueError("the D2 panel needs exactly the three declared patients")
    for patient, cases in patients.items():
        if sorted(cases) != sorted(f"D2-{patient}_{c}-{patient}" for c in D2_CONFIGURATIONS):
            raise ValueError(f"{patient}: unpaired assay configurations {sorted(cases)}")
    return {patient: sorted(cases) for patient, cases in sorted(patients.items())}


def build(root=ROOT):
    root = Path(root)
    grid = d1_grid.read(root / GRID_MANIFEST)
    d1_grid.check(grid, root)
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "id": "evaluation-panels-v1",
        "selection": "design factors, slot indices and sorted identifiers only (outcome-blind)",
        "sources": {str(path): sha256(root / path) for path in (GRID_MANIFEST, *QUALIFICATION_MANIFESTS)},
        "grid_declaration_sha256": grid["declaration_sha256"],
        "panels": {
            "primary_grid": {"rule": grid["prefix_rule"], "admissible_n": list(ADMISSIBLE_N),
                             "families": primary_panel(grid)},
            "uncertainty": uncertainty_panel(grid),
            "robustness": robustness_panels(root),
            "d2": d2_panel(),
        },
        "d3": D3_REFUSAL,
    }
    manifest["panel_sha256"] = panel_hash(manifest)
    return manifest


# Lock helper (shared by every main-benchmark runner).

def listed(manifest, panel=None):
    panels = manifest["panels"]
    names = [panel] if panel else list(panels)
    cases = set()
    for name in names:
        if name not in panels:
            raise ValueError(f"unknown panel: {name}")
        value = panels[name]
        if name == "primary_grid":
            cases |= {t for cells in value["families"].values() for ids in cells.values() for t in ids}
        elif name == "uncertainty":
            cases |= {t for family in value["families"].values() for t in family["tumours"]}
            cases |= {c for ids in value["d2"].values() for c in ids}
        elif name == "robustness":
            cases |= {c for stratum in value.values() for ids in stratum["selected"].values() for c in ids}
        elif name == "d3":
            cases |= set(value["case_ids"])
        else:
            cases |= {c for ids in value.values() for c in ids}
    return cases


def verify(manifest, root=ROOT):
    root = Path(root)
    if manifest.get("panel_sha256") != panel_hash(manifest):
        raise ValueError("panel lock hash mismatch: the panel manifest was edited")
    for source, digest in manifest["sources"].items():
        if not (root / source).is_file() or sha256(root / source) != digest:
            raise ValueError(f"panel lock hash mismatch: {source} changed since the lock")
    return manifest


def d3_key(salt, case_id):
    return hmac.digest(bytes.fromhex(salt), case_id.encode(), "sha256").hex()


def create_d3(root, case_ids):
    from bootstrap_execution import write_text
    import canonical as c
    from run_in_env import require_local_inputs

    root = Path(root).resolve()
    destination = root / D3_MANIFEST
    resolution = root / D3_RESOLUTION
    require_local_inputs(root, [destination, resolution])
    if destination.exists():
        raise ValueError("D3 panel is already locked")
    if not case_ids or len(set(case_ids)) != len(case_ids):
        raise ValueError("D3 panel requires distinct case IDs")
    for case_id in case_ids:
        if not re.fullmatch(r"D3-[A-Za-z0-9_.-]+", case_id):
            raise ValueError("invalid D3 case ID")
        path = root / c.policy_root("canonical", "v2") / case_id / "metadata.json"
        require_local_inputs(root / "data", [path])
        metadata = json.loads(path.read_text())
        if metadata.get("dataset") != "D3" or metadata.get("case_id") != case_id:
            raise ValueError("D3 panel case identity differs from canonical metadata")
        c.require_policy("v2", metadata)
    salt = secrets.token_hex(32)
    local = {"salt": salt, "cases_by_key": {d3_key(salt, case_id): case_id for case_id in sorted(case_ids)}}
    resolution.parent.mkdir(parents=True, exist_ok=True)
    write_text(resolution, json.dumps(local, indent=2, sort_keys=True) + "\n")
    manifest = {"schema_version": 1, "included_count": len(case_ids), "resolution_sha256": sha256(resolution)}
    manifest["panel_sha256"] = panel_hash(manifest)
    write_text(destination, json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return manifest


def load_lock(root, panel=None):
    root = Path(root).resolve()
    if panel != "d3":
        path = root / MANIFEST
        if not path.is_file():
            raise ValueError("no panel lock: run evaluation_panels.py create first")
        return verify(json.loads(path.read_text()), root)
    from run_in_env import require_local_inputs

    path, resolution = root / D3_MANIFEST, root / D3_RESOLUTION
    require_local_inputs(root, [path, resolution])
    if not path.is_file() or not resolution.is_file():
        raise ValueError("no locked D3 panel or local resolution file")
    manifest = json.loads(path.read_text())
    if (manifest.keys() != {"schema_version", "included_count", "resolution_sha256", "panel_sha256"}
            or manifest["schema_version"] != 1 or manifest["panel_sha256"] != panel_hash(manifest)
            or sha256(resolution) != manifest["resolution_sha256"]):
        raise ValueError("D3 panel or resolution hash mismatch")
    local = json.loads(resolution.read_text())
    cases = local["cases_by_key"]
    if (not cases or len(cases) != manifest["included_count"]
            or any(not re.fullmatch(r"D3-[A-Za-z0-9_.-]+", case) or key != d3_key(local["salt"], case)
                   for key, case in cases.items())):
        raise ValueError("invalid D3 case key resolution")
    return {**manifest, "panels": {"d3": {"case_ids": sorted(cases.values())}}}


def require(case_id, *, panel=None, root=ROOT):
    """Refuse a case absent from the locked panel, or a lock whose hashes do not match.

    Runners call this before creating any execution record for a main-benchmark phase.
    """
    if str(case_id).startswith("D3-") and panel != "d3":
        raise ValueError(f"{case_id}: {D3_REFUSAL}")
    manifest = load_lock(root, panel)
    candidates = listed(manifest, panel)
    if isinstance(case_id, str) and "-biopsy-k" in case_id:
        from biopsy_subsets import locked_parent
        if locked_parent(root, case_id) in candidates:
            return manifest
    if case_id not in candidates:
        raise ValueError(f"{case_id} is not in the locked {panel or 'evaluation'} panel")
    return manifest


MAIN_PHASE = "main"
PANEL_NAMES = ("primary_grid", "uncertainty", "robustness", "d2", "d3")


def runner_guard(phase, case_id, lock_panel=None, root=None):
    """First statement of every runner's run_case: a main-benchmark phase needs a listed case."""
    if phase != MAIN_PHASE:
        if lock_panel is not None:
            raise ValueError("--panel applies only to the main-benchmark phase")
        return None
    if lock_panel not in PANEL_NAMES:
        raise ValueError(f"main-benchmark runs need --panel, one of {', '.join(PANEL_NAMES)}")
    return require(case_id, panel=lock_panel, root=ROOT if root is None else root)


def runner_main(tool, args, parser, root=None):
    """CLI path for `run_<tool>.py main --panel NAME --case ID ...`."""
    if args.phase != MAIN_PHASE:
        parser.error("--panel applies only to the main-benchmark phase")
    if not args.case:
        parser.error("main-benchmark runs need at least one --case")
    for case in args.case:
        try:
            runner_guard(args.phase, case, args.panel, root)
        except (OSError, ValueError, KeyError) as exc:
            parser.exit(2, f"panel lock refused: {exc}\n")
    import benchmark

    root = ROOT if root is None else Path(root)
    try:
        jobs = benchmark.build_plan(root, args.panel, args.case, mode=args.mode, tools=(tool,))
        result = benchmark.run(root, benchmark.write_plan(root, jobs))
    except (OSError, ValueError, KeyError) as exc:
        print(f"main benchmark refused: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return int(result["failed"] > 0)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("create", "create-d3", "check"))
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--case")
    parser.add_argument("--panel")
    parser.add_argument("--case-list", type=Path, help="ignored local JSON file listing selected D3 case IDs")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        if args.action == "create":
            if (root / MANIFEST).exists():
                raise ValueError("panel manifest already locked")
            manifest = build(root)
            (root / MANIFEST).write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
        elif args.action == "create-d3":
            from run_in_env import require_local_inputs
            if args.case_list is None:
                raise ValueError("create-d3 requires --case-list under data/")
            require_local_inputs(root / "data", [args.case_list])
            create_d3(root, json.loads(args.case_list.read_text()))
        elif args.case:
            require(args.case, panel=args.panel, root=root)
        else:
            load_lock(root, args.panel)
    except (OSError, ValueError, KeyError) as exc:
        print(f"evaluation-panels {args.action} failed: {exc}", file=sys.stderr)
        return 1
    print(f"evaluation-panels {args.action} OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
