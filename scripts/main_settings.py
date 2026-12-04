#!/usr/bin/env python3
"""Check and freeze the native-pilot settings for main benchmark runs."""
from __future__ import annotations

import argparse
import copy
from datetime import date
import hashlib
import json
import math
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import input_policy_panel as ipp
import canonical as c
from run_in_env import require_local_inputs

ROOT = ipp.ROOT
MANIFEST = Path("manifests/main_settings.json")
SETUP = {"seed_bundles": list, "B": int, "beta_binomial_cases": list}
RESOURCE = {"deterministic": bool, "inference_seconds": int, "extraction_seconds": int, "memory": str}
PHYCLONE_VARIANT = ("burnin", "num_iters", "num_chains")


def tool_defaults(tool):
    panel = ipp.frozen_panel(tool, ROOT)
    if tool == "phyclone":
        fixed = panel["phyclone_settings"]
        settings = {key: value for key, value in fixed.items() if type(value) in (int, float, bool, str)
                    and key not in ("source", "cluster_file_required", "error_rate")}
        settings.update({key: panel["validation_variant"][key] for key in PHYCLONE_VARIANT})
        settings["outlier_prob"] = fixed["outlier_configuration"]["outlier_prob"]
        return settings
    if tool == "conipher":
        return panel["conipher_settings"]
    return panel["tool_settings"][tool] if tool in ipp.TOOL_PANELS else panel["tool_settings"]


def template():
    def empty(fields):
        return {key: {"value": None, "source": None} for key in fields}

    return {"schema_version": 1, "frozen": False, "frozen_date": None, "settings_sha256": None,
            "resampling": empty(SETUP), "tools": {
                tool: {**empty(RESOURCE), "settings": empty(tool_defaults(tool))} for tool in ipp.TOOLS}}


