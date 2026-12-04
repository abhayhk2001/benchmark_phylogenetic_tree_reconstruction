import hashlib
import importlib
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

from test_count_bootstrap import case, observation

import canonical as c
import count_bootstrap as cb
import input_policy_panel as ipp
import replicate_runners as rr
from run_in_env import require_local_inputs


MODE = "synthetic-oracle"
ENTRY = {"panel_id": "tiny", "preprocessing_modes": [MODE]}
# Digests of the original runners' jobs, run IDs, commands, settings and input hashes.
BASELINE = {
    "phyclone": "57599bd52dcf76d8a9c9c984dd062c75331c0648c2524494b46ca056491b5708",
    "conipher": "45669dd34f00b2568c05970b572a94c600c852e2edaa31b281f85b6e10d5ceb9",
    "pairtree": "d24fc4d27380225d8e9f27e446e1647d43f4544e0770a0a1436ca1c4fd92fbce",
    "orchard": "206be6ecbd52b14d3a795a4892615475880b70993485fb3ec165b5310767c37c",
    "fastbe": "d6ec39943ba02d6515a3269e4d1324bf78145e1f4814aebebbffc28d203d9fa8",
}


def fixture_case(root, case_id="tiny"):
    metadata, rows = case([observation("a", "s", 45, 100, 0), observation("b", "s", 20, 100, 1)])
    metadata["case_id"] = case_id
    for row in rows:
        row["case_id"] = case_id
    metadata["preprocessing_modes"] = [MODE]
    case_dir = root / c.policy_root("canonical", "v2") / case_id
    c.write_case(case_dir, metadata, rows,
                 {"truth_tree": {"nodes": [{"id": 1, "snvs": ["a"]}, {"id": 2, "snvs": ["b"]}]}})
    return case_dir


class RunnerInputTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        shutil.copytree(ipp.ROOT / "manifests", self.root / "manifests")
        self.case_dir = fixture_case(self.root)
        with mock.patch.object(ipp, "catalog", return_value=({"tiny": ENTRY}, {})):
            cb.export_replicate(self.root, "tiny", MODE, root=self.root)
        self.derived = self.root / c.policy_root("derived", "v2") / "tiny" / MODE

    def panel_and_job(self, tool):
        panel = ipp.frozen_panel(tool, self.root)
        job = {"case_id": "tiny", "mode": MODE, "bundle": 1, "label": "default",
               "same_seed_repeat": False, "repeat": 1}
        if tool == "phyclone":
            job["settings"] = panel["validation_variant"]
        elif tool == "conipher":
            job.update(n_clusters_to_move=5, path="primary")
            panel["validation_outcomes"] = [job]
        elif tool in ipp.TOOL_PANELS:
            job["settings"] = panel["tool_settings"][tool]
            panel["validation_outcomes"][tool] = [job]
        else:
            job["settings"] = panel["tool_settings"]
            panel["validation_outcomes"] = [job]
        partition = self.derived / "bundle-1"
        export = self.derived / ipp.EXPORTS[tool][0]
        panel.update(input_policy="v2", v2_cases={("tiny", MODE): {
            "canonical_hashes": cb.case_hashes(self.case_dir),
            "partition_hashes": ipp.hashes(partition, ("artifact.json", *ipp.read_json(partition / "artifact.json")["files"])),
            "tool_inputs": {tool: ipp.hashes(export, ("artifact.json", *ipp.read_json(export / "artifact.json")["files"]))}}})
        return panel, job

    def exercise(self, tool, panel, job, **kwargs):
        runner = importlib.import_module(f"run_{tool}")
        invoked = []

        def execute(*args, **_kwargs):
            offset = 1 if tool in ("pairtree", "orchard", "conipher") else 0
            run_id, inputs, command, settings, *allocation = args[2 + offset:]
            invoked.append({"run_id": run_id, "inputs": runner.checksum_tree(inputs),
                            "command": command, "settings": settings, "allocation": allocation})
            raise runner.CaseFailure("timeout", "fixture timeout")

        with mock.patch.object(runner, "ROOT", self.root), mock.patch.object(runner, "execute", execute), redirect_stdout(io.StringIO()):
            args = (ENTRY, MODE, job["settings"]) if tool == "phyclone" else (job,)
            result = runner.run_case(panel, *args, **kwargs)
        self.assertEqual(result["failure_class"], "timeout")
        self.assertEqual(len(invoked), 1)
        payload = json.dumps({"job": job, "result": result["run_id"], "execution": invoked[0]}, sort_keys=True)
        return hashlib.sha256(payload.encode()).hexdigest()

    def test_default_run_ids_jobs_and_input_hashes_match_baseline(self):
        for tool in cb.EXPORT_TOOLS:
            with self.subTest(tool=tool):
                panel, job = self.panel_and_job(tool)
                self.assertEqual(self.exercise(tool, panel, job), BASELINE[tool])

    def test_replicate_seeds_and_all_hashed_mounts(self):
        replicate_case = cb.write_replicate(self.case_dir, cb.BINOMIAL, 3, root=self.root)
        replicate = cb.replicate_root(self.root, cb.BINOMIAL, "tiny", 3)
        self.assertTrue(replicate_case.is_relative_to(replicate))
        with mock.patch.object(ipp, "catalog", return_value=({"tiny": ENTRY}, {})):
            cb.export_replicate(replicate, "tiny", MODE, root=self.root)
        for script in set(rr.EXTRACTORS.values()):
            rr.stage_input(ipp.ROOT / "scripts" / script, self.root / "scripts" / script)
        seed = cb.tool_seed("tiny", 3)
        for tool, binding in rr.bindings(self.root).items():
            with self.subTest(tool=tool):
                runner = importlib.import_module(f"run_{tool}")
                mounts = []

                def execute(panel, phase, *args, **kwargs):
                    stage = kwargs.get("stage", "inference")
                    if tool in ("pairtree", "orchard", "conipher"):
                        stage, *args = args
                    run_id, inputs, command, settings, *rest = args
                    require_local_inputs(replicate, inputs)
                    self.assertTrue(runner.checksum_tree(inputs))
                    self.assertEqual(panel["replicate_root"], replicate)
                    mounts.append(stage)
                    if stage == "extraction":
                        raise runner.CaseFailure("timeout", "fixture timeout")
                    if tool == "fastbe":
                        self.assertNotIn("--seed", command)
                        raise runner.CaseFailure("timeout", "fixture timeout")
                    self.assertEqual(rest[0], seed)
                    self.assertIn(f"set.seed({seed})" if tool == "conipher" else str(seed), " ".join(command))
                    output = replicate / "runs" / run_id / "out"
                    output.mkdir(parents=True)
                    for name in ("result.tree.RDS", "results.npz", "trace.h5"):
                        (output / name).write_text("fixture")
                    (output / "rng.json").write_text("{}")
                    return output

                with mock.patch.object(runner, "ROOT", self.root), \
                        mock.patch.object(runner, "execute", execute), redirect_stdout(io.StringIO()):
                    result = binding(case_id="tiny", mode=MODE, phase=rr.SMOKE_PHASE, tool_seed=seed,
                                     replicate_root=replicate, resampler=cb.BINOMIAL, replicate=3)
                self.assertEqual(result["failure_class"], "timeout")
                self.assertIsNone(result["seed"]) if tool == "fastbe" else self.assertEqual(result["seed"], seed)
                self.assertTrue(result["run_id"].endswith(f"-rep{cb.BINOMIAL}-b0003"))
                self.assertEqual(mounts, ["inference"] if tool == "fastbe" else ["inference", "extraction"])

    def test_isolation_rejects_symlinks_inside_a_mount(self):
        replicate = self.root / "replicate"
        replicate.mkdir()
        (replicate / "outside").symlink_to(self.case_dir, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "symlink"):
            require_local_inputs(replicate, [replicate])
