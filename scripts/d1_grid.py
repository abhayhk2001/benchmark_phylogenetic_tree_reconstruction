#!/usr/bin/env python3
"""Declare, check and (later) generate the fresh D1 anchor-plus-OFAT grid.

The manifest is the single declaration of the grid: cells, slots, seeds, clean generator
settings and structure acceptance. Everything else is derived from it.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import amendments_panel
import run_in_env

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = Path("manifests/d1_grid.json")
SCHEMA_VERSION = 1
FAMILIES = ("pearsim", "conipher")
IMAGES = {"pearsim": "pearsim", "conipher": "tracerx-sim"}
SLOTS = 30
ATTEMPT_LIMIT = 200
ACCEPTANCE_FLOOR = 0.02
MUTATIONS_PER_CLONE = 50
ANCHOR = {"clones": 10, "samples": 4, "depth": 300, "structure": "branching"}
LEVELS = (("clones", 5), ("clones", 20), ("samples", 2), ("samples", 8), ("samples", 16),
          ("depth", 100), ("depth", 1000), ("structure", "linear"), ("structure", "broad"))
SCALABILITY = ("clones", 40)
PILOT_CELLS = ("structure-linear", "structure-broad", "clones-5")
NAMESPACES = {"grid": "d1-grid", "calibration": "d1-calibration"}
CALIBRATION = {"family": "conipher", "cell": "anchor", "tumours": 10, "namespace": NAMESPACES["calibration"]}
CLEAN = {"pearsim": {"G": 0},
         "conipher": {"fract_noise": 0, "n_noise_clones": 0, "prop_mutloss_positions": 0, "mutloss_truncal": False}}
STATISTICS = {
    "linear": "every node has at most one child",
    "branching": "at least one node has two or more children, and depth >= 3",
    "broad": "depth <= 2 and root out-degree >= 3",
}
TREE_CONVENTION = ("statistics use the generator's truth tree rooted at its unique parentless node "
                   "(Pearsim's mutation-free node 0; the CONIPHER family's truncal clone); "
                   "depth is the edge count of the longest root-to-leaf path")
MUTABLE = ("declaration_sha256", "cell_decisions")
INPUT_ROOT = Path("data/generated/d1-grid")
TRUTH_ROOT = Path("data/generated/d1-grid-truth")
# Method-input allow-lists (design D5). Everything else the generator writes is truth.
INPUT_FIELDS = {
    "pearsim": {"sim.ssm": ("id", "name", "var_reads", "total_reads", "var_read_prob"),
                "sim.params.json": ("samples",)},
    "conipher": {"input.tsv": ("CASE_ID", "SAMPLE", "CHR", "POS", "REF", "ALT", "REF_COUNT", "VAR_COUNT",
                               "DEPTH", "COPY_NUMBER_A", "COPY_NUMBER_B", "ACF", "PLOIDY", "mutation_id")},
}
STDERR_TAIL = 2000


def cell_id(factor, value):
    return f"{factor}-{value}"


def cells():
    """The 11 cells per family. Only structure cells change the statistic (design D3)."""
    declared = [{"id": "anchor", "role": "anchor", "factor": None, **ANCHOR}]
    for factor, value in LEVELS:
        declared.append({"id": cell_id(factor, value), "role": "ofat", "factor": factor, **ANCHOR, factor: value})
    factor, value = SCALABILITY
    declared.append({"id": cell_id(factor, value), "role": "scalability", "factor": factor, **ANCHOR, factor: value})
    for cell in declared:
        cell["statistic"] = cell["structure"]
    return declared


def generator_settings(family, cell):
    """Generator arguments for one cell, before any per-attempt seed."""
    if family == "pearsim":
        return {"K": cell["clones"], "S": cell["samples"], "T": cell["depth"],
                "M": MUTATIONS_PER_CLONE * cell["clones"], **CLEAN["pearsim"]}
    if family == "conipher":
        return {"n_nodes": cell["clones"], "n_samples": cell["samples"], "coverage": cell["depth"],
                **CLEAN["conipher"]}
    raise ValueError(f"unknown family: {family}")


SEED_FORMAT = "<namespace>|<family>|<cell>|<slot>|<attempt>"
SEED_SOURCES = ("manifests/phyclone_panel.json", "manifests/conipher_panel.json",
                "manifests/pairtree_orchard_panel.json", "manifests/fastbe_panel.json",
                "manifests/qualification_amendments.json", "manifests/input_policy_v2.json")


def seed_keys():
    """Every seed key in declared order: grid, then calibration (design D1)."""
    for family in FAMILIES:
        for cell in cells():
            for slot in range(SLOTS):
                for attempt in range(ATTEMPT_LIMIT):
                    yield (NAMESPACES["grid"], family, cell["id"], slot, attempt)
    for slot in range(CALIBRATION["tumours"]):
        for attempt in range(ATTEMPT_LIMIT):
            yield (CALIBRATION["namespace"], CALIBRATION["family"], CALIBRATION["cell"], slot, attempt)


def raw_seed(key, rehash=0):
    text = "|".join(map(str, key)) + (f"|r{rehash}" if rehash else "")
    return int(hashlib.sha256(text.encode()).hexdigest()[:8], 16)


def manifest_seeds(value, under=False):
    """Integers under any seed-like key; bundle indices are swept in too, conservatively."""
    if isinstance(value, dict):
        for key, item in value.items():
            yield from manifest_seeds(item, under or "seed" in key.lower() or key == "rng")
    elif isinstance(value, list):
        for item in value:
            yield from manifest_seeds(item, under)
    elif under and type(value) is int:
        yield value


def reserved_seeds(root=ROOT):
    root = Path(root)
    return {seed for source in SEED_SOURCES for seed in manifest_seeds(json.loads((root / source).read_text()))}


def seed_table(reserved):
    """32-bit seeds, unique in declared order; a taken seed is re-hashed with |r1, |r2, ..."""
    taken, table = set(reserved), {}
    for key in seed_keys():
        rehash = 0
        while (seed := raw_seed(key, rehash)) in taken:
            rehash += 1
        taken.add(seed)
        table[key] = seed
    return table


def canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def declaration_hash(manifest):
    declared = {key: value for key, value in manifest.items() if key not in MUTABLE}
    return hashlib.sha256(canonical_json(declared).encode()).hexdigest()


def image_identity(root, name):
    lock = json.loads((Path(root) / "envs" / name / "lock/image.json").read_text())
    return {"tag": lock["tag"], "image_id": lock["image_id"], "redistributable":
            lock["labels"].get("bench.redistributable") == "true"}


def table_hash(table):
    return hashlib.sha256(canonical_json([[*key, seed] for key, seed in table.items()]).encode()).hexdigest()


def source_hashes(root):
    return {source: hashlib.sha256((Path(root) / source).read_bytes()).hexdigest() for source in SEED_SOURCES}


def build(root=ROOT, images=None, reserved=None):
    root = Path(root)
    reserved = sorted(reserved_seeds(root) if reserved is None else reserved)
    images = images or {family: image_identity(root, IMAGES[family]) for family in FAMILIES}
    if set(images) != set(FAMILIES):
        raise ValueError("an image identity is needed for every family")
    declared = cells()
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "id": "d1-grid-v1",
        "families": {family: {
            "image": images[family],
            "clean_settings": CLEAN[family],
            "cells": {cell["id"]: generator_settings(family, cell) for cell in declared},
            **({"mutations_per_clone": MUTATIONS_PER_CLONE} if family == "pearsim" else
               {"empirical_draws": "TRACERx_data.tsv, ungrouped (docs/d1_grid.md)"}),
        } for family in FAMILIES},
        "anchor": ANCHOR,
        "cells": declared,
        "slots": SLOTS,
        "prefix_rule": "the full-benchmark panel for N is slots 0..N-1 of each supported cell",
        "structure": {"statistics": STATISTICS, "tree_convention": TREE_CONVENTION,
                      "attempt_limit": ATTEMPT_LIMIT, "acceptance_floor": ACCEPTANCE_FLOOR,
                      "pilot_cells": list(PILOT_CELLS)},
        "calibration": CALIBRATION,
        "seed_rule": {"format": SEED_FORMAT, "namespaces": NAMESPACES,
                      "digest": "first 8 hex digits of sha256 of the key, as an integer (32 bits)",
                      "order": "families, then cells, slots and attempts in declared order; then the calibration block",
                      "collision": "a seed already taken, or reserved by an earlier manifest, is re-hashed "
                                   "with the suffix |r1, |r2, ... until unused",
                      "reserved_sources": source_hashes(root),
                      "reserved_seeds": reserved,
                      "table_sha256": table_hash(seed_table(set(reserved)))},
        "cell_decisions": {},
    }
    manifest["declaration_sha256"] = declaration_hash(manifest)
    return manifest


def seeds(manifest):
    """The frozen seed table, recomputed from the manifest alone."""
    return seed_table(set(manifest["seed_rule"]["reserved_seeds"]))


def check(manifest, root=ROOT):
    """Refuse a stale hash, an edited or undeclared cell, or a seed collision."""
    root = Path(root)
    if manifest.get("declaration_sha256") != declaration_hash(manifest):
        raise ValueError("stale manifest hash: the declaration changed without a new hash")
    if set(manifest.get("families", {})) != set(FAMILIES):
        raise ValueError("undeclared or missing generator family")
    expected = build(root, images={family: manifest["families"][family]["image"] for family in FAMILIES},
                     reserved=manifest["seed_rule"]["reserved_seeds"])
    declared = [cell["id"] for cell in expected["cells"]]
    if ([cell["id"] for cell in manifest["cells"]] != declared
            or any(list(manifest["families"][family]["cells"]) != declared for family in FAMILIES)):
        raise ValueError("undeclared or missing grid cell")
    decisions = manifest.get("cell_decisions", {})
    if set(decisions) - set(FAMILIES) or any(set(cells) - set(declared) for cells in decisions.values()):
        raise ValueError("decision recorded for an undeclared grid cell")
    for key in expected:
        if key not in MUTABLE and key != "seed_rule" and manifest.get(key) != expected[key]:
            raise ValueError(f"grid declaration differs from the code ({key}): an edited factor value or setting")
    table = seeds(manifest)
    values = list(table.values())
    if (manifest["seed_rule"]["table_sha256"] != table_hash(table) or len(set(values)) != len(values)
            or reserved_seeds(root) & set(values)):
        raise ValueError("seed collision: a grid seed repeats or is reserved by another manifest")
    if {k: v for k, v in manifest["seed_rule"].items() if k != "reserved_sources"} != {
            k: v for k, v in expected["seed_rule"].items() if k != "reserved_sources"}:
        raise ValueError("grid declaration differs from the code (seed_rule)")
    return table


def write(manifest, path):
    amendments_panel.write_record(Path(path), manifest)


def read(path):
    return json.loads(Path(path).read_text())


# Structure statistics (design D3).

def children_of(parents):
    """Children map and unique root from a child -> parent map (root maps to None)."""
    roots = [node for node, parent in parents.items() if parent is None]
    if len(roots) != 1:
        raise ValueError("a truth tree must have exactly one root")
    children = {node: [] for node in parents}
    for node, parent in parents.items():
        if parent is not None:
            if parent not in children:
                raise ValueError(f"edge from unknown parent {parent}")
            children[parent].append(node)
    root = roots[0]
    seen, stack = set(), [root]
    while stack:
        node = stack.pop()
        seen.add(node)
        stack.extend(children[node])
    if seen != set(parents):
        raise ValueError("truth tree is disconnected or cyclic")
    return children, root


def shape(parents):
    children, root = children_of(parents)
    depth, stack = 0, [(root, 0)]
    while stack:
        node, level = stack.pop()
        depth = max(depth, level)
        stack.extend((child, level + 1) for child in children[node])
    return {"depth": depth, "root_out_degree": len(children[root]),
            "max_out_degree": max(len(value) for value in children.values()), "nodes": len(parents)}


def satisfies(statistic, parents):
    s = shape(parents)
    if statistic == "linear":
        return s["max_out_degree"] <= 1
    if statistic == "branching":
        return s["max_out_degree"] >= 2 and s["depth"] >= 3
    if statistic == "broad":
        return s["depth"] <= 2 and s["root_out_degree"] >= 3
    raise ValueError(f"unknown structure statistic: {statistic}")


def node_link_parents(tree):
    """Archived or generated node-link `tree.json` as a child -> parent map.

    Node -1 is the archive's noise group, not a clone (as in reference_pairs.reference_tree).
    """
    parents = {str(node["id"]): None for node in tree["nodes"] if str(node["id"]) != "-1"}
    for edge in tree["edges"]:
        child = str(edge["child"])
        if child not in parents or parents[child] is not None:
            raise ValueError("edge to an unknown node or a node with two parents")
        parents[child] = str(edge["parent"])
    return parents


# Generation (design D3, D5).

def tumour_id(family, cell, slot, namespace="d1-grid"):
    prefix = "d1g" if namespace == NAMESPACES["grid"] else "d1c"
    return f"{prefix}-{family}-{cell}-{slot:02d}"


def case_id(tumour):
    """Canonical case identifier of a fresh tumour (reference and scoring code require a D1- prefix)."""
    return f"D1-{tumour}"


def attempt_command(family, settings, seed, name):
    """Container command for one attempt; every output lands under /out."""
    if family == "pearsim":
        flags = " ".join(f"-{key} {settings[key]}" for key in ("K", "S", "T", "M", "G"))
        return ["sh", "-c", f"python3 /opt/pearsim/make_simulated_data.py --seed {seed} --write-clusters {flags} "
                "/out/sim.truth.pickle /out/sim.params.json /out/sim.ssm && "
                "python3 /opt/pearsim-grid/pearsim_truth.py /out/sim.truth.pickle /out/tree.json"]
    return ["python3", "/opt/tracerx-sim/scripts/simulate_grid.py", "--seed", str(seed), "--name", name,
            "--n-nodes", str(settings["n_nodes"]), "--n-samples", str(settings["n_samples"]),
            "--coverage", str(settings["coverage"]), "--out", "/out/sim"]


def truth_parents(family, out, name):
    if family == "pearsim":
        return node_link_parents(json.loads((out / "tree.json").read_text()))
    parents = {}
    with (out / "sim" / name / f"{name}_treeedges.tsv").open(newline="") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            if row["Truncal"] == "Yes":  # germline -> truncal clone; the truncal clone is the root
                parents.setdefault(row["Child"], None)
                continue
            parents[row["Child"]] = row["Parent"]
            parents.setdefault(row["Parent"], None)
    return parents


def read_tsv(path):
    with Path(path).open(newline="") as fh:
        rows = list(csv.DictReader(fh, delimiter="\t"))
    return [{key: value for key, value in row.items() if key != ""} for row in rows]


def write_tsv(path, fields, rows):
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=fields, delimiter="\t", lineterminator="\n", extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    Path(path).write_text(buffer.getvalue())


def split_outputs(family, out, name, inputs, truth):
    """Write allow-listed method inputs and move every generator output to the truth root."""
    inputs.mkdir(parents=True)
    truth.mkdir(parents=True)
    if family == "pearsim":
        params = json.loads((out / "sim.params.json").read_text())
        (inputs / "sim.params.json").write_text(json.dumps({"samples": params["samples"]}, indent=2) + "\n")
        ssm = read_tsv(out / "sim.ssm")
        write_tsv(inputs / "sim.ssm", INPUT_FIELDS["pearsim"]["sim.ssm"], ssm)
        sources = [out / "sim.truth.pickle", out / "sim.params.json", out / "sim.ssm", out / "tree.json"]
    else:
        directory = out / "sim" / name
        full = read_tsv(directory / f"{name}.tsv")
        for row in full:
            row["mutation_id"] = f"s{row['VAR_POS']}"
        tx = {(row["SAMPLE"], row["CHR"], row["POS"]): row for row in read_tsv(directory / f"{name}_TX.tsv")}
        rows = []
        for row in full:
            source = tx[row["SAMPLE"], row["CHR"], row["POS"]]
            rows.append({**{key: source[key] for key in ("SAMPLE", "CHR", "POS", "REF", "ALT", "REF_COUNT", "VAR_COUNT",
                        "DEPTH", "COPY_NUMBER_A", "COPY_NUMBER_B", "ACF", "PLOIDY")},
                         "CASE_ID": source["PATIENT"], "mutation_id": row["mutation_id"]})
        write_tsv(inputs / "input.tsv", INPUT_FIELDS["conipher"]["input.tsv"], rows)
        write_tsv(truth / f"{name}_full_truth_with_mut_id.tsv", [*full[0]], full)
        snvs = {}
        for row in full:
            if row["SAMPLE"] == full[0]["SAMPLE"]:
                snvs.setdefault(row["CLUSTER"], []).append(row["mutation_id"])
        parents = truth_parents(family, out, name)
        tree = {"directed": True, "multigraph": False, "graph": {"Method_Name": "Ground-Truth"},
                "nodes": [{"snvs": snvs.get(node, []), "id": int(node)} for node in parents],
                "edges": [{"parent": int(parent), "child": int(child)} for child, parent in parents.items() if parent]}
        (truth / "tree.json").write_text(json.dumps(tree) + "\n")
        sources = sorted(directory.iterdir())
    for source in sources:
        shutil.move(str(source), truth / source.name)
    check_inputs(family, inputs)


def check_inputs(family, inputs):
    """The allow-list: exactly the declared files, and in each only the declared fields."""
    allowed = INPUT_FIELDS[family]
    present = sorted(path.name for path in Path(inputs).iterdir())
    if present != sorted(allowed):
        raise ValueError(f"method-input files differ from the allow-list: {present}")
    for name, fields in allowed.items():
        path = Path(inputs) / name
        if name.endswith(".json"):
            found = tuple(json.loads(path.read_text()))
        else:
            found = tuple(path.read_text().split("\n", 1)[0].split("\t"))
        if found != fields:
            raise ValueError(f"{name}: fields outside the allow-list: {sorted(set(found) - set(fields))}")


def container_runner(root, timeout=None):
    """Run one attempt through the pinned image with an execution record under runs/."""
    def run(family, command, seed, run_id):
        argv = [sys.executable, "-I", str(Path(root) / "scripts/run_in_env.py"), "--image", IMAGES[family],
                "--run-id", run_id, "--seed", str(seed), "--force", *(["--timeout", str(timeout)] if timeout else []),
                "--", *command]
        completed = subprocess.run(argv, capture_output=True, text=True, check=False)
        record = Path(root) / "runs" / run_id
        stderr = record / "meta/stderr.log"
        return {"exit_status": completed.returncode, "out": record / "out",
                "stderr_tail": (stderr.read_text(errors="replace") if stderr.exists() else completed.stderr)[-STDERR_TAIL:],
                "execution_record": str((record / "execution.json").relative_to(root))}
    return run


def archive_image_id(tag):
    """The image ID that a run of `tag` would use: its `docker save` archive, checked against its SIF.

    None when the archive is missing; a SIF built from another image or changed since it was built
    raises run_in_env's error.
    """
    short = tag.split("/")[-1].split(":")[0]
    archives = os.environ.get("BENCH_IMAGE_ARCHIVES")
    archive = Path(archives) / f"{short}.tar" if archives else None
    if archive is None or not archive.is_file():
        return None
    image_id = run_in_env.archive_identity(archive)["Id"]
    run_in_env.sif_image(short, image_id)
    return image_id


def refuse_stale(manifest, root, image_id):
    check(manifest, root)
    if manifest["declaration_sha256"] != read(Path(root) / MANIFEST)["declaration_sha256"]:
        raise ValueError("grid manifest hash differs from the frozen manifest")
    for family in FAMILIES:
        image = manifest["families"][family]["image"]
        if image_id(image["tag"]) != image["image_id"]:
            raise ValueError(f"{family}: pinned image digest differs from the grid manifest")


def generate_slot(manifest, family, cell, slot, *, root=ROOT, runner=None, image_id=archive_image_id,
                  namespace=NAMESPACES["grid"], table=None):
    """Attempt loop for one slot: run, apply the cell statistic, split or retry with the next seed."""
    root = Path(root)
    refuse_stale(manifest, root, image_id)
    runner = runner or container_runner(root)
    table = table or seeds(manifest)
    statistic = next(c for c in manifest["cells"] if c["id"] == cell)["statistic"]
    settings = manifest["families"][family]["cells"][cell]
    name = tumour_id(family, cell, slot, namespace)
    inputs, truth = slot_dirs(root, family, cell, slot, namespace)
    if inputs.exists() or truth.exists():
        raise ValueError(f"{name}: slot output already exists; refusing overwrite")
    record = {"tumour_id": name, "family": family, "cell": cell, "slot": slot, "namespace": namespace,
              "statistic": statistic, "settings": settings, "attempts": [], "status": None}
    for attempt in range(manifest["structure"]["attempt_limit"]):
        seed = table[(namespace, family, cell, slot, attempt)]
        outcome = runner(family, attempt_command(family, settings, seed, name), seed, f"{name}-a{attempt:03d}")
        entry = {"attempt": attempt, "seed": seed, "exit_status": outcome["exit_status"],
                 "execution_record": outcome.get("execution_record")}
        if outcome["exit_status"] != 0:
            record["attempts"].append({**entry, "outcome": "generator_failure", "stderr_tail": outcome["stderr_tail"]})
            continue
        try:
            parents = truth_parents(family, outcome["out"], name)
            entry["shape"] = shape(parents)
        except (OSError, ValueError, KeyError) as exc:
            record["attempts"].append({**entry, "outcome": "generator_failure", "stderr_tail": f"unreadable truth tree: {exc}"})
            continue
        if not satisfies(statistic, parents):
            record["attempts"].append({**entry, "outcome": "rejected"})
            shutil.rmtree(outcome["out"], ignore_errors=True)
            continue
        split_outputs(family, outcome["out"], name, inputs, truth)
        record["attempts"].append({**entry, "outcome": "accepted"})
        record.update(status="validated", seed=seed, accepted_attempt=attempt)
        break
    else:
        record["status"] = "attempts_exhausted"
        truth.mkdir(parents=True)
    used = len(record["attempts"])
    record.update(attempts_used=used, acceptance_rate=(1 / used) if record["status"] == "validated" else 0.0,
                  generator_failures=sum(a["outcome"] == "generator_failure" for a in record["attempts"]),
                  manifest_sha256=manifest["declaration_sha256"])
    amendments_panel.write_record(truth / "generation.json", record)
    return record


UNSUPPORTED_ROOT = Path("data/generated/d1-grid-unsupported")


def slot_dirs(root, family, cell, slot, namespace=NAMESPACES["grid"]):
    relative = Path(family) / cell / f"{slot:02d}"
    if namespace == NAMESPACES["calibration"]:
        relative = Path("calibration") / relative
    return Path(root) / INPUT_ROOT / relative, Path(root) / TRUTH_ROOT / relative


def slot_record(root, family, cell, slot, namespace=NAMESPACES["grid"]):
    path = slot_dirs(root, family, cell, slot, namespace)[1] / "generation.json"
    return json.loads(path.read_text()) if path.is_file() else None


def generate_cell(manifest, family, cell, *, root=ROOT, runner=None, image_id=archive_image_id, log=print,
                  namespace=NAMESPACES["grid"]):
    """Every slot of one cell, resuming after the last finished slot (seeds are deterministic)."""
    table = seeds(manifest)
    records = []
    slots = manifest["calibration"]["tumours"] if namespace == NAMESPACES["calibration"] else manifest["slots"]
    for slot in range(slots):
        record = slot_record(root, family, cell, slot, namespace)
        if record is None:
            record = generate_slot(manifest, family, cell, slot, root=root, runner=runner, image_id=image_id,
                                   namespace=namespace, table=table)
        log(f"{record['tumour_id']}: {record['status']} after {record['attempts_used']} attempt(s)")
        records.append(record)
    return records


def cell_decision(manifest, records):
    """Pilot decision: the cell's acceptance rate over all its slots against the declared floor."""
    attempts = sum(record["attempts_used"] for record in records)
    accepted = sum(record["status"] == "validated" for record in records)
    rate = accepted / attempts if attempts else 0.0
    floor = manifest["structure"]["acceptance_floor"]
    return {"decision": "supported" if rate >= floor else "unsupported", "acceptance_rate": rate,
            "accepted_slots": accepted, "slots": len(records), "attempts": attempts, "floor": floor,
            "generator_failures": sum(record["generator_failures"] for record in records)}


