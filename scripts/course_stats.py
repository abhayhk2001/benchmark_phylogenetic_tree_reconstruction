#!/usr/bin/env python3
"""Course-scope statistics for the PhyClone and CONIPHER daemonless runs (udocker on Colab, Apptainer on the cluster).

  python3 -I scripts/course_stats.py score   --root .                 # score validated D1/D2 outcomes
  python3 -I scripts/course_stats.py collect --root . --output OUT    # course_stats.csv + course_tables.md

`score` reuses the evaluator (`evaluate.smoke_outcome`) for every validated v2
outcome of the two tools, covering pilot variants as well as evaluation runs.
`collect` writes one CSV row per outcome and four summary tables. Shard
attribution comes from `runs/course-shards/<shard>-a<attempt>.txt`, one run ID per
line, written by the notebook or scripts/cluster_course.py when it exports a shard. Both commands read only
under `runs/` and `data/`. `collect` writes only to --output and never to reports/.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

TOOLS = ("phyclone", "conipher")
MEMORY_LIMIT_KIB = 6 * 1024 * 1024
REPRESENTATIVE = ("map_pairs.tsv.gz", "default.tsv.gz", "representative_pairs.tsv.gz")
FIELDS = ("tool", "run_id", "dataset", "case_id", "mode", "phase", "seed", "setting", "shard", "attempts",
          "status", "exit_reason", "backend", "image_id", "tool_commit", "cpu_model", "nproc", "emulated",
          "wall_seconds", "cpu_seconds", "peak_rss_mib", "timeout_seconds", "over_6gib", "tree_hash",
          "unique_alternatives", "accuracy_all", "accuracy_forced", "accuracy_inferred", "undefined_pairs",
          "reference_kind")


def read_json(path):
    return json.loads(Path(path).read_text())


def results(root):
    for path in sorted((root / "runs").glob("*/result.json")):
        record = read_json(path)
        run_id, case_id = record.get("run_id", ""), record.get("case_id", "")
        if run_id.startswith(tuple(f"{tool}-" for tool in TOOLS)) and case_id.startswith(("D1-", "D2-")):
            yield path.parent, record


def score(root):
    """Score each validated v2 outcome once; evaluate.smoke_outcome caches by input hashes."""
    import evaluate

    references, scored = {}, 0
    for outcome, record in results(root):
        if record.get("failure_class") is not None or record.get("input_policy") != "v2":
            continue
        case_id = record["case_id"]
        try:  # one unscoreable outcome must not stop the rest; it stays in the CSV with empty scores
            if case_id not in references:
                references[case_id] = evaluate._panel_reference(case_id, root=root)
            evaluate.smoke_outcome(outcome, references[case_id], root=root)
        except (KeyError, OSError, ValueError) as error:
            print(f"unscored {record['run_id']}: {error}", file=sys.stderr)
            continue
        scored += 1
    return scored


def setting(record):
    """The variant label without the seed, so seeds of one setting group together."""
    if record["run_id"].startswith("phyclone-"):
        variant = record.get("variant") or {}
        return f"chains={variant.get('num_chains')} iters={variant.get('num_iters')}"
    job = record.get("job") or {}
    repeat = " repeat" if job.get("same_seed_repeat") else ""
    return f"limit={job.get('n_clusters_to_move')} path={job.get('path')}{repeat}"


def tree_hash(record):
    summary = record.get("native_summary") or {}
    if "default_signature" in summary:
        return hashlib.sha256(json.dumps(summary["default_signature"]).encode()).hexdigest()[:12]
    return ((summary.get("native_artifact_hashes") or {}).get("map.nwk") or "")[:12] or None


def accuracy(stratum):
    confusions = (stratum or {}).get("confusions") or []
    total = sum(row["pairs"] for row in confusions)
    correct = sum(row["pairs"] for row in confusions if row["prediction"] == row["reference"])
    return round(correct / total, 4) if total else None


SCORE_FIELDS = ("accuracy_all", "accuracy_forced", "accuracy_inferred", "undefined_pairs", "reference_kind")


def scores(root, run_id):
    """Representative-tree scores; unscored or failed outcomes get empty fields, never zeros."""
    path = root / "runs/evaluation-smoke" / f"{run_id}.json"
    tables = read_json(path)["tables"] if path.is_file() else {}
    table = next((tables[name] for name in REPRESENTATIVE if name in tables), None)
    if table is None:
        return dict.fromkeys(SCORE_FIELDS)
    strata = table["strata"]
    return {"accuracy_all": accuracy(strata.get("all")), "accuracy_forced": accuracy(strata.get("cluster_forced")),
            "accuracy_inferred": accuracy(strata.get("inferred")),
            "undefined_pairs": strata.get("all", {}).get("undefined_pairs"), "reference_kind": table.get("reference_kind")}


def shard_map(root):
    """run_id -> (latest shard, number of attempts that exported it)."""
    owners = defaultdict(list)
    for path in sorted((root / "runs/course-shards").glob("*.txt")):
        for run_id in path.read_text().split():
            owners[run_id].append(path.stem)
    return {run_id: (shards[-1], len(shards)) for run_id, shards in owners.items()}


def row(root, record, shards):
    executions = [read_json(root / path) for path in record.get("execution_records", [])
                  if (root / path).is_file()]
    first = executions[0] if executions else {}
    rss = [e["peak_rss_kib"] for e in executions if e.get("peak_rss_kib") is not None]
    cpu = [e["user_seconds"] + e["system_seconds"] for e in executions
           if e.get("user_seconds") is not None and e.get("system_seconds") is not None]
    host = first.get("host") or {}
    timed_out = any(e.get("exit_reason") == "timeout" for e in executions)
    shard, attempts = shards.get(record["run_id"], (None, None))
    return {
        "tool": record["run_id"].split("-", 1)[0], "run_id": record["run_id"], "dataset": record["case_id"][:2],
        "case_id": record["case_id"], "mode": record.get("preprocessing_mode"), "phase": record.get("phase"),
        "seed": record.get("seed"), "setting": setting(record), "shard": shard, "attempts": attempts,
        "status": record.get("failure_class") or "validated",
        "exit_reason": "timeout" if timed_out else None, "backend": first.get("backend", "docker"),
        "image_id": first.get("image_id"), "tool_commit": first.get("tool_commit"),
        "cpu_model": host.get("cpu_model"), "nproc": host.get("nproc"), "emulated": first.get("emulated"),
        "wall_seconds": round(sum(e.get("elapsed_seconds") or 0 for e in executions), 1) if executions else None,
        "cpu_seconds": round(sum(cpu), 1) if cpu else None,
        "peak_rss_mib": round(max(rss) / 1024, 1) if rss else None,
        "timeout_seconds": (first.get("limits") or {}).get("timeout_seconds"),
        "over_6gib": bool(rss) and max(rss) > MEMORY_LIMIT_KIB,
        "tree_hash": tree_hash(record), "unique_alternatives": (record.get("native_summary") or {}).get("unique_alternatives"),
        **scores(root, record["run_id"]),
    }


def summary(values):
    values = [v for v in values if v is not None]
    if not values:
        return "—"
    return f"{statistics.fmean(values):.3f} [{min(values):.3f}–{max(values):.3f}]"


def p90(values):
    values = sorted(v for v in values if v is not None)
    return values[min(len(values) - 1, int(0.9 * len(values)))] if values else None


def markdown(title, header, rows):
    lines = [f"## {title}", "", "| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join("—" if cell is None else str(cell) for cell in r) + " |" for r in rows]
    return "\n".join(lines) + "\n"


COURSE_PHASES = ("pilot", "input-policy-v2")


def tables(rows):
    # Tables cover only the course runs (pilot variants and v2 evaluation); the CSV keeps every row.
    rows = [r for r in rows if r["phase"] in COURSE_PHASES]
    groups = defaultdict(list)
    for r in rows:
        if r["phase"] == "pilot":
            groups[r["tool"], r["case_id"], r["mode"], r["setting"]].append(r)
    stability = [(*key, len(g), sum(r["status"] == "validated" for r in g),
                  len({r["tree_hash"] for r in g if r["status"] == "validated"}),
                  summary(r["accuracy_all"] for r in g)) for key, g in sorted(groups.items())]
    evaluation = [r for r in rows if r["phase"] != "pilot"]
    synthetic = [(r["tool"], r["case_id"], r["mode"], r["status"], r["accuracy_all"], r["accuracy_forced"],
                  r["accuracy_inferred"], r["undefined_pairs"]) for r in evaluation if r["dataset"] == "D1"]
    ovarian = [(r["tool"], re.sub(r"^D2-(p\d+)_.*", r"\1", r["case_id"]), r["case_id"], r["mode"], r["status"],
                r["accuracy_all"], r["undefined_pairs"]) for r in evaluation if r["dataset"] == "D2"]
    resources = defaultdict(list)
    for r in rows:
        resources[r["tool"], r["phase"], r["setting"] if r["phase"] == "pilot" else "evaluation"].append(r)
    usage = []
    for key, g in sorted(resources.items()):
        failures = defaultdict(int)
        for r in g:
            if r["status"] != "validated":
                failures[r["exit_reason"] or r["status"]] += 1
        usage.append((*key, len(g), statistics.median([r["wall_seconds"] for r in g if r["wall_seconds"] is not None] or [0]),
                      p90(r["wall_seconds"] for r in g), max((r["peak_rss_mib"] or 0) for r in g),
                      sum(bool(r["over_6gib"]) for r in g), sum((r["attempts"] or 1) - 1 for r in g),
                      ", ".join(f"{k}={v}" for k, v in sorted(failures.items())) or "none"))
    return "\n".join([
        "# Course-scope results (daemonless backend: Apptainer on the campus cluster or udocker on Colab; declared deviation, not pilot-gate evidence)\n",
        markdown("Variation stability (synthetic pilot cases)",
                 ("tool", "case", "mode", "setting", "runs", "validated", "distinct trees", "accuracy mean [range]"),
                 stability),
        markdown("Synthetic accuracy against simulated truth",
                 ("tool", "case", "mode", "status", "all", "cluster-forced", "inferred", "undefined pairs"), synthetic),
        markdown("Ovarian (HGSOC) study-reference concordance — not ground truth",
                 ("tool", "patient", "configuration", "mode", "status", "concordance", "undefined pairs"), ovarian),
        markdown("Resources and failures (all attempts)",
                 ("tool", "phase", "setting", "outcomes", "median wall s", "p90 wall s", "max peak RSS MiB",
                  "over 6 GiB", "infra re-attempts", "failures"), usage),
    ])


def collect(root, output):
    shards = shard_map(root)
    rows = [row(root, record, shards) for _, record in results(root)]
    output.mkdir(parents=True, exist_ok=True)
    with open(output / "course_stats.csv", "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    (output / "course_tables.md").write_text(tables(rows))
    return len(rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("score", "collect"))
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--output", type=Path, help="collect: directory for course_stats.csv and course_tables.md")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    if args.command == "score":
        print(f"scored {score(root)} validated outcomes")
        return 0
    if args.output is None:
        parser.error("collect requires --output")
    if args.output.resolve().is_relative_to(root / "reports"):
        parser.error("course statistics never write into reports/")
    print(f"wrote {collect(root, args.output)} rows to {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