def settings_hash(manifest):
    body = {key: value for key, value in manifest.items() if key != "settings_sha256"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def citation_exists(source, tool, root):
    if not isinstance(source, str):
        return False
    relative, _, anchor = source.partition("#")
    reports = {f"reports/{name}_pilot.md" for name in ((tool,) if tool else ipp.TOOLS)}
    if not anchor or relative not in reports or not (root / relative).is_file():
        return False
    headings = re.findall(r"^#{1,6} +(.+)$", (root / relative).read_text(), re.MULTILINE)
    return any(anchor == re.sub(r"[^\w -]", "", text.lower()).replace(" ", "-") for text in headings)


def check(manifest, root=ROOT, *, require_frozen=False):
    root = Path(root)
    if (not isinstance(manifest, dict) or manifest.keys() != template().keys()
            or type(manifest["schema_version"]) is not int or manifest["schema_version"] != 1
            or type(manifest["frozen"]) is not bool):
        raise ValueError("bad main settings schema")
    frozen = manifest["frozen"]
    if require_frozen and not frozen:
        raise ValueError("main-benchmark settings are not frozen")
    if frozen:
        frozen_date = manifest["frozen_date"]
        if not isinstance(frozen_date, str) or date.fromisoformat(frozen_date).isoformat() != frozen_date:
            raise ValueError("main settings need an ISO freeze date")
        if manifest["settings_sha256"] != settings_hash(manifest):
            raise ValueError("main settings hash mismatch")
    elif manifest["frozen_date"] is not None or manifest["settings_sha256"] is not None:
        raise ValueError("unfrozen settings cannot have a freeze date or hash")

    def fields(group, types, label, tool=None):
        if not isinstance(group, dict) or group.keys() != types.keys():
            raise ValueError(f"unknown or missing main settings key in {label}")
        for name, declaration in group.items():
            if not isinstance(declaration, dict) or declaration.keys() != {"value", "source"}:
                raise ValueError(f"bad declaration for {label}.{name}")
            value, source = declaration["value"], declaration["source"]
            if value is None and not frozen and source is None:
                continue
            kind = types[name]
            if (not (type(value) in (int, float) if kind is float else type(value) is kind)
                    or (type(value) is float and not math.isfinite(value))):
                raise ValueError(f"bad value for {label}.{name}")
            if not citation_exists(source, tool, root):
                raise ValueError(f"missing or unknown pilot citation for {label}.{name}")

    fields(manifest["resampling"], SETUP, "resampling")
    resampling = values(manifest["resampling"])
    if resampling["seed_bundles"] is not None and resampling["seed_bundles"] != list(range(1, 6)):
        raise ValueError("main settings must declare seed bundles 1–5")
    if resampling["B"] is not None and resampling["B"] < 1:
        raise ValueError("B must be positive")
    cases = resampling["beta_binomial_cases"]
    if cases is not None and (not cases or any(not isinstance(case, str) or not re.fullmatch(
            r"D[12]-[\w.-]+", case) for case in cases) or len(cases) != len(set(cases))):
        raise ValueError("beta-binomial scope needs distinct D1/D2 case IDs")

    tools = manifest["tools"]
    if not isinstance(tools, dict) or tools.keys() != set(ipp.TOOLS):
        raise ValueError("unknown or missing main settings tool key")
    for tool, configuration in tools.items():
        if not isinstance(configuration, dict) or configuration.keys() != RESOURCE.keys() | {"settings"}:
            raise ValueError(f"unknown or missing main settings key in {tool}")
        fields({key: configuration[key] for key in RESOURCE}, RESOURCE, tool, tool)
        defaults = tool_defaults(tool)
        fields(configuration["settings"], {key: type(value) for key, value in defaults.items()}, f"{tool}.settings", tool)
        resources = values({key: configuration[key] for key in RESOURCE})
        if any(resources[key] is not None and resources[key] <= 0 for key in ("inference_seconds", "extraction_seconds")):
            raise ValueError(f"{tool} safety limits must be positive")
        if resources["memory"] is not None and not re.fullmatch(r"[1-9][0-9]*[bkmg]?", resources["memory"]):
            raise ValueError(f"{tool} memory must be a positive Docker byte quantity")
        if tool == "fastbe" and resources["deterministic"] is False:
            raise ValueError("fastBE is deterministic")
    return manifest


def values(group):
    return {name: declaration["value"] for name, declaration in group.items()}


def require(root=ROOT):
    path = Path(root) / MANIFEST
    if not path.is_file():
        raise ValueError("main-benchmark settings manifest is missing")
    return check(ipp.read_json(path), root, require_frozen=True)


def freeze(root=ROOT, *, today=None):
    root = Path(root)
    path = root / MANIFEST
    current = check(ipp.read_json(path), root)
    if current["frozen"]:
        raise ValueError("main settings are already frozen")
    manifest = {**current, "frozen": True, "frozen_date": (today or date.today()).isoformat()}
    manifest["settings_sha256"] = settings_hash(manifest)
    check(manifest, root, require_frozen=True)
    with NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            json.dump(manifest, handle, indent=2, allow_nan=False)
            handle.write("\n")
            handle.close()
            if ipp.read_json(path) != current:
                raise ValueError("main settings changed during freeze")
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
    return manifest


def configure(tool, panel, job, manifest):
    configuration = manifest["tools"][tool]
    native = values(configuration["settings"])
    job = {**job, "settings": native, "label": "frozen-main"}
    budget = panel["budget"][tool] if tool in ipp.TOOL_PANELS else panel["budget"]
    budget.update(main_inference_seconds=configuration["inference_seconds"]["value"],
                  main_extraction_seconds=configuration["extraction_seconds"]["value"],
                  memory=configuration["memory"]["value"], main_cpu_hours=float("inf"))
    panel["settings_sha256"] = manifest["settings_sha256"]
    if tool == "phyclone":
        phyclone = panel["phyclone_settings"]
        phyclone.update({key: value for key, value in native.items()
                         if key not in (*PHYCLONE_VARIANT, "outlier_prob")})
        phyclone["outlier_configuration"]["outlier_prob"] = native["outlier_prob"]
        job["settings"] = {key: native[key] for key in PHYCLONE_VARIANT}
        job["settings"]["seed_bundle"] = job["bundle"]
    elif tool == "conipher":
        effort = native["n_clusters_to_move"]
        panel["conipher_settings"] = native
        job.update(n_clusters_to_move=effort, path="primary" if effort == 5 else "direct")
    return job


def bundles(tool, manifest):
    return [1] if manifest["tools"][tool]["deterministic"]["value"] else manifest["resampling"]["seed_bundles"]["value"]


def admit(tool, panel, job, root, *, replicated=False):
    manifest = require(root)
    variant = panel.get("robustness_variant")
    if variant is not None:
        if replicated:
            raise ValueError("robustness variants use original inputs")
        import robustness_plan

        budget = panel["budget"][tool] if tool in ipp.TOOL_PANELS else panel["budget"]
        manifest = robustness_plan.configure(tool, manifest, variant, robustness_plan.require(root),
                                             job["case_id"], budget)
    if panel.get("settings_sha256", manifest["settings_sha256"]) != manifest["settings_sha256"]:
        raise ValueError("planned main settings and settings lock differ")
    allowed = [1] if replicated else bundles(tool, manifest)
    if type(job["bundle"]) is not int or job["bundle"] not in allowed:
        raise ValueError(f"undeclared main seed bundle for {tool}")
    if panel.get("input_policy") != "v2":
        raise ValueError("main runs require verified v2 inputs")
    panel = copy.deepcopy(panel)
    job = configure(tool, panel, job, manifest)
    if variant is not None:
        job["robustness_variant"] = variant
    return panel, job


def run_id(tool, case_id, mode, bundle, settings_sha256):
    return f"{tool}-{case_id}-{mode}-main-b{bundle}-{settings_sha256[:16]}"


def capture(result, root, settings_sha256):
    """Keep the native convergence artifacts and their exact hash provenance with the result."""
    result["settings_sha256"] = settings_sha256
    files, records = {}, {}
    for relative in result["execution_records"]:
        record = root / relative
        require_local_inputs(root, [record])
        records[relative] = c.sha256(record)
        out = record.parent / "out"
        for name in ipp.read_json(record)["artifacts"]:
            artifact = out / name
            require_local_inputs(out, [artifact])
            files[str(artifact.relative_to(root))] = c.sha256(artifact)
    result.update(execution_record_sha256=records, native_artifact_sha256=files)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "freeze"))
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    try:
        manifest = freeze(args.root) if args.action == "freeze" else check(
            ipp.read_json(args.root / MANIFEST), args.root)
    except (ValueError, OSError, KeyError) as exc:
        print(f"main settings {args.action} failed: {exc}", file=sys.stderr)
        return 1
    print(f"main settings {args.action} OK ({'frozen' if manifest['frozen'] else 'unfrozen'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
