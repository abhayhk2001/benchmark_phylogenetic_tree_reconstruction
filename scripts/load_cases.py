#!/usr/bin/env python3
"""Load prespecified D1/D2 inputs into canonical cases; keep truth separate.

  python3 -I scripts/load_cases.py [--case PANEL_ID ...]
"""
from __future__ import annotations

import argparse
import csv
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import canonical
import d1_grid
import phyclone_panel

ROOT = Path(__file__).resolve().parent.parent
MISSING = {"", "NA", "NaN", "nan", "None"}
CN_POLICIES = ("nearest_integer", "exclude_fractional")
FRESH_SOURCE = "d1-grid"
FRESH_UNITS = {"pearsim": "d1-grid-pearsim", "conipher": "d1-grid-conipher"}
FRESH_INPUTS = {"pearsim": (("pairtree", "sim.ssm"), ("pairtree", "sim.params.json")),
                "conipher": (("conipher", "input.tsv"),)}


def integer(value, context):
    try:
        number = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError(f"{context}: invalid integer {value!r}") from exc
    if not number.is_finite() or number != number.to_integral_value():
        raise ValueError(f"{context}: fractional or nonfinite integer {value!r}; never round")
    return int(number)


def input_path(entry, root, method, filename=None):
    matches = [item for item in entry["source_files"] if item["method"] == method
               and (filename is None or Path(item["relative_path"]).name == filename)]
    if len(matches) != 1:
        raise ValueError(f"{entry['panel_id']}: expected one {method}/{filename or '*'} input")
    return source_root(entry, root) / matches[0]["relative_path"]


def source_root(entry, root):
    """Archived inputs live under data/extracted/<collection>; fresh grid inputs declare their own root."""
    return Path(root) / entry.get("source_root", f"data/extracted/{entry['collection']}")


def source_name(path, root):
    return path.relative_to(root).as_posix()


def base_row(entry, mutation, sample, source, row):
    return {"dataset": entry["collection"], "case_id": entry["panel_id"],
            "patient_id": entry.get("patient", entry["case"]), "tumour_id": entry["case"],
            "mutation_id": mutation, "sample_id": sample, "ref_allele": None, "alt_allele": None,
            "status": "measured", "eligibility_reasons": [], "provenance": {"source": source, "row": row}}


def coordinates(path, root):
    """Coordinate fields only: never consume CCF, cluster, or mutation-copy columns."""
    result = {}
    with path.open(newline="") as fh:
        for index, row in enumerate(csv.DictReader(fh, delimiter="\t"), 2):
            mutation = row["mutation_id"]
            value = (row["CHR"], integer(row["POS"], f"{path.name}:{index}:POS"), row["REF"], row["ALT"])
            if mutation in result and result[mutation] != value:
                raise ValueError(f"{source_name(path, root)}:{index}: conflicting mutation coordinates for {mutation}")
            result[mutation] = value
    return result