def pilot(root=ROOT, *, runner=None, image_id=archive_image_id, families=FAMILIES, log=print):
    """Structure pilot (task 3.3): all slots of every pilot cell, then a recorded decision per cell.

    An unsupported cell's generated slots are moved (never deleted) to the unsupported root, so no
    tumour is placed in it.
    """
    root = Path(root)
    manifest = read(root / MANIFEST)
    for family in families:
        for cell in manifest["structure"]["pilot_cells"]:
            if cell in manifest["cell_decisions"].get(family, {}):
                continue
            decision = cell_decision(manifest, generate_cell(manifest, family, cell, root=root, runner=runner,
                                                             image_id=image_id, log=log))
            if decision["decision"] == "unsupported":
                for kind, base in (("inputs", INPUT_ROOT), ("truth", TRUTH_ROOT)):
                    source = root / base / family / cell
                    if source.exists():
                        target = root / UNSUPPORTED_ROOT / kind / family / cell
                        if target.exists():
                            raise ValueError(f"{target} already exists; refusing to overwrite")
                        target.parent.mkdir(parents=True, exist_ok=True)
                        shutil.move(str(source), target)
            manifest = read(root / MANIFEST)
            manifest["cell_decisions"].setdefault(family, {})[cell] = decision
            check(manifest, root)
            write(manifest, root / MANIFEST)
            log(f"{family} {cell}: {decision['decision']} (rate {decision['acceptance_rate']:.4f})")
    return manifest["cell_decisions"]


