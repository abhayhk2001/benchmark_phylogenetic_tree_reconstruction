#!/usr/bin/env python3
"""Build the Colab course bundle: code, an explicit D1/D2 case allowlist, and two images.

  python3 -I scripts/course_bundle.py --output ~/course-bundle            # Mac, once
  python3 -I scripts/course_bundle.py --output OUT --no-images            # code and data only

It writes OUT/course_bundle.tar (paths relative to benchmarking/), and next to it
OUT/bundle_manifest.json with the SHA-256 of every member. It also writes
OUT/images/{phyclone,conipher}.tar from `docker save`; a daemonless runtime verifies
those against the pinned digests.

Code comes from git's tracked and unignored files, so ignored data never rides along.
Data comes only from the case allowlist below. Every path is checked: nothing may
name a D3 case, and no data or image path may name pearsim or fastBE (both local-only).
"""
from __future__ import annotations

import argparse
import hashlib
import json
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
LOCAL_ONLY = ("pearsim", "fastbe")
OTHER_TOOL_DIRS = {"fastbe", "morris"}  # per-tool input folders under derived-v2 (morris = Pairtree/Orchard)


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


def refuse_restricted(code, data):
    """D3 must appear nowhere; pearsim/fastBE must not appear in data (their code is ours to ship)."""
    for name in code + data:
        if "D3-" in name:
            raise ValueError(f"restricted D3 path in bundle: {name}")
    for name in data:
        if any(word in name.lower() for word in LOCAL_ONLY):
            raise ValueError(f"local-only tool path in bundle data: {name}")


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def build(root, output, images=True):
    code, data = code_files(root), data_files(root)
    refuse_restricted(code, data)
    output.mkdir(parents=True, exist_ok=True)
    members = sorted(set(code + data))
    manifest = {"cases": list(D1_CASES + D2_CASES), "files": {name: sha256(root / name) for name in members},
                "images": {}}
    with tarfile.open(output / "course_bundle.tar", "w") as tar:
        for name in members:
            tar.add(root / name, arcname=name, recursive=False)
    if images:
        (output / "images").mkdir(exist_ok=True)
        for image in IMAGES:
            archive = output / "images" / f"{image}.tar"
            subprocess.run(["docker", "save", f"bench/{image}:latest", "-o", str(archive)], check=True)
            pinned = json.loads((root / "envs" / image / "lock/image.json").read_text())["image_id"]
            if run_in_env.archive_identity(archive)["Id"] != pinned:  # catch a stale image before upload
                raise ValueError(f"{archive} is not the pinned {image} image {pinned}")
            manifest["images"][image] = sha256(archive)
    (output / "bundle_manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return len(members)


def verify(bundle_dir, root):
    """Check an unpacked bundle (on Colab) against its manifest; return the number of files checked."""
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
    parser.add_argument("--output", type=Path, required=True, help="bundle directory (outside benchmarking/)")
    parser.add_argument("--no-images", action="store_true", help="skip docker save")
    parser.add_argument("--verify", type=Path, metavar="CHECKOUT",
                        help="verify an unpacked checkout against OUTPUT's manifest instead of building")
    args = parser.parse_args(argv)
    if args.verify:
        print(f"verified {verify(args.output, args.verify.resolve())} files")
        return 0
    if args.output.resolve().is_relative_to(ROOT):
        parser.error("write the bundle outside the benchmarking checkout")
    print(f"bundled {build(ROOT, args.output, images=not args.no_images)} files into {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