def pearsim(entry, root):
    path = input_path(entry, root, "pairtree", "corrected_ssms.tsv")
    params_path = input_path(entry, root, "pairtree", "rem_garb_params_corrected.json")
    params = json.loads(params_path.read_text())
    source_samples = params["samples"]
    if source_samples != entry["source_samples"]:
        raise ValueError(f"{entry['panel_id']}: Pairtree and PhyClone sample metadata disagree")
    selected = [(index, sample) for index, sample in enumerate(source_samples) if sample in entry["selected_samples"]]
    coord_path = input_path(entry, root, "conipher")
    coord = coordinates(coord_path, root)
    source = source_name(path, root)
    observations = []
    with path.open(newline="") as fh:
        for line, row in enumerate(csv.DictReader(fh, delimiter="\t"), 2):
            mutation = row["name"]
            alt, depth, omega = (row[field].split(",") for field in ("var_reads", "total_reads", "var_read_prob"))
            if not all(len(values) == len(source_samples) for values in (alt, depth, omega)):
                raise ValueError(f"{entry['panel_id']}/{mutation}: sample vector length mismatch")
            if any(Decimal(value.strip()) != Decimal("0.5") for value in omega):
                raise ValueError(f"{entry['panel_id']}/{mutation}: Pearsim omega must be 0.5 in every source sample")
            if mutation not in coord:
                raise ValueError(f"{entry['panel_id']}/{mutation}: synthetic coordinates missing")
            chrom, position, ref_allele, alt_allele = coord[mutation]
            expected_position = integer(mutation.removeprefix("S_"), f"{mutation}: synthetic coordinate")
            if position != expected_position:
                raise ValueError(f"{mutation}: coordinate does not equal synthetic mutation index")
            for index, sample in selected:
                record = base_row(entry, mutation, sample, source, line)
                alt_count = integer(alt[index].strip(), f"{mutation}/{sample}:alt_counts")
                total = integer(depth[index].strip(), f"{mutation}/{sample}:depth")
                record.update(chrom=chrom, position=position, ref_allele=ref_allele, alt_allele=alt_allele,
                              alt_counts=alt_count, ref_counts=total - alt_count, depth=total,
                              purity=1.0, major_cn=1, minor_cn=1, normal_cn=2)
                observations.append(record)
    return observations, {
        "counts": (source_name(path, root), "name is permanent mutation ID; split sample vectors using params.samples; ref=total_reads-var_reads"),
        "coordinates": (source_name(coord_path, root), "synthetic chromosome and alleles; POS must equal permanent mutation index"),
        "cn": (source_name(path, root), "after every source omega=0.5 is checked, diploid major=minor=1 and normal=2"),
        "purity": (source_name(path, root), "purity=1.0 conditional on verified diploid omega=0.5 mapping"),
        "samples": (source_name(params_path, root), "params.samples vector order; retain only manifest-selected samples"),
    }


def project_cn(record, row, context, fields):
    original = {field: row[field] for field in fields}
    alleles = []
    for field, raw in original.items():
        try:
            value = Decimal(str(raw))
        except InvalidOperation as exc:
            raise ValueError(f"{context}:{field}: invalid copy number {raw!r}") from exc
        if not value.is_finite() or value < 0:
            raise ValueError(f"{context}:{field}: copy number must be finite and nonnegative: {raw!r}")
        alleles.append(value)
    # Round half up for nonnegative decimals, without first rounding their sum with 0.5.
    projected = [int(value.to_integral_value(rounding=ROUND_HALF_UP)) for value in alleles]
    if alleles != projected:
        record["provenance"].update(cn_projection="nearest_integer", original_cn_values=original)
        if not any(projected):
            record["eligibility_reasons"].append("zero_total_cn")
    return max(projected), min(projected)


