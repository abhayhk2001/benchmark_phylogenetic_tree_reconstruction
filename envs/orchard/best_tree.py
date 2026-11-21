"""Report the maximum-log-likelihood tree in an Orchard/Pairtree results .npz."""
import json
import sys

import numpy as np

res = np.load(sys.argv[1], allow_pickle=True)
llh = np.asarray(res["llh"], dtype=float)
best = int(np.argmax(llh))
out = {"keys": sorted(res.files), "n_trees": int(llh.size), "best_index_by_max_llh": best,
       "best_llh": float(llh[best]), "index0_is_best": bool(best == 0),
       "best_struct": np.asarray(res["struct"])[best].tolist()}
if "prob" in res.files:
    out["best_prob"] = float(np.asarray(res["prob"])[best])
json.dump(out, open(sys.argv[2], "w"), indent=2)
