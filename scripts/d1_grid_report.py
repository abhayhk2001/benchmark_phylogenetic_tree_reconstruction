#!/usr/bin/env python3
"""Write D1 generation accounting from the grid manifest, slot receipts and simulated truth."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import d1_grid as grid

REPORT = Path("reports/d1_grid_generation.md")
DRAWN_PARAMETERS = (
    ("Mutation burden", "n_positions"),
    ("Truncal SNV proportion", "prop_truncal_snvs"),
    ("Gained position proportion", "prop_pos_gained"),
    ("Lost position proportion", "prop_pos_lost"),
    ("Truncal gain proportion", "prop_gained_truncal"),
    ("Truncal loss proportion", "prop_lost_truncal"),
    ("Minimum purity bound", "min_tumour_purity"),
    ("Maximum purity bound", "max_tumour_purity"),
    ("Clonal WGD", "clonal_wgd"),
    ("Subclonal WGD", "subclonal_wgd"),
)


def spread(values):
    return f"{min(values):.4g}–{max(values):.4g}" if values else "—"


def generation_rows(root, manifest):
    rows, draws = [], {}
    for family in grid.FAMILIES:
        for cell in manifest["cells"]:
            cell_id = cell["id"]
            pilot = manifest["cell_decisions"].get(family, {}).get(cell_id)
            unsupported = pilot is not None and pilot["decision"] == "unsupported"
            if unsupported and any((root / path / family / cell_id).exists() for path in (grid.INPUT_ROOT, grid.TRUTH_ROOT)):
                raise ValueError(f"unsupported cell still has grid outputs for {family} {cell_id}")
            base = root / (grid.UNSUPPORTED_ROOT / "truth" if unsupported else grid.TRUTH_ROOT)
            records, sidecars = [], []
            for slot in range(manifest["slots"]):
                directory = base / family / cell_id / f"{slot:02d}"
                receipt = directory / "generation.json"
                if not receipt.is_file():
                    continue
                record = json.loads(receipt.read_text())
                if record["manifest_sha256"] != manifest["declaration_sha256"]:
                    raise ValueError(f"stale generation receipt for {family} {cell_id} slot {slot}")
                records.append(record)
                if family == "conipher" and record["status"] == "validated":
                    sidecars.append(json.loads((directory / f"{record['tumour_id']}_params.json").read_text()))
            counts = grid.cell_decision(manifest, records)
            if pilot is not None and pilot != counts:
                raise ValueError(f"pilot decision differs from retained receipts for {family} {cell_id}")
            exhausted = ", ".join(str(r["slot"]) for r in records if r["status"] == "attempts_exhausted")
            decision = pilot["decision"] if pilot else "pending" if cell_id in manifest["structure"]["pilot_cells"] else "—"
            rate = f"{counts['acceptance_rate']:.2%}" if records else "—"
            rows.append(f"| {'CONIPHER family' if family == 'conipher' else family} | {cell_id} | {decision} | "
                        f"{counts['slots']}/{manifest['slots']} | {counts['accepted_slots']} | {exhausted or '—'} | "
                        f"{counts['attempts']} | {counts['generator_failures']} | {rate} |")
            if family == "conipher":
                draws[cell_id] = sidecars
    return rows, draws


def calibration_rows(root, manifest):
    block = manifest["calibration"]
    records = [grid.slot_record(root, block["family"], block["cell"], slot, block["namespace"])
               for slot in range(block["tumours"])]
    if any(record is None for record in records):
        return ["The calibration block is still pending."]
    diagnostic = grid.calibration_diagnostic(root)
    rows = [f"The separate `{block['namespace']}` block contributed {len(diagnostic['tumours'])} tumours.",
            "", "| Estimator | Observation group | Observations | Multiplicity agreement | CCF MAE |",
            "| --- | --- | ---: | ---: | ---: |"]
    for estimator, splits in diagnostic["estimators"].items():
        for group, values in splits.items():
            agreement, mae = values["m_agreement"], values["ccf_mae"]
            scores = f"{agreement:.2%} | {mae:.4f}" if agreement is not None else "— | —"
            rows.append(f"| {estimator} | `{group}` | {values['observations']} | {scores} |")
    excluded = ", ".join(f"{reason} ({count})" for reason, count in diagnostic["excluded_by_reason"].items())
    escalation = diagnostic["escalation"]
    rows += ["", f"Truth multiplicity uses the {diagnostic['truth_m_rule']}. "
             f"Fractional truth multiplicities occurred in {diagnostic['fractional_truth_m_observations']} scored observations.",
             f"Exclusions by reason were {excluded}." if excluded else "No observations were excluded.", "",
             f"The prespecified rule requires {'escalation' if escalation['escalate'] else 'no escalation'}."]
    if escalation["finding"]:
        rows.append(f"The finding is to {escalation['finding']}.")
    return rows


def render(root):
    manifest = grid.read(root / grid.MANIFEST)
    grid.check(manifest, root)
    rows, draws = generation_rows(root, manifest)
    lines = ["# D1 grid generation", "", f"Grid declaration SHA-256 `{manifest['declaration_sha256']}`.",
             "This report covers the receipts available locally. Unsupported cells have no placed tumours. "
             "An accepted attempt in such a cell is retained with its pilot evidence.", "",
             "| Family | Cell | Pilot decision | Slots recorded | Accepted | Exhausted slots | Attempts | Generator failures | Acceptance rate |",
             "| --- | --- | --- | ---: | ---: | --- | ---: | ---: | ---: |", *rows, "",
             "## Drawn parameters", ""]
    if any(draws.values()):
        lines += ["Ranges use accepted CONIPHER family attempts. WGD ranges use 0 for absent "
                  "and 1 for present. Pearsim uses fixed parameters per cell.", "",
                  "| Parameter | " + " | ".join(draws) + " |", "| --- |" + " ---: |" * len(draws)]
        for label, key in DRAWN_PARAMETERS:
            ranges = (spread([row["tx_simulation_arguments"][key] for row in sidecars]) for sidecars in draws.values())
            lines.append(f"| {label} | " + " | ".join(ranges) + " |")
        ranges = (spread([purity for row in sidecars for purity in row["sample_purity"].values()])
                  for sidecars in draws.values())
        lines.append("| Sample purity | " + " | ".join(ranges) + " |")
    else:
        lines.append("Drawn parameter ranges await the first accepted grid attempts.")
    return "\n".join([*lines, "", "## Estimator diagnostic", "", *calibration_rows(root, manifest), ""])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=grid.ROOT)
    root = parser.parse_args().root.resolve()
    try:
        (root / REPORT).write_text(render(root))
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))
    print(f"wrote {REPORT}")


if __name__ == "__main__":
    main()