def generate(family, cell, root=ROOT, *, runner=None, image_id=archive_image_id, log=print):
    """Generate a non-pilot cell (tasks 3.4, 3.5), only after every pilot decision is recorded."""
    root = Path(root)
    manifest = read(root / MANIFEST)
    pending = [(f, c) for f in FAMILIES for c in manifest["structure"]["pilot_cells"]
               if c not in manifest["cell_decisions"].get(f, {})]
    if pending:
        raise ValueError(f"pilot decisions are not all recorded yet: {pending}")
    if cell in manifest["structure"]["pilot_cells"]:
        raise ValueError(f"{cell} is a pilot cell; it is generated by the pilot")
    if cell not in manifest["families"][family]["cells"]:
        raise ValueError(f"undeclared grid cell: {cell}")
    return generate_cell(manifest, family, cell, root=root, runner=runner, image_id=image_id, log=log)


# Estimator diagnostic (design D6). Inputs only: no method output is read.

DIAGNOSTIC_SPLITS = ("all", "clonal", "subclonal", "major_cn_1", "major_cn_gt_1", "subclonal_major_cn_gt_1")
AGREEMENT_FLOOR = 0.8
CLONAL_TOLERANCE = 1e-9


def _splits(row):
    clonal = row["truth_ccf"] >= 1 - CLONAL_TOLERANCE
    amplified = row["major_cn"] > 1
    return {"all": True, "clonal": clonal, "subclonal": not clonal, "major_cn_1": not amplified,
            "major_cn_gt_1": amplified, "subclonal_major_cn_gt_1": amplified and not clonal}