def native_table(entry, root, cn_policy):
    fscrp = entry["unit"] == "FS-CRP_Loss"
    path = input_path(entry, root, "phyclone_outliers", "data.tsv") if fscrp else input_path(entry, root, "conipher")
    source = source_name(path, root)
    observations = []
    with path.open(newline="") as fh:
        for line, row in enumerate(csv.DictReader(fh, delimiter="\t"), 2):
            raw_sample = row["sample_id"] if fscrp else row["SAMPLE"]
            sample = raw_sample.removeprefix("PREFIX_") if entry["collection"] == "D2" else raw_sample
            if sample not in entry["source_samples"]:
                raise ValueError(f"{entry['panel_id']}: unknown sample {sample}")
            mutation = row["mutation_id"]
            context = f"{entry['panel_id']}/{mutation}/{sample}"
            record = base_row(entry, mutation, sample, source, line)
            if fscrp:
                chrom, position = row["chrom"], row["coord"]
                ref, alt, depth = row["ref_counts"], row["alt_counts"], None
                major, minor, normal = row["major_cn"], row["minor_cn"], row["normal_cn"]
                if cn_policy == "nearest_integer":
                    major, minor = project_cn(record, row, context, ("major_cn", "minor_cn"))
                purity = row["tumour_content"]
            else:
                chrom, position = row["CHR"], row["POS"]
                record.update(ref_allele=row["REF"], alt_allele=row["ALT"])
                ref, alt, depth = row["REF_COUNT"], row["VAR_COUNT"], row["DEPTH"]
                fields = ("COPY_NUMBER_A", "COPY_NUMBER_B")
                if cn_policy == "nearest_integer":
                    major, minor = project_cn(record, row, context, fields)
                else:
                    try:
                        a, b = (integer(row[field], f"{context}:{field}") for field in fields)
                        if a < 0 or b < 0:
                            raise ValueError("negative copy number")
                        major, minor = max(a, b), min(a, b)
                    except ValueError:
                        major = minor = None
                        record["eligibility_reasons"].append("unsupported_cn")
                        record["provenance"]["unsupported_cn_values"] = {field: row[field] for field in fields}
                normal = 2
                if chrom not in {str(i) for i in range(1, 23)}:
                    raise ValueError(f"{context}: normal_cn=2 mapping requires an autosome")
                purity = row["ACF"]
            record.update(chrom=chrom, position=integer(position, f"{context}:position"),
                          major_cn=integer(major, f"{context}:major_cn") if major is not None else None,
                          minor_cn=integer(minor, f"{context}:minor_cn") if minor is not None else None,
                          normal_cn=integer(normal, f"{context}:normal_cn"))
            if purity in MISSING:
                record["purity"] = None
                record["eligibility_reasons"].append("missing_purity")
            else:
                record["purity"] = float(purity)
            if ref in MISSING or alt in MISSING or depth in MISSING:
                record.update(alt_counts=None, ref_counts=None, depth=None, status="missing")
                record["eligibility_reasons"].append("not_measured")
            else:
                record["ref_counts"], record["alt_counts"] = integer(ref, f"{context}:ref"), integer(alt, f"{context}:alt")
                record["depth"] = record["ref_counts"] + record["alt_counts"] if depth is None else integer(depth, f"{context}:depth")
            observations.append(record)
    if cn_policy == "nearest_integer":
        alleles = "major_cn/minor_cn" if fscrp else "COPY_NUMBER_A/COPY_NUMBER_B"
        normal_rule = "direct integer normal_cn" if fscrp else "normal=2 for supported autosomes"
        cn_rule = f"project {alleles} per allele with floor(x+0.5), then order major >= minor; {normal_rule}"
    else:
        cn_rule = "direct integer major_cn/minor_cn/normal_cn" if fscrp else "major=max(COPY_NUMBER_A,COPY_NUMBER_B), minor=min(...); fractional/negative CN is unsupported with original values in row provenance; normal=2 for supported autosomes; never round"
    return observations, {
        "counts": (source, "direct ref_counts/alt_counts; depth=sum" if fscrp else "direct REF_COUNT/VAR_COUNT/DEPTH"),
        "coordinates": (source, "direct chrom/coord; alleles unavailable" if fscrp else "direct CHR/POS/REF/ALT"),
        "cn": (source, cn_rule), "purity": (source, "direct tumour_content" if fscrp else "direct ACF"),
        "samples": (source, "direct sample_id" if fscrp else "direct SAMPLE; HGSOC removes literal PREFIX_ prefix"),
    }


