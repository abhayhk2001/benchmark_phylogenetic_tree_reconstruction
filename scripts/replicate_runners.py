"""Run the existing reconstruction adapters on isolated count replicates."""
from __future__ import annotations

from functools import partial
import importlib
from pathlib import Path

import canonical as c
import count_bootstrap as cb
import input_policy_panel as ipp
from run_in_env import require_local_inputs

SMOKE_PHASE = "bootstrap-smoke"
EXTRACTORS = {
    "phyclone": "phyclone_trace.py",
    "conipher": "conipher_extract.R",
    "pairtree": "morris_extract.py",
    "orchard": "morris_extract.py",
}


def identity(run_id, case_dir, mode):
    metadata = ipp.read_json(case_dir / "metadata.json")
    provenance = metadata["count_resampling"]
    resampler, index = provenance["resampler"], provenance["replicate"]
    seed = cb.tool_seed(metadata["case_id"], index)
    expected_mode = mode if resampler == cb.BETABINOMIAL else None
    if (provenance["seed"] != cb.replicate_seed(resampler, metadata["case_id"], index)
            or provenance["tool_seed"] != seed or provenance["preprocessing_mode"] != expected_mode):
        raise ValueError("replicate provenance does not match the requested tool seed or mode")
    return f"{run_id}-rep{resampler}-b{index:04d}", seed


def artifact_hashes(directory):
    artifact = directory / "artifact.json"
    files = ipp.read_json(artifact)["files"]
    require_local_inputs(directory, [directory])
    hashes = {"artifact.json": c.sha256(artifact)}
    for name, info in files.items():
        if Path(name).name != name:
            raise ValueError("invalid adapter artifact filename")
        digest = info["sha256"] if isinstance(info, dict) else info
        if c.sha256(directory / name) != digest:
            raise ValueError(f"adapter artifact hash mismatch: {name}")
        hashes[name] = digest
    return hashes


def declaration(replicate_root, tool, case_id, mode):
    case_dir = replicate_root / c.policy_root("canonical", "v2") / case_id
    derived = replicate_root / c.policy_root("derived", "v2") / case_id / mode
    require_local_inputs(replicate_root, [case_dir, derived])
    return {
        "canonical_hashes": cb.case_hashes(case_dir),
        "partition_hashes": ({} if tool == "conipher" and mode == c.RECOMMENDED_MODE
                             else artifact_hashes(derived / "bundle-1")),
        "tool_inputs": {tool: artifact_hashes(derived / ipp.EXPORTS[tool][0])},
    }


def qualification_job(tool, panel, case_id, mode):
    job = {"case_id": case_id, "mode": mode, "bundle": 1, "label": "default",
           "same_seed_repeat": False, "repeat": 1}
    if tool == "phyclone":
        job["settings"] = panel["validation_variant"]
    elif tool == "conipher":
        job.update(n_clusters_to_move=5, path="integrated" if mode == c.RECOMMENDED_MODE else "primary")
    else:
        job["settings"] = panel["tool_settings"][tool] if tool in ipp.TOOL_PANELS else panel["tool_settings"]
    return job


def stage_input(source, destination):
    stage_bytes(source.read_bytes(), destination)


