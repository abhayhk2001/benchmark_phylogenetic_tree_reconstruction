"""Qualification and production plans for paired count-resampling runs."""
from __future__ import annotations

from collections import Counter
import fcntl
import hashlib
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

import canonical as c
import count_bootstrap as cb
import evaluation_panels
import input_policy_panel as ipp
import main_settings
import replicate_runners as rr
from run_in_env import checksum_tree, require_local_inputs

LEDGERS = Path("runs/count-bootstrap")


def valid_case_id(case_id):
    return isinstance(case_id, str) and bool(case_id) and Path(case_id).name == case_id and case_id not in (".", "..")


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def write_text(path, text):
    with NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        try:
            file.write(text)
            file.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def original_runs(root, cases, mode, methods, phase, settings_sha256):
    originals = {}
    for case_id in cases:
        originals[case_id] = {}
        for method in methods:
            # Use the original v2 qualification run, or the first main seed bundle.
            prefix = f"{method}-{case_id}-{mode}-{ipp.PHASE if phase == rr.SMOKE_PHASE else phase}-b1-"
            for result in sorted((root / "runs").glob(f"{prefix}*/result.json")):
                record = ipp.read_json(result)
                if (record["case_id"] == case_id and record["preprocessing_mode"] == mode
                        and record.get("input_policy") == "v2" and record["failure_class"] is None
                        and record["run_id"] == result.parent.name
                        and (phase == rr.SMOKE_PHASE or record.get("settings_sha256") == settings_sha256)):
                    originals[case_id][method] = str(result.parent.relative_to(root))
                    break
    return originals


def rho_records(cases, mode, root, pool):
    estimates, collections = {}, {}
    for case_id in pool:
        checks = cb.shared_clusters(case_id, mode, root=root)
        if checks is None:
            if case_id in cases:
                raise ValueError(f"original bundle-1 partition required for beta-binomial dispersion: {case_id}")
            continue
        metadata, observations = c.read_case(root / c.policy_root("canonical", "v2") / case_id)
        clusters, excluded = checks
        estimates[case_id] = cb.estimate_rho(observations, clusters, input_policy="v2", excluded=excluded)
        family = metadata.get("family")
        collections[case_id] = cb.collection(case_id, family) if family else cb.archived_collection(case_id)
    resolved = cb.apply_fallbacks(estimates, collections)
    return {case: resolved[case] for case in cases}


def replicate_inputs(replicate, case_id, mode):
    case = replicate / c.policy_root("canonical", "v2") / case_id
    derived = replicate / c.policy_root("derived", "v2") / case_id / mode
    require_local_inputs(replicate, [case, derived])
    files = cb.case_hashes(case)
    if mode == "synthetic-oracle":
        files["evaluation/evaluation.json"] = c.sha256(case / "evaluation/evaluation.json")
    return {"canonical": files, "derived": checksum_tree([derived])}


def verified_workspace(directory, job):
    workspace = directory
    while True:
        mode = job["mode"]
        replicate = cb.replicate_root(workspace, job["resampler"], job["case_id"], job["replicate"],
                                      mode if job["resampler"] == cb.BETABINOMIAL else None)
        receipt = replicate / "inputs.json"
        if not receipt.is_file():
            return workspace
        try:
            inputs = replicate_inputs(replicate, job["case_id"], mode)
        except (OSError, ValueError) as exc:
            inputs = {"error": str(exc)}
        if ipp.read_json(receipt) == inputs:
            return workspace
        version = digest({"workspace": str(workspace.relative_to(directory)), "job": job, "inputs": inputs})
        workspace = directory / "revisions" / version


