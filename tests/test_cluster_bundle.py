"""Cluster bundle allowlist: restricted data and local-only images never enter the bundle."""
import hashlib
import io
import json
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import cluster_bundle


class ClusterBundleTests(unittest.TestCase):
    def test_default_bundle_refuses_d3_and_local_only_tools_in_data(self):
        for code, data in ((["scripts/x.py"], ["data/canonical-v2/D3-abc/case.json"]),
                           ([], ["data/raw/D3/20221109_TRACERx421_mutation_table.fst"]),
                           ([], ["data/d3/panel_resolution.json"]),
                           (["tests/fixtures/D3-abc.json"], []),
                           ([], ["data/derived-v2/D1-x/mode/bundle-1/fastbe/artifact.json"]),
                           ([], ["data/generated/pearsim/slot.json"])):
            with self.subTest(code=code, data=data), self.assertRaises(ValueError):
                cluster_bundle.refuse_restricted(code, data)
        cluster_bundle.refuse_restricted(["scripts/run_fastbe.py", "scripts/load_d3.py"],
                                         ["data/canonical-v2/D2-p2_wgs-p2/case.json"])

    def test_d3_opt_in_admits_only_the_d3_roots(self):
        allowed = ["data/raw/D3/20221109_TRACERx421_phylogenetic_trees.rds", "data/d3/panel_resolution.json",
                   "data/canonical/D3-selected/metadata.json", "data/canonical/D3-selection.json",
                   "data/canonical-v2/D3-abc/metadata.json", "data/reference/D3-selected/truth/pairs.tsv.gz"]
        cluster_bundle.refuse_restricted([], allowed, d3=True)
        for code, data in ((["tests/fixtures/D3-abc.json"], []),          # code never names D3
                           ([], ["data/extracted/D3/figurecode/x.R"]),    # no consumer: not a D3 root
                           ([], ["runs/d3-audit/D3-x/out.json"]),
                           ([], ["data/derived/D3-selected/m/bundle-1/fastbe/in.tsv"])):
            with self.subTest(code=code, data=data), self.assertRaises(ValueError):
                cluster_bundle.refuse_restricted(code, data, d3=True)

    def test_d3_files_follow_the_consumer_roots(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("data/raw/D3/trees.rds", "data/extracted/D3/figurecode/x.R", "data/canonical/D3-selection.json",
                         "data/canonical/D3-selected/metadata.json", "data/canonical/D2-p2_wgs-p2/metadata.json",
                         "data/derived/D3-selected/m/bundle-1/data.tsv", "data/derived/D3-selected/m/bundle-1/fastbe/in.tsv",
                         "data/derived/D3-selected/m/bundle-1/morris/in.ssm", "data/canonical-v2/D3-abc/metadata.json"):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text("x")
            files = cluster_bundle.d3_files(root)
        self.assertEqual(sorted(files), ["data/canonical-v2/D3-abc/metadata.json", "data/canonical/D3-selected/metadata.json",
                                 "data/canonical/D3-selection.json", "data/derived/D3-selected/m/bundle-1/data.tsv",
                                 "data/raw/D3/trees.rds"])

    def test_data_files_follow_case_allowlist_and_skip_other_tool_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("data/canonical-v2/D2-p2_wgs-p2/case.json", "data/canonical-v2/D3-abc/case.json",
                         "data/derived-v2/D2-p2_wgs-p2/m/bundle-1/data.tsv",
                         "data/derived-v2/D2-p2_wgs-p2/m/bundle-1/fastbe/in.tsv",
                         "data/derived-v2/D2-p2_wgs-p2/m/bundle-1/morris/in.ssm"):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text("x")
            files = cluster_bundle.data_files(root, cases=("D2-p2_wgs-p2",))
        self.assertEqual(files, ["data/canonical-v2/D2-p2_wgs-p2/case.json",
                                 "data/derived-v2/D2-p2_wgs-p2/m/bundle-1/data.tsv"])

    @staticmethod
    def docker_save(path, layers):
        """A docker-save archive in Docker 25+ shape: index -> image index -> amd64 + attestation."""
        blobs = {}

        def add(data):
            digest = "sha256:" + hashlib.sha256(data).hexdigest()
            blobs[digest] = data
            return {"digest": digest, "size": len(data)}

        config = add(b'{"architecture": "amd64"}')
        refs = {name: add(name.encode()) for name in set(layers)}
        manifest = add(json.dumps({"config": config, "layers": [refs[name] for name in layers]}).encode())
        attestation = add(b'{"layers": []}')
        image_index = add(json.dumps({"manifests": [
            {"mediaType": "application/vnd.oci.image.manifest.v1+json", **manifest,
             "platform": {"architecture": "amd64", "os": "linux"}},
            {"mediaType": "application/vnd.oci.image.manifest.v1+json", **attestation,
             "platform": {"architecture": "unknown", "os": "unknown"}}]}).encode())
        index = json.dumps({"manifests": [{"mediaType": "application/vnd.oci.image.index.v1+json", **image_index,
                                           "annotations": {"org.opencontainers.image.ref.name": "latest"}}]})
        with tarfile.open(path, "w") as tar:
            for name, data in [("index.json", index.encode()), ("oci-layout", b"{}"),
                               *(("blobs/" + d.replace(":", "/"), b) for d, b in blobs.items())]:
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
        return refs

    def test_flatten_oci_archive_flattens_index_and_drops_repeated_empty_layer(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, target = Path(tmp) / "img.tar", Path(tmp) / "copy.tar"
            refs = self.docker_save(source, ["base", "app", "empty", "tool", "empty"])
            # The synthetic "empty" layer stands in for Docker's real empty layer digest.
            with mock.patch.object(cluster_bundle, "EMPTY_LAYER", refs["empty"]["digest"]):
                self.assertEqual(cluster_bundle.flatten_oci_archive(source, target), 4)
            with tarfile.open(target) as tar:
                index = json.loads(tar.extractfile("index.json").read())
                entry = index["manifests"][0]
                raw = tar.extractfile("blobs/" + entry["digest"].replace(":", "/")).read()
                names = tar.getnames()
        self.assertEqual(entry["mediaType"], "application/vnd.oci.image.manifest.v1+json")
        self.assertEqual(entry["annotations"], {"org.opencontainers.image.ref.name": "latest"})
        self.assertEqual("sha256:" + hashlib.sha256(raw).hexdigest(), entry["digest"])
        self.assertEqual([layer["digest"] for layer in json.loads(raw)["layers"]],
                         [refs[name]["digest"] for name in ("base", "app", "empty", "tool")])
        self.assertIn("oci-layout", names)

    def test_flatten_oci_archive_refuses_a_repeated_non_empty_layer(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "img.tar"
            self.docker_save(source, ["base", "app", "app"])
            with self.assertRaises(ValueError):
                cluster_bundle.flatten_oci_archive(source, Path(tmp) / "copy.tar")

    def test_image_archives_copy_only_pinned_bundle_images(self):
        from test_run_in_env import write_archive
        with tempfile.TemporaryDirectory() as tmp:
            source, output, root = Path(tmp) / "archives", Path(tmp) / "images", Path(tmp) / "root"
            source.mkdir()
            output.mkdir()
            digests = {name: write_archive(source / f"{name}.tar") for name in ("phyclone", "pearsim", "fastbe")}
            (root / "envs/phyclone/lock").mkdir(parents=True)
            (root / "envs/phyclone/lock/image.json").write_text(json.dumps({"image_id": digests["phyclone"]}))
            digest = cluster_bundle.add_image(root, "phyclone", output / "phyclone.tar", source)
            self.assertEqual(digest, cluster_bundle.sha256(source / "phyclone.tar"))
            for local_only in ("pearsim", "fastbe"):  # present in the archive folder, never copied
                with self.subTest(image=local_only), self.assertRaisesRegex(ValueError, "may not enter"):
                    cluster_bundle.add_image(root, local_only, output / f"{local_only}.tar", source)
            self.assertEqual(sorted(p.name for p in output.iterdir()), ["phyclone.tar"])
            (root / "envs/phyclone/lock/image.json").write_text(json.dumps({"image_id": "sha256:" + "9" * 64}))
            with self.assertRaisesRegex(ValueError, "not the pinned"):
                cluster_bundle.add_image(root, "phyclone", output / "phyclone.tar", source)
            self.assertFalse((output / "phyclone.tar").exists())  # a stale copy is not left behind
        self.assertFalse(set(cluster_bundle.IMAGES + cluster_bundle.D3_IMAGES) & set(cluster_bundle.LOCAL_ONLY))

    def test_image_without_the_redistributable_label_is_refused(self):
        from test_run_in_env import LABELS, write_archive
        with tempfile.TemporaryDirectory() as tmp:
            source, output, root = Path(tmp) / "archives", Path(tmp) / "images", Path(tmp) / "root"
            source.mkdir()
            output.mkdir()
            digest = write_archive(source / "inspect.tar", labels={**LABELS, "bench.redistributable": "false"})
            (root / "envs/inspect/lock").mkdir(parents=True)
            (root / "envs/inspect/lock/image.json").write_text(json.dumps({"image_id": digest}))
            with self.assertRaisesRegex(ValueError, "redistributable"):
                cluster_bundle.add_image(root, "inspect", output / "inspect.tar", source, allowed=("inspect",))
            self.assertFalse((output / "inspect.tar").exists())
            with self.assertRaisesRegex(ValueError, "may not enter"):  # inspect only with --d3
                cluster_bundle.add_image(root, "inspect", output / "inspect.tar", source)

    def test_allowlist_has_no_d3_cases(self):
        self.assertFalse([case for case in cluster_bundle.D1_CASES + cluster_bundle.D2_CASES if case.startswith("D3")])
        self.assertEqual(len(cluster_bundle.D2_CASES), 6)


if __name__ == "__main__":
    unittest.main()