def estimator_diagnostic(rows):
    """Score v2 and one-copy estimates of m and CCF against truth for each observation with reads.

    Each row is a canonical v2 observation plus ``truth_m`` (MUT_CN) and ``truth_ccf`` (TRUE_CCF).
    Observations either estimator cannot estimate are counted, never scored.
    """
    import derived_inputs

    totals = {name: {split: {"observations": 0, "m_agree": 0, "ccf_error": 0.0} for split in DIAGNOSTIC_SPLITS}
              for name in ("v2", "one_copy")}
    excluded, fractional = {}, 0
    for row in rows:
        v2 = derived_inputs.estimate_multiplicity(row)
        if v2["reason"]:
            excluded[v2["reason"]] = excluded.get(v2["reason"], 0) + 1
            continue
        one = derived_inputs.estimate(row)
        fractional += bool(row.get("truth_m_fractional"))
        estimates = {"v2": (v2["m"], v2["ccf_obs"]), "one_copy": (1, one["ccf_obs"])}
        for split, member in _splits(row).items():
            if not member:
                continue
            for name, (m, ccf) in estimates.items():
                cell = totals[name][split]
                cell["observations"] += 1
                cell["m_agree"] += m == row["truth_m"]
                cell["ccf_error"] += abs(ccf - row["truth_ccf"])
    result = {name: {split: {"observations": cell["observations"],
                             "m_agreement": cell["m_agree"] / cell["observations"] if cell["observations"] else None,
                             "ccf_mae": cell["ccf_error"] / cell["observations"] if cell["observations"] else None}
                     for split, cell in splits.items()}
              for name, splits in totals.items()}
    return {"estimators": result, "excluded_by_reason": dict(sorted(excluded.items())),
            "truth_m_rule": "nearest integer of MUT_CN (at least 1)", "fractional_truth_m_observations": fractional,
            "escalation": escalation(result)}


