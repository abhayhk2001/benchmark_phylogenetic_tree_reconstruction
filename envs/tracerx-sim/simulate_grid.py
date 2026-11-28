#!/usr/bin/env python3
"""One seeded, clean D1-grid tumour from the TRACERx simulation tool (design D2).

  python3 /opt/tracerx-sim/scripts/simulate_grid.py --seed S --name NAME \
      --n-nodes K --n-samples N --coverage T --out /out/sim

The cell fixes n_nodes, n_samples and coverage. Noise and mutation loss are off. Every other
`make_tx_simulations` argument keeps its upstream rule: empirical draws from the ungrouped
TRACERx_data.tsv, or upstream's fixed constants (docs/d1_grid.md). The simulation seed `rs` is drawn
after the parameters from the same seeded stream and passed explicitly, so a run is reproducible.
Every argument and draw is written to <out>/<name>/<name>_params.json.
"""
import argparse
import hashlib
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TABLE = os.path.join(HERE, "..", "data", "TRACERx_data.tsv")

# Design D2: the clean definition.
CLEAN = {"fract_noise": 0, "n_noise_clones": 0, "prop_mutloss_positions": 0, "mutloss_truncal": False}
# make_tx_simulations constants (src/make_simulation.py:51-54, 62-63, 65-66, 68, 74).
FIXED = {"min_clones_per_sample": 3, "max_clones_per_sample": 8, "max_positions": 20,
         "minimum_branch_length": 1, "constant_multiplicity": True, "gain_events": None,
         "loss_events": None, "all_leaf_observed": True, "noise_type": "random"}
# Empirical draws in make_tx_simulations' line-32 order, without the cell-fixed NSamples and Coverage.
DRAWN = ("NMutations", "%MutTruncal", "Gain_Loss", "%GainTruncal", "%LossTruncal", "Purity", "WGD")
OUTPUT_CONTROL = {"display_plots": False, "ccf_vaf_plots": False, "save_output": True, "display_output": False}


def plain(value):
    """numpy scalars and containers as JSON-stable Python values."""
    if isinstance(value, dict):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    if hasattr(value, "item"):
        return value.item()
    return value


def grid_arguments(name, n_nodes, n_samples, coverage, draws, rs):
    """The exact tx_simulation keyword arguments: cell factors, clean settings, constants, draws."""
    wgd = draws["WGD"]
    return {
        "patient_name": name, "n_nodes": n_nodes, "n_samples": n_samples, "coverage": coverage,
        "n_positions": draws["NMutations"],
        "prop_truncal_snvs": draws["%MutTruncal"],
        "prop_pos_gained": draws["Gain_Loss"][0], "prop_pos_lost": draws["Gain_Loss"][1],
        "prop_gained_truncal": draws["%GainTruncal"], "prop_lost_truncal": draws["%LossTruncal"],
        "clonal_wgd": wgd["clonal"], "subclonal_wgd": wgd["subclonal"], "n_subclonal_wgd": wgd["subclonal"] * 1,
        "min_tumour_purity": draws["Purity"][0], "max_tumour_purity": draws["Purity"][1],
        "rs": rs, **CLEAN, **FIXED,
    }


def draw(seed):
    """Seed the global streams, draw the empirical parameters by upstream's rules, then draw rs."""
    import numpy as np
    import pandas as pd

    sys.path.insert(0, os.path.join(HERE, "..", "src"))
    import make_simulation as upstream

    rules = {"NMutations": upstream.nmutations, "%MutTruncal": upstream.muttruncal, "Gain_Loss": upstream.cna,
             "%GainTruncal": upstream.sample, "%LossTruncal": upstream.sample, "Purity": upstream.purity,
             "WGD": upstream.wgd}
    random.seed(seed)
    np.random.seed(seed)
    data = pd.read_csv(TABLE, sep="\t")  # ungrouped: the sample_group_boundaries=None path
    draws = {feature: plain(rules[feature](data, feature)) for feature in DRAWN}
    rs = int(np.random.randint(0, 2**31 - 1))
    return draws, rs


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--n-nodes", type=int, required=True)
    parser.add_argument("--n-samples", type=int, required=True)
    parser.add_argument("--coverage", type=int, required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)

    draws, rs = draw(args.seed)
    kwargs = grid_arguments(args.name, args.n_nodes, args.n_samples, args.coverage, draws, rs)
    out = os.path.abspath(args.out)
    save_dir = os.path.join(out, args.name)
    os.makedirs(save_dir, exist_ok=True)
    with open(TABLE, "rb") as handle:
        table_sha256 = hashlib.sha256(handle.read()).hexdigest()
    sidecar = {"seed": args.seed, "rs": rs, "table": "data/TRACERx_data.tsv", "table_sha256": table_sha256,
               "sample_group_boundaries": None, "draws": draws, "clean_settings": CLEAN, "fixed": FIXED,
               "tx_simulation_arguments": plain(kwargs)}

    sys.path.insert(0, os.path.join(HERE, "..", "src"))
    os.chdir(HERE)
    from simulate import tx_simulation
    tx_simulation(**kwargs, output_directory=out, **OUTPUT_CONTROL)

    # Per-sample purity is drawn inside tx_simulation, uniformly within the drawn bounds
    # (src/sequencing.py:54). Read it back so the sidecar holds every drawn value.
    import pandas as pd
    variants = pd.read_csv(os.path.join(save_dir, f"{args.name}.tsv"), sep="\t")
    purity = variants[["SAMPLE", "PURITY"]].drop_duplicates().sort_values("SAMPLE")
    if purity["SAMPLE"].duplicated().any():
        raise SystemExit("a sample has more than one purity")
    sidecar["sample_purity"] = {str(row.SAMPLE): float(row.PURITY) for row in purity.itertuples()}
    with open(os.path.join(save_dir, f"{args.name}_params.json"), "w") as handle:
        json.dump(sidecar, handle, indent=2, sort_keys=True)
        handle.write("\n")


if __name__ == "__main__":
    main()
