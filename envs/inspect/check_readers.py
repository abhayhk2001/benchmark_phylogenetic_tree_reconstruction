"""Python side of the inspection reader check: TSV, JSON, and the R-written check file."""
import json
import sys

import pandas as pd

tsv = pd.read_csv("/inputs/inspect/table.tsv", sep="\t")
meta = json.load(open("/inputs/inspect/meta.json"))
r = json.load(open("/out/r_check.json"))
assert tsv.shape == (3, 5) and int(tsv.var_count.sum()) == r["var_count_sum"] == 35
assert list(tsv.columns) == r["tsv_cols"] and meta["patients"] == r["json_patients"]
assert r["fst_equal"] and r["rds_equal"]
json.dump({"python": sys.version.split()[0], "pandas": pd.__version__, "ok": True},
          open("/out/py_check.json", "w"))
print("Python readers ok")