def escalation(estimators):
    """Prespecified rule: escalate if v2 CCF MAE exceeds one-copy on subclonal amplified observations,
    or if v2 m agreement is below 0.8. Escalation only records a finding; the frozen policy is unchanged."""
    v2, one = estimators["v2"], estimators["one_copy"]
    target = "subclonal_major_cn_gt_1"
    if v2[target]["observations"]:
        mae = {"evaluable": True, "v2": v2[target]["ccf_mae"], "one_copy": one[target]["ccf_mae"],
               "triggered": v2[target]["ccf_mae"] > one[target]["ccf_mae"]}
    else:
        mae = {"evaluable": False, "v2": None, "one_copy": None, "triggered": False}
    agreement = v2["all"]["m_agreement"]
    floor = {"evaluable": agreement is not None, "v2": agreement, "floor": AGREEMENT_FLOOR,
             "triggered": agreement is not None and agreement < AGREEMENT_FLOOR}
    escalate = mae["triggered"] or floor["triggered"]
    return {"subclonal_amplified_ccf_mae": mae, "m_agreement_floor": floor, "escalate": escalate,
            "finding": ("propose a per-mutation-m sensitivity for the settings freeze; input policy v2 unchanged"
                        if escalate else None)}


def diagnostic_rows(observations, truth_rows):
    """Join canonical observations with truth MUT_CN and TRUE_CCF on (mutation_id, sample)."""
    truth = {}
    for row in truth_rows:
        key = row["mutation_id"], row["SAMPLE"]
        if key in truth:
            raise ValueError(f"duplicate truth observation {key}")
        mut_cn = float(row["MUT_CN"])
        # Subclonal CN makes MUT_CN fractional; compare with its nearest integer (as v2 does for CN).
        truth[key] = {"truth_m": max(1, math.floor(mut_cn + 0.5)), "truth_m_fractional": mut_cn != round(mut_cn),
                      "truth_ccf": float(row["TRUE_CCF"])}
    rows = []
    for observation in observations:
        if observation["status"] != "measured":
            continue
        key = observation["mutation_id"], observation["sample_id"]
        if key not in truth:
            raise ValueError(f"observation {key} has no truth row")
        rows.append({**observation, **truth[key]})
    return rows


