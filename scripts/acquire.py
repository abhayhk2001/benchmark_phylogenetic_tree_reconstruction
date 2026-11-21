#!/usr/bin/env python3
"""Download, verify, and safely extract the benchmark datasets.

Reads manifests/sources.json. For every selected asset:
  * reuses an already-verified file (size + mtime recorded in a state file),
  * otherwise downloads into <file>.part with HTTP Range resume and bounded retries,
  * verifies size and the publisher checksum (md5 for Zenodo) and records sha256,
  * optionally extracts archives into data/extracted/<collection>/<stem>/ with
    path-traversal, link-escape, and device-file rejection.
Excluded assets are reported and never downloaded.

Run with `python3 -I scripts/acquire.py --help`. Standard library only.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import http.client
import json
import os
import shutil
import ssl
import stat
import sys
import tarfile
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

CHUNK = 1 << 20          # hashing block
STREAM_CHUNK = 1 << 16   # download block (small, so interrupted transfers keep progress)
STATE_NAME = ".acquire_state.json"
USER_AGENT = "benchmarking-acquire/1.0 (+https://zenodo.org)"


class AcquireError(Exception):
    pass


class ChecksumError(AcquireError):
    pass


class UnsafeArchiveError(AcquireError):
    pass


# --------------------------------------------------------------------------- helpers

def now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")


def ssl_context() -> ssl.SSLContext:
    """Default context, falling back to the OS bundle when Python ships without CAs."""
    paths = ssl.get_default_verify_paths()
    if not os.environ.get("SSL_CERT_FILE") and not (paths.cafile and os.path.exists(paths.cafile)):
        for candidate in ("/etc/ssl/cert.pem", "/etc/ssl/certs/ca-certificates.crt"):
            if os.path.exists(candidate):
                return ssl.create_default_context(cafile=candidate)
    return ssl.create_default_context()


def hash_file(path: Path) -> dict[str, str]:
    md5, sha = hashlib.md5(), hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(CHUNK), b""):
            md5.update(block)
            sha.update(block)
    return {"md5": md5.hexdigest(), "sha256": sha.hexdigest()}


def check_digest(asset: dict, digests: dict[str, str]) -> None:
    for algo, expected in asset["checksum"].items():
        if algo not in digests:
            raise AcquireError(f"unsupported checksum algorithm {algo!r} for {asset['id']}")
        if digests[algo].lower() != expected.lower():
            raise ChecksumError(
                f"{asset['filename']}: {algo} mismatch (expected {expected}, got {digests[algo]})")


class State:
    """Per-root record of verified files so reruns avoid re-hashing gigabytes."""

    def __init__(self, path: Path):
        self.path = path
        self.data = json.loads(path.read_text()) if path.exists() else {}

    def get(self, key: str):
        return self.data.get(key)

    def put(self, key: str, value: dict) -> None:
        self.data[key] = value
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=2, sort_keys=True))
        tmp.replace(self.path)


# --------------------------------------------------------------------------- download

def _fetch(url: str, part: Path, expected_size: int, ctx: ssl.SSLContext, timeout: float,
           log) -> None:
    offset = part.stat().st_size if part.exists() else 0
    if offset > expected_size:
        part.unlink()
        offset = 0
    if offset == expected_size:
        return
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    if offset:
        req.add_header("Range", f"bytes={offset}-")
    kwargs = {"timeout": timeout}
    if url.startswith("https:"):
        kwargs["context"] = ctx
    with urllib.request.urlopen(req, **kwargs) as resp:
        status = getattr(resp, "status", 200)
        if offset and status != 206:
            log(f"  server ignored Range (status {status}); restarting from 0")
            offset = 0
        mode = "ab" if offset else "wb"
        with open(part, mode) as out:
            done, last = offset, time.monotonic()
            for block in iter(lambda: resp.read(STREAM_CHUNK), b""):
                out.write(block)
                done += len(block)
                if time.monotonic() - last > 15:
                    log(f"  {part.name}: {done / 1e6:.0f}/{expected_size / 1e6:.0f} MB")
                    last = time.monotonic()


def download(asset: dict, dest: Path, *, retries: int, timeout: float, ctx: ssl.SSLContext,
             log, sleep=time.sleep) -> dict[str, str]:
    part = dest.with_name(dest.name + ".part")
    dest.parent.mkdir(parents=True, exist_ok=True)
    last_err: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            _fetch(asset["url"], part, asset["size"], ctx, timeout, log)
            size = part.stat().st_size
            if size != asset["size"]:
                raise AcquireError(f"incomplete download: {size} of {asset['size']} bytes")
            digests = hash_file(part)
            try:
                check_digest(asset, digests)
            except ChecksumError:
                part.unlink()  # corrupt payload: never resume from it
                raise
            part.replace(dest)
            return digests
        except (urllib.error.URLError, http.client.HTTPException, OSError, AcquireError) as err:
            last_err = err
            log(f"  attempt {attempt}/{retries} failed: {err}")
            if attempt < retries:
                sleep(min(2 ** attempt, 60))
    raise AcquireError(f"{asset['filename']}: giving up after {retries} attempts: {last_err}")


def ensure_file(asset: dict, root: Path, state: State, *, retries: int, timeout: float,
                ctx: ssl.SSLContext, log) -> tuple[str, dict]:
    """Return (action, record) where action is reused|verified|downloaded."""
    dest = root / asset["local_path"]
    key = asset["local_path"]
    rec = state.get(key)
    if dest.exists():
        st = dest.stat()
        if (rec and rec.get("size") == st.st_size and rec.get("mtime_ns") == st.st_mtime_ns
                and all(rec.get(a, "").lower() == v.lower() for a, v in asset["checksum"].items())):
            return "reused", rec
        digests = hash_file(dest)
        try:
            if st.st_size != asset["size"]:
                raise ChecksumError(f"{asset['filename']}: size {st.st_size} != {asset['size']}")
            check_digest(asset, digests)
            action = "verified"
        except ChecksumError as err:
            log(f"  rejecting existing file: {err}")
            dest.unlink()
            digests = download(asset, dest, retries=retries, timeout=timeout, ctx=ctx, log=log)
            action = "downloaded"
    else:
        digests = download(asset, dest, retries=retries, timeout=timeout, ctx=ctx, log=log)
        action = "downloaded"
    os.chmod(dest, 0o444)  # source archives stay unchanged
    st = dest.stat()
    rec = {"size": st.st_size, "mtime_ns": st.st_mtime_ns, **digests, "verified_at": now(),
           "url": asset["url"]}
    state.put(key, rec)
    return action, rec


# --------------------------------------------------------------------------- extraction

def _check_member_path(name: str) -> PurePosixPath:
    p = PurePosixPath(name)
    if p.is_absolute() or name.startswith(("/", "\\")) or (len(name) > 1 and name[1] == ":"):
        raise UnsafeArchiveError(f"absolute path in archive: {name!r}")
    if any(part == ".." for part in p.parts):
        raise UnsafeArchiveError(f"path traversal in archive: {name!r}")
    return p


def _inside(base: PurePosixPath, target: PurePosixPath) -> bool:
    parts: list[str] = []
    for seg in (base / target).parts:
        if seg == "..":
            if not parts:
                return False
            parts.pop()
        elif seg not in ("", "."):
            parts.append(seg)
    return True


def validate_tar(tf: tarfile.TarFile) -> list[tarfile.TarInfo]:
    members = tf.getmembers()
    for m in members:
        p = _check_member_path(m.name)
        if m.isdev() or m.isfifo():
            raise UnsafeArchiveError(f"device/fifo entry in archive: {m.name!r}")
        if m.issym():
            link = PurePosixPath(m.linkname)
            if link.is_absolute() or not _inside(p.parent, link):
                raise UnsafeArchiveError(f"symlink escapes target: {m.name!r} -> {m.linkname!r}")
        if m.islnk():
            _check_member_path(m.linkname)
    return members


def validate_zip(zf: zipfile.ZipFile) -> None:
    for info in zf.infolist():
        _check_member_path(info.filename)
        mode = info.external_attr >> 16
        if stat.S_ISLNK(mode):
            raise UnsafeArchiveError(f"symlink entry in zip: {info.filename!r}")


def archive_stem(name: str) -> str:
    for suffix in (".tar.gz", ".tgz", ".tar", ".zip"):
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return name


def extract(archive: Path, target: Path, sha256: str, log) -> str:
    marker = target / ".extracted.json"
    if marker.exists() and json.loads(marker.read_text()).get("sha256") == sha256:
        return "reused"
    tmp = target.with_name(target.name + ".tmp")
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    try:
        if archive.name.endswith((".tar.gz", ".tgz", ".tar")):
            with tarfile.open(archive) as tf:
                members = validate_tar(tf)
                kwargs = {"filter": "data"} if hasattr(tarfile, "data_filter") else {}
                tf.extractall(tmp, members=members, **kwargs)
        elif archive.name.endswith(".zip"):
            with zipfile.ZipFile(archive) as zf:
                validate_zip(zf)
                zf.extractall(tmp)
        else:
            raise AcquireError(f"unknown archive type: {archive.name}")
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    if target.exists():
        shutil.rmtree(target)
    tmp.replace(target)
    marker.write_text(json.dumps({"archive": archive.name, "sha256": sha256, "extracted_at": now()}))
    return "extracted"


# --------------------------------------------------------------------------- driver

def select(manifest: dict, collections: list[str] | None, ids: list[str] | None) -> list[dict]:
    out = []
    for a in manifest["assets"]:
        if collections and a["collection"] not in collections:
            continue
        if ids and a["id"] not in ids and a["filename"] not in ids:
            continue
        out.append(a)
    return out


def write_inventory(path: Path, manifest: dict, rows: list[dict]) -> None:
    cols = ["id", "collection", "filename", "role", "status", "action", "size", "md5", "sha256",
            "local_path", "extracted_path", "source_record", "concept_id", "licence", "usage"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as fh:
        fh.write("\t".join(cols) + "\n")
        for r in rows:
            src = manifest["sources"][r["asset"]["source"]]
            vals = {
                **{k: r["asset"].get(k, "") for k in ("id", "collection", "filename", "role",
                                                      "status", "size", "local_path")},
                "action": r["action"], "md5": r.get("md5", ""), "sha256": r.get("sha256", ""),
                "extracted_path": r.get("extracted_path", ""),
                "source_record": src["record_id"], "concept_id": src["concept_id"],
                "licence": src["licence"], "usage": src["usage"],
            }
            fh.write("\t".join(str(vals[c]) for c in cols) + "\n")


def run(argv: list[str] | None = None, log=None) -> int:
    here = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", type=Path, default=here / "manifests" / "sources.json")
    ap.add_argument("--root", type=Path, default=here, help="benchmarking root (local_path base)")
    ap.add_argument("--collection", action="append", help="D1, D2, D3 (repeatable; default all)")
    ap.add_argument("--asset", action="append", help="asset id or filename (repeatable)")
    ap.add_argument("--no-extract", action="store_true")
    ap.add_argument("--retries", type=int, default=5)
    ap.add_argument("--timeout", type=float, default=120.0)
    ap.add_argument("--inventory", type=Path, help="TSV output (default reports/acquisition_inventory.tsv)")
    ap.add_argument("--dry-run", action="store_true", help="list planned actions only")
    args = ap.parse_args(argv)
    log = log or (lambda msg: print(msg, flush=True))

    manifest = json.loads(args.manifest.read_text())
    root = args.root.resolve()
    state = State(root / "data" / "raw" / STATE_NAME)
    ctx = ssl_context()
    assets = select(manifest, args.collection, args.asset)
    if not assets:
        log("no assets matched")
        return 2

    rows, failures = [], 0
    for a in assets:
        if a["status"] != "selected":
            log(f"[skip] {a['filename']}: {a['status']} ({a['role']})")
            rows.append({"asset": a, "action": "excluded"})
            continue
        if args.dry_run:
            log(f"[plan] {a['filename']} ({a['size'] / 1e6:.1f} MB) -> {a['local_path']}")
            rows.append({"asset": a, "action": "planned"})
            continue
        log(f"[get ] {a['filename']} ({a['size'] / 1e6:.1f} MB)")
        try:
            action, rec = ensure_file(a, root, state, retries=args.retries, timeout=args.timeout,
                                      ctx=ctx, log=log)
            row = {"asset": a, "action": action, "md5": rec["md5"], "sha256": rec["sha256"]}
            if a.get("extract") and not args.no_extract:
                target = root / "data" / "extracted" / a["collection"] / archive_stem(a["filename"])
                ex = extract(root / a["local_path"], target, rec["sha256"], log)
                row["extracted_path"] = str(target.relative_to(root))
                log(f"  {ex}: {row['extracted_path']}")
            log(f"  {action}: md5 ok, sha256 {rec['sha256'][:12]}…")
            rows.append(row)
        except AcquireError as err:
            failures += 1
            log(f"  FAILED: {err}")
            rows.append({"asset": a, "action": f"failed: {err}"})

    inv = args.inventory or root / "reports" / "acquisition_inventory.tsv"
    if not args.dry_run:
        write_inventory(inv, manifest, rows)
        log(f"inventory written to {inv}")
    log(f"done: {len(rows) - failures} ok/skipped, {failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(run())