def complete_grid(entry, observations):
    coords = {}
    purity = {}
    seen = {}
    for row in observations:
        key = row["mutation_id"], row["sample_id"]
        if key in seen:
            raise ValueError(f"{entry['panel_id']}/{key}: duplicate source observation key; first source={seen[key]}; source={row['provenance']}")
        seen[key] = row["provenance"]
        coord = tuple(row[field] for field in ("chrom", "position", "ref_allele", "alt_allele"))
        if row["mutation_id"] in coords and coords[row["mutation_id"]] != coord:
            raise ValueError(f"{entry['panel_id']}: ambiguous coordinates for {row['mutation_id']}")
        coords[row["mutation_id"]] = coord
        purity.setdefault(row["sample_id"], set()).add(row["purity"])
    observations[:] = [row for row in observations if row["sample_id"] in entry["selected_samples"]]
    for mutation, coord in sorted(coords.items()):
        for sample in entry["selected_samples"]:
            if (mutation, sample) in seen:
                continue
            record = base_row(entry, mutation, sample, "manifest:selected-grid", "absent")
            values = purity.get(sample, set())
            value = next(iter(values)) if len(values) == 1 else None
            record.update(chrom=coord[0], position=coord[1], ref_allele=coord[2], alt_allele=coord[3],
                          status="missing", alt_counts=None, ref_counts=None, depth=None,
                          purity=value, major_cn=None, minor_cn=None, normal_cn=None,
                          eligibility_reasons=["not_measured", "missing_cn"] + (["missing_purity"] if value is None else []))
            observations.append(record)
    return sorted(coords)


def evaluation_records(entry, root):
    rows = phyclone_panel.table(root / f"reports/inventory_{entry['collection']}_files.tsv")
    selected = [row for row in rows if row["unit"] == entry["unit"] and row["case"] == entry["case"]
                and row["role"] == ("simulated_truth" if entry["collection"] == "D1" else "real_reference")]
    evaluation = {"source_files": [{"relative_path": row["relative_path"], "role": row["role"],
                                    "sha256": canonical.sha256(root / "data/extracted" / entry["collection"] / row["relative_path"])}
                                   for row in selected]}
    if entry["collection"] != "D1":
        return evaluation
    tree_files = [row for row in selected if Path(row["relative_path"]).name == "tree.json"]
    if len(tree_files) != 1:
        raise ValueError(f"{entry['panel_id']}: expected one separately stored truth tree")
    tree = json.loads((root / "data/extracted/D1" / tree_files[0]["relative_path"]).read_text())
    evaluation["truth_tree"] = tree
    if entry["role"] == "hard-case":
        nodes = {str(node["id"]): node for node in tree["nodes"]}
        children = {str(edge["child"]) for edge in tree["edges"]}
        roots = set(nodes) - children
        if roots != {"0"} or nodes["0"].get("snvs") or len(nodes) - 1 != 30:
            raise ValueError("hard case must have thirty biological clones and an empty artificial root 0")
        source_samples = tree["graph"]["samples"]
        if source_samples != entry["source_samples"]:
            raise ValueError("hard-case truth and observed sample names disagree")
        selected_indices = [source_samples.index(sample) for sample in entry["selected_samples"]]
        def zero_clones(field):
            return sorted(node_id for node_id, node in nodes.items() if node_id != "0"
                          and all(node[field][index] == 0 for index in selected_indices))
        evaluation["hard_case_validation"] = {
            "biological_clones": len(nodes) - 1, "artificial_root": "0",
            "root_convention": "Node 0 has no mutations, no parent, and is excluded from K.",
            "selected_samples": entry["selected_samples"],
            "zero_clonal_prevalence_clones": zero_clones("clonal_prev"),
            "zero_cellular_prevalence_clones": zero_clones("cellular_prev"),
            "zero_rule": "Exactly zero in all eight selected samples; near-zero values are not rounded.",
        }
    return evaluation


