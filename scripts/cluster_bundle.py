#!/usr/bin/env python3
"""Build the cluster bundle: code, an explicit D1/D2 case allowlist, and two images.

  python3 -I scripts/cluster_bundle.py --output ~/phylo-bench-bundle --image-archives ~/phylo-bench-images
  python3 -I scripts/cluster_bundle.py --output OUT                    # images from `docker save` (just built)
  python3 -I scripts/cluster_bundle.py --output OUT --no-images        # code and data only

It writes OUT/bundle.tar (paths relative to benchmarking/), and next to it
OUT/bundle_manifest.json with the SHA-256 of every member. It also writes
OUT/images/{phyclone,conipher}.tar; the cluster builds its SIFs from those archives and
verifies them against the pinned digests on every run. With --image-archives DIR the
archives are copied from DIR/<name>.tar (the durable archive of the pinned images) after
their image IDs are checked against envs/<name>/lock/image.json. Without it they come
from `docker save`, which needs the image loaded in Docker (e.g. just built).
Only the bundle's own images are copied: pearsim and fastBE never leave the Mac.

Code comes from git's tracked and unignored files, so ignored data never rides along.
Data comes only from the case allowlist below. Every path is checked: no data or image
path may name pearsim or fastBE (both local-only), and every image must carry the label
bench.redistributable=true.

D3 (TRACERx421, academic-use only) enters only with --d3: the raw D3 sources, the D3
canonical/derived/reference trees and data/d3/, plus the inspect image that loads and
extracts D3. Upload such a bundle only into a private store (mode 0700); cluster_run.py
refuses to run it otherwise. Without --d3 any D3 data path is refused, and tracked code
may never name a D3 path in either case.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_in_env

ROOT =Path(__file__).resolve().parent.parent
D1_CASES = (
    "D1-CONIPHER_No-Noise-LTXSIM001", "D1-CONIPHER_Noise-LTXSIM001",
    "D1-Copy_Number_Error-LTXSIM001_error_0.0", "D1-Copy_Number_Error-LTXSIM001_error_0.1",
    "D1-Copy_Number_Error-LTXSIM001_error_0.2", "D1-FS-CRP_Loss-loss_prop_0.0_run0",
    "D1-FS-CRP_Loss-loss_prop_0.1_run0", "D1-FS-CRP_Loss-loss_prop_0.2_run0",
    "D1-Pairtree-sim_K30_S10_T1000_M3000_run1-first8", "D1-Pairtree-sim_K100_S100_T1000_M10000_run1",
)
D2_CASES = tuple(f"D2-p{p}_{assay}-p{p}" for p in (2, 3, 9) for assay in ("wgs", "wgs_t"))
CASE_ROOTS = ("data/canonical-v2", "data/derived-v2", "data/reference")
EXTRAS = ("runs/conipher_path_parity.json", "envs/src/CONIPHER/inst/extdata/input_table.tsv",
          "envs/src/PhyClone/examples/data")
IMAGES = ("phyclone", "conipher")
# --d3 only: raw sources and folders read by load_d3, d3_audit, reference_pairs --published and the D3 panel.
D3_ROOTS = ("data/raw/D3", "data/d3")
D3_CASE_ROOTS = ("data/canonical", "data/derived", "data/reference", "data/canonical-v2", "data/derived-v2")
D3_IMAGES = ("inspect",)
LOCAL_ONLY = ("pearsim", "fastbe")
OTHER_TOOL_DIRS = {"fastbe", "morris"}  # per-tool input folders under derived-v2 (morris = Pairtree/Orchard)
# Docker's shared empty layer: a gzipped tar with no members, often listed more than once.
EMPTY_LAYER = "sha256:4f4fb700ef54461cfa02571ae0db9a0dc1e0cdb5577484a6d75e68dc38e8acc1"


def code_files(root):
    listed = subprocess.run(["git", "-C", str(root), "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
                            check=True, capture_output=True, text=True).stdout.split("\0")
    return [name for name in listed if name and (root / name).is_file()]


def data_files(root, cases=D1_CASES + D2_CASES):
    files = []
    for base in CASE_ROOTS:
        for case in cases:
            directory = root / base / case
            if directory.is_dir():
                # Inputs prepared for the out-of-scope tools stay behind.
                files += [p for p in directory.rglob("*") if p.is_file() and not OTHER_TOOL_DIRS & set(p.parts)]
    for extra in EXTRAS:
        path = root / extra
        files += [path] if path.is_file() else [p for p in path.rglob("*") if p.is_file()]
    return [p.relative_to(root).as_posix() for p in sorted(files)]


def d3_files(root):
    """The D3 data a cluster D3 run reads; per-tool folders for out-of-scope tools stay behind."""
    files = []
    for base in D3_ROOTS:
        files += [p for p in (root / base).rglob("*") if p.is_file()]
    for base in D3_CASE_ROOTS:
        for entry in sorted((root / base).glob("D3-*")):
            found = [entry] if entry.is_file() else [p for p in entry.rglob("*") if p.is_file()]
            files += [p for p in found if not OTHER_TOOL_DIRS & set(p.relative_to(root).parts)]
    return [p.relative_to(root).as_posix() for p in sorted(files)]


def names_d3(name):
    parts = Path(name).parts
    return "D3-" in name or any(part in ("D3", "d3") for part in parts)


def allowed_d3(name):
    parts = Path(name).parts
    return (any(name.startswith(base + "/") for base in D3_ROOTS)
            or (len(parts) > 2 and "/".join(parts[:2]) in D3_CASE_ROOTS and parts[2].startswith("D3-")))


def refuse_restricted(code, data, d3=False):
    """Code never names D3; D3 data only with --d3 and only under its roots; pearsim/fastBE never in data."""
    for name in code:
        if names_d3(name):
            raise ValueError(f"restricted D3 path in bundle code: {name}")
    for name in data:
        if names_d3(name) and not (d3 and allowed_d3(name)):
            raise ValueError(f"restricted D3 path in bundle data: {name}")
    for name in data:
        if any(word in name.lower() for word in LOCAL_ONLY):
            raise ValueError(f"local-only tool path in bundle data: {name}")


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def pinned_image_id(root, image):
    return json.loads((root / "envs" / image / "lock/image.json").read_text())["image_id"]


def add_image(root, image, archive, source=None, allowed=IMAGES):
    """Write images/<image>.tar from `docker save` or from an archive folder; refuse anything not pinned."""
    if image in LOCAL_ONLY or image not in allowed:
        raise ValueError(f"{image} may not enter the bundle")
    if source is None:
        subprocess.run(["docker", "save", f"bench/{image}:latest", "-o", str(archive)], check=True)
    else:
        shutil.copyfile(source / f"{image}.tar", archive)
    pinned = pinned_image_id(root, image)
    identity = run_in_env.archive_identity(archive)
    if identity["Id"] != pinned:  # catch a stale image before upload
        archive.unlink()
        raise ValueError(f"{archive.name} is not the pinned {image} image {pinned}")
    if identity["Config"]["Labels"].get("bench.redistributable") != "true":  # licence guard by label, not by name
        archive.unlink()
        raise ValueError(f"{image} is not labelled bench.redistributable=true and may not enter the bundle")
    return sha256(archive)


def build(root, output, images=True, image_archives=None, d3=False):
    code, data = code_files(root), data_files(root) + (d3_files(root) if d3 else [])
    refuse_restricted(code, data, d3=d3)
    output.mkdir(parents=True, exist_ok=True)
    members = sorted(set(code + data))
    manifest = {"cases": list(D1_CASES + D2_CASES), "d3": d3,
                "files": {name: sha256(root / name) for name in members}, "images": {}}
    wanted = IMAGES + (D3_IMAGES if d3 else ())
    with tarfile.open(output / "bundle.tar", "w") as tar:
        for name in members:
            tar.add(root / name, arcname=name, recursive=False)
    if images:
        (output / "images").mkdir(exist_ok=True)
        for image in wanted:
            manifest["images"][image] = add_image(root, image, output / "images" / f"{image}.tar", image_archives,
                                                  allowed=wanted)
    (output / "bundle_manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return len(members)


def flatten_oci_archive(source, target, architecture="amd64"):
    """Copy a `docker save` archive into a flat OCI layout: the SIF-build fallback.

    `cluster_run.py images` uses it when `apptainer build docker-archive://` fails.
    Some OCI loaders cannot follow Docker's nested index (image index -> platform
    manifest plus attestation manifest) or stop at a layer listed twice. The copy points
    index.json straight at the platform manifest and drops repeats of Docker's empty
    layer, which leaves the filesystem unchanged; Apptainer then builds from
    oci-archive://. Any other repeated layer is refused. Image identity is still
    checked against the original archive (run_in_env.archive_identity).
    """
    with tarfile.open(source) as archive:
        def blob(digest):
            return archive.extractfile("blobs/" + digest.replace(":", "/")).read()

        outer = json.loads(archive.extractfile("index.json").read())
        entry = outer["manifests"][0]
        if entry["mediaType"] == "application/vnd.oci.image.index.v1+json":
            nested = json.loads(blob(entry["digest"]))
            entry = {**next(m for m in nested["manifests"]
                            if (m.get("platform") or {}).get("architecture") == architecture),
                     "annotations": outer["manifests"][0].get("annotations", {})}
        manifest = json.loads(blob(entry["digest"]))
        layers, seen = [], set()
        for layer in manifest["layers"]:
            if layer["digest"] in seen:
                if layer["digest"] != EMPTY_LAYER:
                    raise ValueError(f"{source}: non-empty layer listed twice: {layer['digest']}")
                continue
            seen.add(layer["digest"])
            layers.append(layer)
        extra = {}
        if len(layers) != len(manifest["layers"]):
            data = json.dumps({**manifest, "layers": layers}).encode()
            entry = {**entry, "digest": "sha256:" + hashlib.sha256(data).hexdigest(), "size": len(data)}
            extra["blobs/" + entry["digest"].replace(":", "/")] = data
        extra["index.json"] = json.dumps({**outer, "manifests": [entry]}).encode()
        with tarfile.open(target, "w") as copy:
            for member in archive:
                if member.name not in extra:
                    copy.addfile(member, archive.extractfile(member) if member.isfile() else None)
            for name, data in extra.items():
                info = tarfile.TarInfo(name)
                info.size = len(data)
                copy.addfile(info, io.BytesIO(data))
    return len(layers)


def verify(bundle_dir, root):
    """Check an unpacked bundle against its manifest; return the number of files checked."""
    manifest = json.loads((bundle_dir / "bundle_manifest.json").read_text())
    for name, digest in manifest["files"].items():
        if sha256(root / name) != digest:
            raise ValueError(f"bundle file differs from manifest: {name}")
    for image, digest in manifest["images"].items():
        if sha256(bundle_dir / "images" / f"{image}.tar") != digest:
            raise ValueError(f"image archive differs from manifest: {image}")
    return len(manifest["files"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, help="bundle directory (outside benchmarking/)")
    images = parser.add_mutually_exclusive_group()
    images.add_argument("--no-images", action="store_true", help="bundle code and data only")
    images.add_argument("--image-archives", type=Path, metavar="DIR",
                        help="copy <name>.tar from DIR (checked against the locks) instead of `docker save`")
    parser.add_argument("--d3", action="store_true",
                        help="also bundle the restricted D3 data and the inspect image (private store only)")
    parser.add_argument("--verify", type=Path, metavar="CHECKOUT",
                        help="verify an unpacked checkout against OUTPUT's manifest instead of building")
    args = parser.parse_args(argv)
    if args.output is None:
        parser.error("--output is required")
    if args.verify:
        print(f"verified {verify(args.output, args.verify.resolve())} files")
        return 0
    if args.output.resolve().is_relative_to(ROOT):
        parser.error("write the bundle outside the benchmarking checkout")
    count = build(ROOT, args.output, images=not args.no_images, image_archives=args.image_archives, d3=args.d3)
    print(f"bundled {count} files into {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