def calibration_diagnostic(root=ROOT):
    """Run the diagnostic over the validated calibration block only (never a panel tumour)."""
    import canonical

    root = Path(root)
    base = root / TRUTH_ROOT / "calibration" / CALIBRATION["family"] / CALIBRATION["cell"]
    rows, tumours = [], []
    for slot in range(CALIBRATION["tumours"]):
        truth = base / f"{slot:02d}"
        name = tumour_id(CALIBRATION["family"], CALIBRATION["cell"], slot, CALIBRATION["namespace"])
        if json.loads((truth / "generation.json").read_text())["status"] != "validated":
            continue
        _, observations = canonical.read_case(root / "data/canonical-v2" / case_id(name))
        rows += diagnostic_rows(observations, read_tsv(truth / f"{name}_full_truth_with_mut_id.tsv"))
        tumours.append(name)
    if not tumours:
        raise ValueError("no validated calibration tumour; generate and load d1-calibration first")
    return {"tumours": tumours, **estimator_diagnostic(rows)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("create", "check", "pilot", "generate", "calibrate", "report"))
    parser.add_argument("--family", choices=FAMILIES)
    parser.add_argument("--cell")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        if args.action == "create":
            if (root / MANIFEST).exists():
                raise ValueError("manifest already frozen")
            manifest = build(root)
            check(manifest, root)
            write(manifest, root / MANIFEST)
        elif args.action == "check":
            check(read(root / MANIFEST), root)
        elif args.action == "pilot":
            pilot(root, families=(args.family,) if args.family else FAMILIES)
        elif args.action == "generate":
            if not (args.family and args.cell):
                raise ValueError("generate needs --family and --cell")
            generate(args.family, args.cell, root)
        elif args.action == "calibrate":
            manifest = read(root / MANIFEST)
            check(manifest, root)
            block = manifest["calibration"]
            records = generate_cell(manifest, block["family"], block["cell"], root=root, namespace=block["namespace"])
            if any(record["status"] != "validated" for record in records):
                raise ValueError("not every calibration slot validated")
        else:
            check(read(root / MANIFEST), root)
            print(json.dumps(calibration_diagnostic(root), indent=2, sort_keys=True))
    except (OSError, ValueError, KeyError) as exc:
        print(f"d1-grid {args.action} failed: {exc}", file=sys.stderr)
        return 1
    print(f"d1-grid {args.action} OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