def fresh_pearsim(entry, root):
    """Fresh Pearsim inputs: sim.ssm and sim.params.json only (the design D5 allow-list)."""
    path = input_path(entry, root, "pairtree", "sim.ssm")
    params_path = input_path(entry, root, "pairtree", "sim.params.json")
    source_samples = json.loads(params_path.read_text())["samples"]
    if source_samples != entry["source_samples"]:
        raise ValueError(f"{entry['panel_id']}: sim.params.json samples differ from the entry")
    source = source_name(path, root)
    observations = []
    with path.open(newline="") as fh:
        for line, row in enumerate(csv.DictReader(fh, delimiter="\t"), 2):
            mutation = row["name"]
            alt, depth, omega = (row[field].split(",") for field in ("var_reads", "total_reads", "var_read_prob"))
            if not all(len(values) == len(source_samples) for values in (alt, depth, omega)):
                raise ValueError(f"{entry['panel_id']}/{mutation}: sample vector length mismatch")
            if any(Decimal(value.strip()) != Decimal("0.5") for value in omega):
                raise ValueError(f"{entry['panel_id']}/{mutation}: Pearsim omega must be 0.5 in every sample")
            position = integer(mutation.removeprefix("S_"), f"{mutation}: synthetic coordinate")
            for index, sample in enumerate(source_samples):
                record = base_row(entry, mutation, sample, source, line)
                alt_count = integer(alt[index].strip(), f"{mutation}/{sample}:alt_counts")
                total = integer(depth[index].strip(), f"{mutation}/{sample}:depth")
                record.update(chrom="1", position=position, alt_counts=alt_count, ref_counts=total - alt_count,
                              depth=total, purity=1.0, major_cn=1, minor_cn=1, normal_cn=2)
                observations.append(record)
    return observations, {
        "counts": (source, "name is permanent mutation ID; split sample vectors using params.samples; ref=total_reads-var_reads"),
        "coordinates": (source, "synthetic: chromosome 1, POS = permanent mutation index; alleles unavailable"),
        "cn": (source, "after every omega=0.5 is checked, diploid major=minor=1 and normal=2"),
        "purity": (source, "purity=1.0 conditional on verified diploid omega=0.5 mapping"),
        "samples": (source_name(params_path, root), "params.samples vector order; every sample selected"),
    }


def _first_samples(path):
    samples = []
    with path.open(newline="") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            if row["SAMPLE"] not in samples:
                samples.append(row["SAMPLE"])
    return samples


def fresh_entry(record, root=ROOT, manifest=None):
    """A panel-style entry for one validated grid slot, built from its inputs only."""
    root = Path(root)
    if record.get("status") != "validated":
        raise ValueError(f"{record.get('tumour_id')}: only validated slots are loaded")
    manifest = manifest or d1_grid.read(root / d1_grid.MANIFEST)
    if record["manifest_sha256"] != manifest["declaration_sha256"]:
        raise ValueError(f"{record['tumour_id']}: generated under a different grid manifest")
    family, tumour = record["family"], record["tumour_id"]
    inputs, _ = d1_grid.slot_dirs(root, family, record["cell"], record["slot"], record["namespace"])
    base = d1_grid.INPUT_ROOT
    files = [{"relative_path": (inputs / name).relative_to(root / base).as_posix(), "role": "program_input",
              "method": method, "sha256": canonical.sha256(inputs / name)} for method, name in FRESH_INPUTS[family]]
    if family == "pearsim":
        samples = json.loads((inputs / "sim.params.json").read_text())["samples"]
    else:
        samples = _first_samples(inputs / "input.tsv")
    cell = next(c for c in manifest["cells"] if c["id"] == record["cell"])
    return {"panel_id": d1_grid.case_id(tumour), "collection": "D1", "unit": FRESH_UNITS[family], "case": tumour,
            "source": FRESH_SOURCE, "source_root": base.as_posix(), "role": "main-benchmark",
            "preprocessing_modes": list(canonical.MODES[:2]),
            "namespace": record["namespace"], "family": family, "cell": record["cell"], "slot": record["slot"],
            "factors": {key: cell[key] for key in ("clones", "samples", "depth", "structure")},
            "grid_manifest_sha256": manifest["declaration_sha256"], "generation_seed": record["seed"],
            "selected_samples": samples, "source_samples": samples, "sample_order": "first occurrence in input",
            "source_files": files}


