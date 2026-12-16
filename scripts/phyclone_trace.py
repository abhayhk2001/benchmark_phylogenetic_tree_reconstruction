#!/usr/bin/env python3
"""Validate/export the pinned PhyClone HDF5 trace inside the phyclone image.

Burn-in is not stored by this version. Every retained trace row is one sample;
no likelihood normalization or second burn-in subtraction is applied.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from collections import Counter
from pathlib import Path

PINNED_COMMIT = "27383246c1aff7b1d62c02662017bd61bfdfbc33"


def file_hash(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def export_trace(trace, data, clusters, output, *, chains=None, num_iters=None, thin=1, seed=None):
    import h5py
    from phyclone.process_trace.process_trace import create_topology_dataframe
    from phyclone.tree import Tree
    from phyclone.utils.load_hdf5 import (
        build_datapoints_dict_from_trace, build_tree_dict_from_trace,
        load_chain_trace_data_df, load_clusters_df_from_trace, load_samples_from_trace,
    )

    with Path(data).open() as fh:
        records = list(csv.DictReader(fh, delimiter="\t"))
    expected_samples = sorted({row["sample_id"] for row in records})
    expected_mutations = {row["mutation_id"] for row in records}
    if not expected_samples or len(records) != len(expected_samples) * len(expected_mutations):
        raise ValueError("exported data is not a complete mutation/sample grid")
    keys = {(row["mutation_id"], row["sample_id"]) for row in records}
    if len(keys) != len(records):
        raise ValueError("duplicate input mutation/sample key")
    cluster_map = {}
    with Path(clusters).open() as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            mutation, cluster = row["mutation_id"], row["cluster_id"]
            if mutation in cluster_map and cluster_map[mutation] != cluster:
                raise ValueError("conflicting input clusters")
            cluster_map[mutation] = cluster
    if set(cluster_map) != expected_mutations:
        raise ValueError("input clusters differ from exported mutation universe")
    samples = [str(value) for value in load_samples_from_trace(trace)]
    if sorted(samples) != expected_samples or len(samples) != len(set(samples)):
        raise ValueError("trace samples differ from exported data")
    stored_clusters = load_clusters_df_from_trace(trace)
    if stored_clusters is None:
        raise ValueError("trace lacks required input clusters")
    stored_map = {}
    for row in stored_clusters.to_dict("records"):
        mutation, cluster = str(row["mutation_id"]), str(row["cluster_id"])
        if mutation in stored_map and stored_map[mutation] != cluster:
            raise ValueError("trace has conflicting mutation clusters")
        stored_map[mutation] = cluster
    if stored_map != cluster_map:
        raise ValueError("trace clusters differ from input clusters")
    datapoints = build_datapoints_dict_from_trace(trace)
    if {str(dp.name) for dp in datapoints.values()} != set(cluster_map.values()):
        raise ValueError("trace datapoints differ from input clusters")
    cluster_members = {}
    for mutation, cluster in cluster_map.items():
        cluster_members.setdefault(cluster, []).append(mutation)
    frame = load_chain_trace_data_df(trace)
    if frame.empty or frame.duplicated(["chain_num", "iter"]).any():
        raise ValueError("empty trace or duplicate chain/iteration")
    if not all(math.isfinite(float(value)) for column in ("log_p", "alpha", "time") for value in frame[column]):
        raise ValueError("non-finite trace diagnostic")
    trees, reference_indices, sample_tree, diagnostics = [], {}, {}, []
    with h5py.File(trace, "r") as fh:
        recorded_seed = str(fh["run_info"].attrs["rng_seed"])
        if seed is not None and recorded_seed != str(seed):
            raise ValueError("trace seed differs from declared seed")
        chain_groups = fh["trace"]["chains"]
        observed_chains = sorted(int(group.attrs["chain_idx"]) for group in chain_groups.values())
        if len(observed_chains) != int(fh["trace"].attrs["num_chains"]):
            raise ValueError("trace chain count metadata disagrees")
        if chains is not None and observed_chains != list(range(chains)):
            raise ValueError("trace chains differ from declared chains")
        for chain_num, group in frame.groupby("chain_num", sort=True):
            iterations = sorted(int(value) for value in group["iter"])
            stored_count = int(chain_groups[f"chain_{int(chain_num)}"].attrs["num_iters"])
            if stored_count != len(iterations) or any(value < 0 for value in iterations):
                raise ValueError("trace stored-sample metadata disagrees")
            if num_iters is not None and iterations != list(range(0, num_iters, thin)):
                raise ValueError("incomplete trace for declared iterations/thinning")
            diagnostics.append({"chain_num": int(chain_num), "stored_samples": len(group),
                                "iterations": iterations, "log_p_min": float(group["log_p"].min()),
                                "log_p_max": float(group["log_p"].max()),
                                "alpha_min": float(group["alpha"].min()), "alpha_max": float(group["alpha"].max())})
        for row in frame.to_dict("records"):
            chain_num, iteration = int(row["chain_num"]), int(row["iter"])
            sample_group = chain_groups[f"chain_{chain_num}"]["trees"][f"tree_{iteration}"]
            # Object address, not .name: HDF5 resolves a name by searching the file, once per sample.
            reference = h5py.h5o.get_info(fh[sample_group.attrs["tree_group"]].id).addr
            if reference not in reference_indices:
                native = Tree.from_dict(build_tree_dict_from_trace(chain_num, iteration, fh, datapoints))
                native.relabel_nodes()
                labels = native.labels
                occurrences = Counter(dp.idx for points in native.node_data.values() for dp in points)
                if occurrences != Counter({idx: 1 for idx in datapoints}) or set(labels) != set(datapoints):
                    raise ValueError("trace tree omits or duplicates datapoints")
                assignments = {}
                for idx, node in labels.items():
                    for mutation in cluster_members[str(datapoints[idx].name)]:
                        assignments[mutation] = str(node)
                if set(assignments) != expected_mutations:
                    raise ValueError("trace tree omits input mutations")
                exported = {"root": str(native.root_node_name),
                            "parents": {str(node): str(native.get_parent(node)) for node in native.nodes},
                            "assignments": assignments, "count": 0}
                reference_indices[reference] = len(trees)
                trees.append(exported)
            index = reference_indices[reference]
            trees[index]["count"] += 1
            sample_tree[(chain_num, iteration)] = index
        topologies = []
        for row in create_topology_dataframe(frame).to_dict("records"):
            chain_num, iteration = int(row["chain_num"]), int(row["iter"])
            # Mixed-type representative rows can round the 64-bit hash in pandas.
            native_hash = frame.loc[(frame["chain_num"] == chain_num) & (frame["iter"] == iteration), "tree_hash"].iloc[0]
            matching = frame.loc[frame["tree_hash"] == native_hash]
            indices = {sample_tree[(int(r.chain_num), int(r.iter))] for r in matching.itertuples()}
            if len(indices) != 1:
                raise ValueError("native topology hash collision; cannot validate topology report")
            topologies.append({"topology_id": str(row["topology_id"]), "chain_num": chain_num,
                               "iter": iteration, "count": int(row["count"]), "log_p": float(row["log_p"]),
                               "tree_index": sample_tree[(chain_num, iteration)]})
    if sum(tree["count"] for tree in trees) != len(frame):
        raise ValueError("trace ensemble mass disagrees")
    best = frame.loc[frame["log_p"].idxmax()]
    result = {"schema_version": 1, "pinned_commit": PINNED_COMMIT, "trace_sha256": file_hash(trace),
              "input_hashes": {"data": file_hash(data), "clusters": file_hash(clusters)},
              "samples": samples, "seed": recorded_seed, "chain_count": len(observed_chains),
              "chains": diagnostics, "denominator": len(frame), "trees": trees, "topologies": topologies,
              "map_tree_index": sample_tree[(int(best["chain_num"]), int(best["iter"]))],
              "normalization": "unconditional_post_burnin_stored_sample_counts",
              "burnin_already_excluded": True, "log_p_is_probability": False,
              "map_type": "joint-likelihood", "consensus_weight_type": "joint-likelihood"}
    Path(output).write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("trace", "data", "clusters", "output"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    parser.add_argument("--chains", type=int)
    parser.add_argument("--num-iters", type=int)
    parser.add_argument("--thin", type=int, default=1)
    parser.add_argument("--seed", type=int)
    args = parser.parse_args()
    if args.thin <= 0 or (args.num_iters is not None and args.num_iters <= 0) or (args.chains is not None and args.chains <= 0):
        parser.error("chains, iterations, and thinning must be positive")
    result = export_trace(**vars(args))
    print(f"Validated {result['denominator']} retained samples in {result['chain_count']} chains")


if __name__ == "__main__":
    main()
