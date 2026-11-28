#!/usr/bin/env python3
"""Write pearsim's truth tree as node-link JSON for the D1 grid driver.

  python3 /opt/pearsim-grid/pearsim_truth.py sim.truth.pickle tree.json

Node 0 is pearsim's mutation-free normal root; node k (1..K) is population k, with
parent ``structure[k - 1]`` and the variants of ``clusters[k - 1]``.
"""
import json
import pickle
import sys


def main(truth_path, tree_path):
    with open(truth_path, "rb") as handle:
        truth = pickle.load(handle)
    structure = [int(parent) for parent in truth["structure"]]
    clusters = [list(cluster) for cluster in truth["clusters"]]
    if len(clusters) != len(structure):
        raise SystemExit("pearsim truth: clusters and structure disagree")
    nodes = [{"id": 0, "snvs": []}] + [{"id": k, "snvs": clusters[k - 1]} for k in range(1, len(structure) + 1)]
    edges = [{"parent": parent, "child": k} for k, parent in enumerate(structure, 1)]
    with open(tree_path, "w") as handle:
        json.dump({"directed": True, "multigraph": False, "graph": {"Method_Name": "Ground-Truth"},
                   "nodes": nodes, "edges": edges}, handle)
        handle.write("\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