def stage_bytes(payload, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.is_symlink():
        raise ValueError(f"replicate input cannot be a symlink: {destination}")
    if destination.exists():
        if destination.read_bytes() != payload:
            raise ValueError(f"replicate input has changed: {destination}")
    else:
        destination.write_bytes(payload)


def run(tool, *, case_id, mode, phase, tool_seed, replicate_root, resampler, replicate,
        root, lock_panel=None, settings=None, images=None):
    case_dir = replicate_root / c.policy_root("canonical", "v2") / case_id
    require_local_inputs(replicate_root, [case_dir])
    metadata = ipp.read_json(case_dir / "metadata.json")
    provenance = metadata["count_resampling"]
    if ((metadata["case_id"], provenance["resampler"], provenance["replicate"], provenance["tool_seed"])
            != (case_id, resampler, replicate, tool_seed)):
        raise ValueError("replicate does not match the scheduled job")
    return run_prepared(tool, case_id, mode, phase, root, replicate_root,
                        replicate_root=replicate_root, lock_panel=lock_panel, settings=settings, images=images)


def run_prepared(tool, case_id, mode, phase, root, workspace, *, replicate_root=None, lock_panel=None,
                 settings=None, images=None):
    runner = importlib.import_module(f"run_{tool}")
    panel = ipp.frozen_panel(tool, root)
    if images is not None:
        if phase not in (ipp.PHASE, SMOKE_PHASE) or workspace == root:
            raise ValueError("local image locks require an isolated qualification workspace")
        if tool in (*ipp.TOOL_PANELS, "fastbe"):
            identity = panel["identity"][tool] if tool in ipp.TOOL_PANELS else panel["identity"]
            identity["image_id"] = images[tool]
    case_dir = workspace / c.policy_root("canonical", "v2") / case_id
    require_local_inputs(workspace, [case_dir])
    metadata = ipp.read_json(case_dir / "metadata.json")
    if mode not in c.case_modes(metadata):
        raise ValueError("mode is not declared for this case")
    panel.update(input_policy="v2", replicate_root=workspace,
                 v2_cases={(case_id, mode): declaration(workspace, tool, case_id, mode)})
    entry = {"panel_id": case_id, "preprocessing_modes": c.case_modes(metadata)}
    job = qualification_job(tool, panel, case_id, mode)
    if settings is not None:
        panel["settings_sha256"] = settings["settings_sha256"]
    else:
        budget = panel["budget"][tool] if tool in ipp.TOOL_PANELS else panel["budget"]
        budget.update({f"{phase}_inference_seconds": ipp.CAPS["inference_seconds"],
                       f"{phase}_extraction_seconds": ipp.CAPS["extraction_seconds"],
                       f"{phase}_cpu_hours": (ipp.CAPS["inference_seconds"] + ipp.CAPS["extraction_seconds"]) / 3600})
    if tool in ipp.TOOL_PANELS:
        panel["validation_outcomes"][tool] = [job]
    elif tool != "phyclone":
        panel["validation_outcomes"] = [job]
    if tool in EXTRACTORS:
        relative = Path("scripts") / EXTRACTORS[tool]
        require_local_inputs(workspace, [workspace / relative])
        stage_input(root / relative, workspace / relative)
    args = (entry, mode, job["settings"]) if tool == "phyclone" else (job,)
    result = runner.run_case(panel, *args, phase=phase, lock_panel=lock_panel, replicate_root=replicate_root)
    return {**result, "run_dir": str((workspace / "runs" / result["run_id"]).relative_to(root))}


def bindings(root=ipp.ROOT, *, lock_panel=None, settings=None, images=None):
    return {tool: partial(run, tool, root=Path(root), lock_panel=lock_panel, settings=settings, images=images)
            for tool in cb.EXPORT_TOOLS}


def tree_outputs(root, allowed_root, relative, method, case_id, mode, phase, *, run_id=None):
    """Load only the validated tree artifacts belonging to the ledger job."""
    import consensus

    try:
        directory = root / relative
        if not directory.resolve().is_relative_to(allowed_root) or not directory.name.startswith(f"{method}-"):
            raise ValueError("unexpected native run path")
        run_id = run_id or directory.name
        record_path = directory / "result.json"
        require_local_inputs(allowed_root, [record_path])
        outcome = ipp.read_json(record_path)
        if (outcome["failure_class"] is not None or outcome["case_id"] != case_id or
                outcome["preprocessing_mode"] != mode or outcome["phase"] != phase or
                outcome["run_id"] != run_id or run_id != directory.name or outcome["input_policy"] != "v2"):
            raise ValueError("native outcome is not validated for the requested job")
        stage = directory.parent
        if method in ipp.TOOL_PANELS:
            path = directory / "pairs/canonical_trees.json"
        elif method == "phyclone":
            path = stage / f"{run_id}-summaries/out/trace_validation.json"
        elif method == "fastbe":
            path = directory / "pairs/canonical_tree.json"
        else:
            path = stage / f"{run_id}-extraction/out/native.json"
        require_local_inputs(allowed_root, [path])
        payload = ipp.read_json(path)
        if method == "conipher":
            from conipher_adapter import integrated_assignments, map_native
            from phyclone_preprocess import table

            prepared = stage.parent / c.policy_root("derived", "v2") / case_id / mode / "conipher"
            require_local_inputs(stage.parent, [prepared])
            artifact = ipp.read_json(prepared / "artifact.json")
            if c.sha256(prepared / "artifact.json") != outcome["input_artifact_sha256"]:
                raise ValueError("original CONIPHER input artifact changed")
            artifact_hashes(prepared)
            mappings = table(prepared / "id_mapping.tsv")
            clusters, excluded = artifact["input_clusters"], ipp.read_json(prepared / "exclusions.json")
            if mode == c.RECOMMENDED_MODE:
                name = f"{artifact['native_case']}.SCoutput.CLEAN.tsv"
                partition = stage / f"{run_id}-inference/out/Clustering" / name
                require_local_inputs(allowed_root, [partition])
                if c.sha256(partition) != outcome["native_partition_sha256"]:
                    raise ValueError("integrated CONIPHER partition changed")
                mappings, clusters, excluded = integrated_assignments(partition, mappings, excluded)
            payload = map_native(payload, mappings, clusters, excluded)
        representative, native = consensus.native_outputs(method, payload)
        for tree in (representative, *native):
            c.validate_tree(tree)
        return run_id, representative, native
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return None


def collect(ledger, *, root=ipp.ROOT):
    """Yield one case/method/resampler group in planned replicate-index order."""
    from bootstrap_execution import load_ledger

    root = Path(root).resolve()
    path, plan, rows = load_ledger(ledger, root)
    identity = plan["identity"]
    mode, phase = identity["mode"], identity["phase"]
    original_phase = ipp.PHASE if phase == SMOKE_PHASE else phase
    keys = sorted({key[:3] for key in rows})
    for case_id, resampler, method in keys:
        replicas = []
        for index in range(identity["replicates"]):
            row = rows[case_id, resampler, method, index]
            output = None
            if row["status"] == "completed":
                output = tree_outputs(root, path.parent, row["run_dir"], method, case_id, mode, phase,
                                      run_id=row["run_id"])
            replicas.append(output[1] if output else None)
        original = plan["original_runs"].get(case_id, {}).get(method)
        outputs = tree_outputs(root, root / "runs", original, method, case_id, mode, original_phase) if original else None
        group = {"case_id": case_id, "method": method, "resampler": resampler, "mode": mode,
                 "replicates": replicas, "original": outputs,
                 "status": "ready" if outputs else "not_selectable"}
        yield group, path
