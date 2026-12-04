#!/usr/bin/env python3
"""Render the eight planned benchmark figures from their scored summaries."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parent))
from figure_summaries import SERIES, SUPPORTS, validate
from release_guard import verify

TITLES = {
    "reconstruction": ("Reconstruction by generator and difficulty", "Generator and grid cell", "Reconstruction score"),
    "calibration": ("D1 calibration", "Relationship support", "Observed accuracy"),
    "accuracy_coverage": ("D1 accuracy and coverage", "Coverage", "Accuracy"),
    "reference_agreement": ("Reference agreement", "Relationship support", "Reference agreement"),
    "stability": ("Subset stability", "Biopsies retained", "Stability"),
    "reference_concordance": ("Reference concordance", "Biopsies retained", "Reference concordance"),
    "agreement": ("Method agreement", "Agreement class", "Fraction of pairs"),
    "shared_errors": ("Shared simulated errors", "Methods sharing the error", "Shared error rate"),
    "noise": ("Noise", "Noise level", "Reconstruction score"),
    "loss": ("Mutation loss", "Loss level", "Reconstruction score"),
    "copy_number": ("Copy-number error", "Error level", "Reconstruction score"),
    "effort": ("Search effort", "Effort multiple", "Reconstruction score"),
    "budget": ("Compute budget", "CPU-hours", "Reconstruction score"),
}


def workflow(summary):
    fig, ax = plt.subplots(figsize=(9, 4), layout="constrained")
    ax.set_axis_off()
    steps = summary["workflow"]
    positions = [(index + 0.5) / len(steps) for index in range(len(steps))]
    for index, (x, label) in enumerate(zip(positions, steps, strict=True)):
        ax.text(x, 0.75, label, ha="center", transform=ax.transAxes,
                bbox={"facecolor": "#eef4f6", "edgecolor": "#516c7a", "pad": 8})
        if index:
            ax.text((positions[index - 1] + x) / 2, 0.75, "→", ha="center", transform=ax.transAxes)
    for index, name in enumerate(SUPPORTS):
        ax.text(0.08, 0.47 - index * 0.13, name.replace("_", " ").title(), weight="bold", transform=ax.transAxes)
        ax.text(0.32, 0.47 - index * 0.13, summary["support"][name], transform=ax.transAxes)
    ax.set_title("Benchmark workflow")
    return fig


def rate_panels(summary, kinds):
    displayed = [kind for kind in kinds if any(row["kind"] == kind for row in summary["series"])]
    fig, axes = plt.subplots(1, len(displayed), figsize=(5 * len(displayed), 4.5), squeeze=False, layout="constrained")
    for ax, kind in zip(axes[0], displayed, strict=True):
        title, x_label, y_label = TITLES[kind]
        ax.set(title=title, xlabel=x_label, ylabel=y_label)
        ax.grid(axis="y", linewidth=0.4, alpha=0.5)
        series = [row for row in summary["series"] if row["kind"] == kind]
        for row in series:
            points = row["points"]
            xs, ys = [point["x"] for point in points], [point["value"] for point in points]
            lower = [point["value"] - point["interval"][0] for point in points]
            upper = [point["interval"][1] - point["value"] for point in points]
            ax.errorbar(xs, ys, yerr=(lower, upper), marker="o", capsize=3, label=row["label"])
            for x, point in zip(xs, points, strict=True):
                ax.annotate(f'n={point["tumours"]}', (x, point["value"]), xytext=(4, 6),
                            textcoords="offset points", fontsize=7)
        if len(series) > 1:
            ax.legend(frameon=False)
        if any(isinstance(point["x"], str) for row in series for point in row["points"]):
            ax.tick_params(axis="x", labelrotation=20)
    return fig


def tree_panels(summary):
    trees = summary["trees"]
    fig, axes = plt.subplots(1, len(trees) + 1, figsize=(4 * (len(trees) + 1), 4), layout="constrained")
    for ax, tree in zip(axes[:-1], trees, strict=True):
        parents, root = tree["parents"], tree["root"]
        depths = {root: 0}
        for node in sorted(parents):
            lineage = [node]
            while lineage[-1] not in depths:
                lineage.append(parents[lineage[-1]])
            for ancestor in reversed(lineage[:-1]):
                depths[ancestor] = depths[parents[ancestor]] + 1
        levels = {depth: sorted(node for node in depths if depths[node] == depth) for depth in set(depths.values())}
        positions = {node: ((index + 1) / (len(level) + 1), -depth)
                     for depth, level in sorted(levels.items()) for index, node in enumerate(level)}
        for node, parent in sorted(parents.items()):
            ax.plot(*zip(positions[node], positions[parent]), color="#577486", linewidth=1)
        for node, (x, y) in positions.items():
            ax.scatter(x, y, s=100, color="#ddebf0", edgecolor="#577486", zorder=2)
            ax.annotate(node, (x, y), ha="center", va="center", fontsize=8)
        ax.set(xlim=(0, 1), title=tree["label"], xlabel=tree["native_summary"])
        ax.set(xticks=[], yticks=[])
        ax.set_frame_on(False)
    labels, values = (summary["heatmap"][key] for key in ("labels", "values"))
    ax = axes[-1]
    heatmap = ax.imshow(values, vmin=0, vmax=1, cmap="Blues")
    ax.set(xticks=range(len(labels)), yticks=range(len(labels)), xticklabels=labels, yticklabels=labels,
           title="Relationship support")
    fig.colorbar(heatmap, ax=ax, shrink=0.75)
    return fig


def figure_1(summary):
    return workflow(summary)


def figure_2(summary):
    return rate_panels(summary, SERIES[2])


def figure_3(summary):
    return rate_panels(summary, SERIES[3])


def figure_4(summary):
    return tree_panels(summary)


def figure_5(summary):
    return rate_panels(summary, SERIES[5])


def figure_6(summary):
    return rate_panels(summary, SERIES[6])


def figure_7(summary):
    return rate_panels(summary, SERIES[7])


def figure_8(summary):
    return rate_panels(summary, SERIES[8])


FIGURES = (figure_1, figure_2, figure_3, figure_4, figure_5, figure_6, figure_7, figure_8)


def render(number, source, output):
    source, output = Path(source), Path(output)
    if not source.is_file():
        raise ValueError(f"Figure {number} missing scored summary {source}")
    if not 1 <= number <= len(FIGURES) or output.suffix not in (".svg", ".pdf"):
        raise ValueError("choose Figure 1–8 and an SVG or PDF output")
    value = json.loads(source.read_text())
    summary = validate(number, value.get(str(number), value))
    verify(summary)
    date = datetime(2000, 1, 1, tzinfo=timezone.utc)
    metadata = {"Date": None} if output.suffix == ".svg" else {"CreationDate": date, "ModDate": date}
    with plt.rc_context({"font.family": "DejaVu Sans", "svg.hashsalt": "benchmarking", "axes.spines.top": False,
                         "axes.spines.right": False}):
        figure = FIGURES[number - 1](summary)
        try:
            output.parent.mkdir(parents=True, exist_ok=True)
            figure.savefig(output, metadata=metadata)
        finally:
            plt.close(figure)
    return output


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("figure", type=int, choices=range(1, 9))
    parser.add_argument("--summary", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        print(render(args.figure, args.summary, args.output))
    except (OSError, KeyError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