def run_resumable(directory, root, identity, *, settings, rho, beta_cases, runners, prepare):
    mode = identity["mode"]
    prepare_export = prepare or (lambda replicate, case_id: cb.export_replicate(replicate, case_id, mode, root=root))

    def prepare_inputs(replicate, case_id):
        receipt = replicate / "inputs.json"
        if not receipt.is_file():
            prepare_export(replicate, case_id)
            current = replicate_inputs(replicate, case_id, mode)
            write_text(receipt, json.dumps(current, sort_keys=True) + "\n")

    def reusable(method, runner):
        def execute(**job):
            replicate = job["replicate_root"]
            inputs_sha256 = c.sha256(replicate / "inputs.json")
            checkpoint = replicate / "runs" / f"{method}.json"
            if checkpoint.is_file():
                saved = ipp.read_json(checkpoint)
                if saved["inputs_sha256"] == inputs_sha256 and saved["result_sha256"] == result_hash(saved["result"]):
                    return saved["result"]
            result = runner(**job)
            checkpoint.parent.mkdir(exist_ok=True)
            write_text(checkpoint, json.dumps({"inputs_sha256": inputs_sha256, "result": result,
                                               "result_sha256": result_hash(result)}, allow_nan=False) + "\n")
            return result
        return execute

    def result_hash(result):
        if result.get("run_dir") is None:
            return None
        path = root / result["run_dir"] / "result.json"
        return c.sha256(path) if path.is_file() else None

    bindings = runners or rr.bindings(root, lock_panel=identity["panel"], settings=settings)
    return cb.drive(
        identity["cases"], identity["replicates"], identity["resamplers"], identity["methods"],
        mode=mode, phase=identity["phase"], panel=identity["panel"], root=root, rho_records=rho,
        runners={tool: reusable(tool, runner) for tool, runner in bindings.items()}, prepare=prepare_inputs,
        workspace=directory, beta_cases=beta_cases, choose_workspace=lambda job: verified_workspace(directory, job),
    )