def fresh_evaluation(entry, root):
    """Evaluation records from the truth root only."""
    root = Path(root)
    _, truth = d1_grid.slot_dirs(root, entry["family"], entry["cell"], entry["slot"], entry["namespace"])
    files = sorted(path for path in truth.iterdir() if path.is_file() and path.name != "generation.json")
    return {"source_files": [{"relative_path": path.relative_to(root).as_posix(), "role": "simulated_truth",
                              "sha256": canonical.sha256(path)} for path in files],
            "truth_tree": json.loads((truth / "tree.json").read_text())}


def fresh_records(root=ROOT, namespace=d1_grid.NAMESPACES["grid"]):
    """Every validated generation record in declared family/cell/slot order."""
    root = Path(root)
    manifest = d1_grid.read(root / d1_grid.MANIFEST)
    if namespace == d1_grid.NAMESPACES["calibration"]:
        keys = [(d1_grid.CALIBRATION["family"], d1_grid.CALIBRATION["cell"], slot)
                for slot in range(d1_grid.CALIBRATION["tumours"])]
    else:
        keys = [(family, cell["id"], slot) for family in d1_grid.FAMILIES for cell in manifest["cells"]
                for slot in range(manifest["slots"])]
    records = []
    for family, cell, slot in keys:
        record = d1_grid.slot_record(root, family, cell, slot, namespace)
        if record is not None and record["status"] == "validated":
            records.append(record)
    return manifest, records


def load_entry(entry, root=ROOT, *, cn_policy=None):
    if cn_policy is not None and cn_policy not in CN_POLICIES:
        raise ValueError(f"unknown CN policy: {cn_policy!r}")
    root = Path(root)
    hashes = {}
    for item in entry["source_files"]:
        path = source_root(entry, root) / item["relative_path"]
        digest = canonical.sha256(path)
        if digest != item["sha256"]:
            raise ValueError(f"{entry['panel_id']}: input hash mismatch: {item['relative_path']}")
        hashes[source_name(path, root)] = digest
    if entry["unit"] == FRESH_UNITS["pearsim"]:
        observations, rules = fresh_pearsim(entry, root)
    elif entry["unit"] == "Pairtree":
        observations, rules = pearsim(entry, root)
    else:
        observations, rules = native_table(entry, root, cn_policy)
    mutations = complete_grid(entry, observations)
    provenance = {}
    for field in canonical.OBS_FIELDS:
        if field == "provenance":
            continue
        category = ("counts" if field in {"alt_counts", "ref_counts", "depth"} else
                    "coordinates" if field in {"chrom", "position", "ref_allele", "alt_allele"} else
                    "cn" if field in {"major_cn", "minor_cn", "normal_cn"} else
                    "purity" if field == "purity" else "samples" if field == "sample_id" else None)
        if category:
            source, rule = rules[category]
        else:
            source, rule = ("manifests/qualification_amendments.json" if entry.get("role") == "qualification-amendment"
                            else str(d1_grid.MANIFEST) if entry.get("source") == FRESH_SOURCE
                            else "manifests/phyclone_panel.json"), {
                "mutation_id": "Permanent mutation identifier from the observation input; never renumbered.",
                "status": "Measured source counts remain measured; absent selected-grid entries have explicit null counts.",
                "eligibility_reasons": "Source missing evidence is explicit; method exclusions never shrink this fixed universe.",
            }.get(field, "Case identity and biological nesting from prespecified panel metadata.")
        provenance[field] = {"source": source, "rule": rule}
    metadata = {key: value for key, value in entry.items() if key != "source_files"}
    metadata.update(case_id=entry["panel_id"], dataset=entry["collection"],
                    universe={"mutations": mutations, "samples": entry["selected_samples"]},
                    source_hashes=hashes, field_provenance=provenance)
    unsupported = [row for row in observations if "unsupported_cn" in row["eligibility_reasons"]]
    metadata["loading_summary"] = {"observations": len(observations), "mutations": len(mutations),
                                   "unsupported_cn_observations": len(unsupported),
                                   "unsupported_cn_mutations": len({row["mutation_id"] for row in unsupported})}
    if cn_policy is not None:
        provenance["cn_policy"] = {"source": "scripts/load_cases.py", "rule": cn_policy}
        projected = [row for row in observations if "cn_projection" in row["provenance"]]
        metadata["loading_summary"].update(projected_cn_observations=len(projected),
            projected_cn_mutations=len({row["mutation_id"] for row in projected}))
    canonical.validate_case(metadata, observations)
    evaluation = fresh_evaluation(entry, root) if entry.get("source") == FRESH_SOURCE else evaluation_records(entry, root)
    if cn_policy == "nearest_integer":
        evaluation["reference_context"] = {
            "case_id": entry["panel_id"], "dataset": entry["collection"], "unit": entry["unit"],
            "patient_id": str(entry.get("patient", entry["case"])), "tumour_id": entry["case"],
            "configuration": entry.get("configuration"), "mutation_ids": mutations,
            "input_policy": canonical.input_policy(metadata),
        }
    return metadata, observations, evaluation


