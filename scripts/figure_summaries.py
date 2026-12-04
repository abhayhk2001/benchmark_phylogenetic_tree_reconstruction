"""Input schemas for the eight benchmark figures."""
from __future__ import annotations

import math

SERIES = {
    2: ("reconstruction",),
    3: ("calibration", "accuracy_coverage", "reference_agreement"),
    5: ("stability", "reference_concordance"),
    6: ("agreement", "shared_errors"),
    7: ("noise", "loss", "copy_number"),
    8: ("effort", "budget"),
}
SUPPORTS = ("native", "resampling", "method_agreement")


def text(value):
    return isinstance(value, str) and bool(value.strip())


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def validate(figure, summary):
    if figure == 1:
        if (not isinstance(summary.get("workflow"), list) or not summary["workflow"]
                or not all(map(text, summary["workflow"])) or not isinstance(summary.get("support"), dict)
                or summary["support"].keys() != set(SUPPORTS) or not all(map(text, summary["support"].values()))):
            raise ValueError("Figure 1 requires workflow steps and explanations of all three support types")
    elif figure == 4:
        nodes, heatmap = summary.get("trees"), summary.get("heatmap")
        if not isinstance(nodes, list) or not nodes or not isinstance(heatmap, dict):
            raise ValueError("Figure 4 requires representative trees and a support heatmap")
        for tree in nodes:
            parents, root = tree.get("parents"), tree.get("root")
            if (not text(tree.get("label")) or not text(tree.get("native_summary")) or not text(root)
                    or not isinstance(parents, dict) or root in parents):
                raise ValueError("Figure 4 tree requires a root, parent mapping and native summary")
            for node in parents:
                trail = {node}
                parent = parents[node]
                while parent != root:
                    if not isinstance(parent, str) or parent not in parents or parent in trail:
                        raise ValueError("Figure 4 tree has an invalid or cyclic parent mapping")
                    trail.add(parent)
                    parent = parents[parent]
        labels, values = heatmap.get("labels"), heatmap.get("values")
        if (not isinstance(labels, list) or not labels or not all(map(text, labels))
                or not isinstance(values, list) or len(values) != len(labels)
                or any(not isinstance(row, list) or len(row) != len(labels)
                       or any(not number(cell) or not 0 <= cell <= 1 for cell in row) for row in values)):
            raise ValueError("Figure 4 requires a square support heatmap with values in [0, 1]")
    else:
        series = summary.get("series")
        if not isinstance(series, list) or not series:
            raise ValueError(f"Figure {figure} requires the {', '.join(SERIES[figure])} scored summary")
        found = set()
        for item in series:
            kind, dataset, points = item.get("kind"), item.get("dataset"), item.get("points")
            if (kind not in SERIES[figure] or dataset not in ("D1", "D2", "D3")
                    or not text(item.get("label")) or not isinstance(points, list) or not points):
                raise ValueError(f"Figure {figure} has an invalid scored series")
            if dataset in ("D2", "D3") and kind == "calibration":
                raise ValueError("real-data support must use reference agreement")
            found.add(kind)
            for point in points:
                value, interval = point.get("value"), point.get("interval")
                if (not (text(point.get("x")) or number(point.get("x"))) or not number(value)
                        or type(point.get("tumours")) is not int or point["tumours"] < 1
                        or not isinstance(interval, list) or len(interval) != 2 or not all(map(number, interval))
                        or not interval[0] <= value <= interval[1]):
                    raise ValueError(f"Figure {figure} needs finite values, intervals and contributing-tumour counts")
        if figure == 3 and not ({"calibration", "accuracy_coverage"} <= found or "reference_agreement" in found):
            raise ValueError("Figure 3 is missing the calibration or accuracy–coverage summary")
    return summary