def run_plan(root, cases, mode, replicates, resamplers, phase, settings_sha256, *,
             panel=None, settings=None, rho=None, runners=None, prepare=None, beta_cases=None, panel_sha256=None):
    root = Path(root).resolve()
    cases, resamplers = tuple(cases), tuple(resamplers)
    if (not cases or len(cases) != len(set(cases)) or type(replicates) is not int or replicates < 1
            or not resamplers or len(resamplers) != len(set(resamplers)) or set(resamplers) - set(cb.RESAMPLERS)
            or mode not in c.MODES):
        raise ValueError("need distinct case IDs and resamplers, an allowed mode and a positive replicate count")
    methods = cb.EXPORT_TOOLS
    sources = {}
    for case_id in cases:
        if not valid_case_id(case_id):
            raise ValueError("invalid canonical case identifier")
        case = root / c.policy_root("canonical", "v2") / case_id
        require_local_inputs(root, [case])
        metadata = ipp.read_json(case / "metadata.json")
        c.require_policy("v2", metadata)
        if metadata["case_id"] != case_id or mode not in c.case_modes(metadata):
            raise ValueError(f"case identity or preprocessing mode is not declared: {case_id}")
        sources[case_id] = cb.case_hashes(case)
        if mode == "synthetic-oracle":
            sources[case_id]["evaluation/evaluation.json"] = c.sha256(case / "evaluation/evaluation.json")
    identity = {"cases": sorted(cases), "mode": mode, "replicates": replicates,
                "resamplers": list(resamplers), "methods": list(methods), "phase": phase,
                "settings_sha256": settings_sha256, "sources": sources, "rho": rho, "panel": panel}
    if panel_sha256 is not None:
        identity.update(panel_sha256=panel_sha256, beta_cases=sorted(beta_cases))
    directory = root / LEDGERS / phase / digest(identity)
    require_local_inputs(root, [directory])
    directory.mkdir(parents=True, exist_ok=True)
    ledger = directory / "outcomes.jsonl"
    with (directory / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        plan_file = directory / "plan.json"
        if not plan_file.exists():
            plan = {"identity": identity, "original_runs": original_runs(root, cases, mode, methods, phase, settings_sha256)}
            write_text(plan_file, json.dumps(plan, indent=2, sort_keys=True, allow_nan=False) + "\n")
        outcomes = run_resumable(directory, root, identity, settings=settings, rho=rho, beta_cases=beta_cases,
                                 runners=runners, prepare=prepare)
        records = []
        for outcome in outcomes:
            result = outcome.pop("result", {})
            records.append({**outcome, "run_id": result.get("run_id"), "run_dir": result.get("run_dir")})
        write_text(ledger, "".join(json.dumps(row, sort_keys=True, allow_nan=False) + "\n" for row in records))
    summary = dict(sorted(Counter(row["failure_class"] or row["status"] for row in records).items()))
    print(f"{len(records)} outcomes: {summary}", flush=True)
    return ledger


def smoke(cases, mode, replicates, *, root=ipp.ROOT):
    root = Path(root).resolve()
    entries, _ = ipp.catalog(root)
    if set(cases) - entries.keys():
        raise ValueError("smoke only accepts archived qualification cases")
    if replicates < 1:
        raise ValueError("replicate count must be positive")
    pool = [case for case, entry in entries.items() if mode in entry["preprocessing_modes"]
            and (root / c.policy_root("canonical", "v2") / case / "metadata.json").is_file()]
    settings_sha256 = digest({"panels": ipp.source_hashes(root), "caps": ipp.CAPS})
    return run_plan(root, cases, mode, replicates, cb.RESAMPLERS, rr.SMOKE_PHASE, settings_sha256,
                    rho=rho_records(cases, mode, root, pool))


def production(cases, mode, *, root=ipp.ROOT):
    root = Path(root).resolve()
    if not cases:
        raise ValueError("at least one uncertainty case is required")
    panel = evaluation_panels.require(cases[0], panel="uncertainty", root=root)
    selected = evaluation_panels.listed(panel, "uncertainty")
    if set(cases) - selected:
        raise ValueError("requested case is not in the locked uncertainty panel")
    frozen = main_settings.require(root)
    controls = main_settings.values(frozen["resampling"])
    scope = set(controls["beta_binomial_cases"])
    if scope - selected:
        raise ValueError("beta-binomial scope includes cases outside the uncertainty panel")
    beta_cases = sorted(scope.intersection(cases))
    rho = rho_records(beta_cases, mode, root, sorted(scope)) if beta_cases else None
    return run_plan(root, cases, mode, controls["B"], cb.RESAMPLERS if beta_cases else (cb.BINOMIAL,),
                    evaluation_panels.MAIN_PHASE, frozen["settings_sha256"], panel="uncertainty", settings=frozen,
                    rho=rho, beta_cases=beta_cases, panel_sha256=panel["panel_sha256"])


def load_ledger(path, root):
    path = Path(path).resolve()
    if path.name != "outcomes.jsonl" or not path.is_relative_to(root / LEDGERS):
        raise ValueError("the outcome ledger must be under runs/count-bootstrap")
    plan = ipp.read_json(path.with_name("plan.json"))
    identity = plan["identity"]
    if path.parent != root / LEDGERS / identity["phase"] / digest(identity):
        raise ValueError("ledger path and invocation hash differ")
    if (identity["mode"] not in c.MODES or not all(map(valid_case_id, identity["cases"]))
            or set(identity["methods"]) - set(cb.EXPORT_TOOLS)
            or set(identity["resamplers"]) - set(cb.RESAMPLERS)):
        raise ValueError("unknown method, mode or resampler in the ledger")
    beta_cases = identity.get("beta_cases", identity["cases"])
    expected = {(case_id, resampler, method, index)
                for case_id in identity["cases"] for resampler in identity["resamplers"]
                if resampler != cb.BETABINOMIAL or case_id in beta_cases
                for method in identity["methods"] for index in range(identity["replicates"])}
    rows = {}
    with path.open() as stream:
        for line in stream:
            record = json.loads(line)
            key = tuple(record[field] for field in ("case_id", "resampler", "method", "replicate"))
            if (key in rows or key not in expected or type(key[-1]) is not int
                    or record["phase"] != identity["phase"] or record["mode"] != identity["mode"]
                    or record["status"] not in ("completed", "run_failed")):
                raise ValueError("unexpected or duplicate outcome in count-bootstrap ledger")
            rows[key] = record
    if rows.keys() != expected:
        raise ValueError("outcome ledger is missing planned replicates")
    return path, plan, rows