def load_fresh(root, output, namespace=d1_grid.NAMESPACES["grid"]):
    """Load every validated fresh tumour; the summary count must equal the validated-slot count."""
    manifest, records = fresh_records(root, namespace)
    loaded = 0
    for record in records:
        entry = fresh_entry(record, root, manifest)
        metadata, observations, evaluation = load_entry(entry, root, cn_policy="nearest_integer")
        canonical.write_case(Path(output) / entry["panel_id"], metadata, observations, evaluation)
        loaded += 1
    print(json.dumps({"namespace": namespace, "validated_slots": len(records), "loaded_cases": loaded,
                      "grid_manifest_sha256": manifest["declaration_sha256"]}, sort_keys=True))
    return 0 if loaded == len(records) else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--case", action="append")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--cn-policy", choices=CN_POLICIES)
    parser.add_argument("--d1-grid", choices=tuple(d1_grid.NAMESPACES.values()),
                        help="load every validated fresh grid (or calibration) tumour under input policy v2")
    args = parser.parse_args(argv)
    if args.d1_grid:
        if args.cn_policy not in (None, "nearest_integer") or args.manifest or args.case:
            parser.error("--d1-grid loads under input policy v2 only, from the grid manifest")
        return load_fresh(args.root, args.output or args.root / "data/canonical-v2", args.d1_grid)
    manifest_path = args.manifest or args.root / "manifests/phyclone_panel.json"
    default_outputs = {None: "data/canonical", "nearest_integer": "data/canonical-v2",
                       "exclude_fractional": "data/canonical-v2/sensitivities/exclude_fractional"}
    output = args.output or args.root / default_outputs[args.cn_policy]
    manifest = json.loads(manifest_path.read_text())
    entries = manifest["cases"]
    if args.case:
        unknown = set(args.case) - {entry["panel_id"] for entry in entries}
        if unknown:
            parser.error(f"unknown panel cases: {sorted(unknown)}")
        entries = [entry for entry in entries if entry["panel_id"] in args.case]
    for entry in entries:
        metadata, observations, evaluation = load_entry(entry, args.root, cn_policy=args.cn_policy)
        canonical.write_case(output / entry["panel_id"], metadata, observations, evaluation)
        projection_summary = ""
        if args.cn_policy is not None:
            summary = metadata["loading_summary"]
            projection_summary = (f"; projected CN for {summary['projected_cn_observations']} observations"
                                  f" across {summary['projected_cn_mutations']} mutations")
        print(f"{entry['panel_id']}: {len(metadata['universe']['mutations'])} mutations x "
              f"{len(entry['selected_samples'])} samples; {len(observations)} observations{projection_summary}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
