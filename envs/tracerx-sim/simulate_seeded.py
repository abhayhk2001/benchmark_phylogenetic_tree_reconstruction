#!/usr/bin/env python3
"""Seeded, non-interactive form of scripts/make_tx_simulations.ipynb (sections 1-2).

The upstream tool draws from numpy's global RNG and reads ../data relative to the
working directory, so this script seeds numpy/random and runs from scripts/.

  python3 /opt/tracerx-sim/scripts/simulate_seeded.py --seed 1 --n-sims 1 --out /out/sims
"""
import argparse
import os
import random
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--n-sims", type=int, default=1, help="n_sims_per_sample_group")
    ap.add_argument("--sample-group-boundaries", default="none",
                    help="'none' (notebook example) or 'a,b' (tool default 3,7)")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    random.seed(args.seed)
    np.random.seed(args.seed)
    os.chdir(HERE)  # make_tx_simulations reads '../data/TRACERx_data.tsv'
    sys.path.insert(0, os.path.join(HERE, "..", "src"))
    from make_simulation import make_tx_simulations

    bounds = None if args.sample_group_boundaries == "none" else tuple(
        int(x) for x in args.sample_group_boundaries.split(","))
    os.makedirs(args.out, exist_ok=True)
    make_tx_simulations(n_sims_per_sample_group=args.n_sims, sample_group_boundaries=bounds,
                        output_dir=os.path.abspath(args.out) + "/")


if __name__ == "__main__":
    main()
