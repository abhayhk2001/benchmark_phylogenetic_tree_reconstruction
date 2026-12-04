#!/usr/bin/env python3
"""Write the four benchmark report tables from manifests and scored summaries."""
from __future__ import annotations

import argparse
import csv
import io
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bootstrap_execution import write_text
import evaluation_panels
from release_guard import verify

ROOT = Path(__file__).resolve().parents[1]
METHODS = {
    "pairtree": ("Read counts, variant read probabilities and input clusters", "Representative and weighted posterior"),
    "CONIPHER": ("Read counts, CCF and input clusters", "Default tree and unique alternatives"),
    "PhyClone": ("Read counts, purity, copy number and input clusters", "MAP tree and sampled topologies"),
    "fastBE": ("Cluster CCF matrix", "Single best-fit tree"),
    "orchard": ("Read counts, variant read probabilities and input clusters", "Representative and weighted support"),
}


def algorithm_table(pins):
    return [{"method": tool, "input": fields[0], "output": fields[1],
             "version": pins["sources"][tool]["describe"], "commit": pins["sources"][tool]["commit"],
             "repository": pins["sources"][tool]["repo"]} for tool, fields in METHODS.items()]


def dataset_table(root, locked):
    listed = evaluation_panels.listed
    with (root / "reports/inventory_D2.tsv").open(newline="") as stream:
        assays = list(csv.DictReader(stream, delimiter="\t"))
    d3 = (evaluation_panels.load_lock(root, "d3")["included_count"]
          if (root / evaluation_panels.D3_MANIFEST).is_file() else "")
    return [
        {"dataset": "D1", "role": "Synthetic reconstruction and robustness",
         "included_cases": len(listed(locked, "primary_grid") | listed(locked, "robustness")),
         "source_configurations": "", "reference": "Simulation truth"},
        {"dataset": "D2", "role": "Descriptive multi-region comparator",
         "included_cases": len(listed(locked, "d2")),
         "source_configurations": len(assays), "reference": "Archived study relationships"},
        {"dataset": "D3", "role": "Restricted real-data concordance",
         "included_cases": d3,
         "source_configurations": "", "reference": "Published or full-data reference hypothesis"},
    ]


def outcomes_table(summary):
    rows = []
    for group in summary["primary"]:
        context = {key: group[key] for key in ("dataset", "method", "mode", "support_source")}
        all_pairs = group["scores"]["strata"]["all"]
        for metric, record in (("ancestral_f1", all_pairs["ancestral"]["f1"]), ("brier", all_pairs["brier"]["value"]),
                               ("coverage", all_pairs["method_resolved_coverage"])):
            interval = record["interval"]
            rows.append({**context, "metric": metric, "mean": record["mean"],
                         "interval_lower": interval[0] if isinstance(interval, list) else None,
                         "interval_upper": interval[1] if isinstance(interval, list) else None,
                         "tumours": record["contributing_tumours"]})
    if not rows:
        raise ValueError("Table 3 requires the primary aggregate")
    return rows


def execution_table(summary):
    rows = []
    count = 0
    for group in summary["groups"]:
        context = {key: group[key] for key in ("tool", "dataset", "stratum", "phase")}
        all_records, native = group["execution_resources"], group["native_sizing"]
        outcomes = group["failure_classes"]
        count += sum(outcomes.values())
        rows.append({**context, "records": sum(outcomes.values()), "emulated": group["emulated"],
                     "failure_classes": json.dumps(outcomes, sort_keys=True), "wall_seconds": all_records["wall_seconds"],
                     "cpu_hours": all_records["cpu_hours"], "peak_rss_kib": all_records["peak_rss_kib"],
                     "native_records": native["observed"], "native_wall_seconds": native["wall_seconds"],
                     "native_cpu_hours": native["cpu_hours"], "native_peak_rss_kib": native["peak_rss_kib"]})
    if count != summary["execution_records"]:
        raise ValueError("Table 4 execution accounting differs from the summary total")
    return rows


def render(number, output, *, summary=None, root=ROOT):
    root, output = Path(root), Path(output)
    if number == 1:
        rows = algorithm_table(json.loads((root / "envs/pins.json").read_text()))
    elif number == 2:
        locked = json.loads((root / evaluation_panels.MANIFEST).read_text())
        rows = dataset_table(root, evaluation_panels.verify(locked, root))
    elif number in (3, 4):
        if summary is None:
            raise ValueError(f"Table {number} requires a scored summary")
        source = json.loads(Path(summary).read_text())
        verify(source)
        rows = (outcomes_table if number == 3 else execution_table)(source)
    else:
        raise ValueError("choose Table 1–4")
    if not rows:
        raise ValueError(f"Table {number} has no reportable rows")
    verify(rows)
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, list(rows[0]), delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    output.parent.mkdir(parents=True, exist_ok=True)
    write_text(output, stream.getvalue())
    return output


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("table", type=int, choices=range(1, 5))
    parser.add_argument("--summary", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        print(render(args.table, args.output, summary=args.summary))
    except (OSError, KeyError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
