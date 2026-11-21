"""Acquisition tests using small local fixtures served over HTTP.

Run: python3 -I -m unittest discover -s tests -v   (from benchmarking/)
"""
import hashlib
import io
import json
import os
import sys
import tarfile
import tempfile
import threading
import unittest
import zipfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import acquire  # noqa: E402


class RangeHandler(SimpleHTTPRequestHandler):
    """Static server with byte-range support and an optional mid-stream disconnect."""
    fail_once = set()  # filenames that are truncated on their first full request
    requests = []

    def log_message(self, *a):
        pass

    def do_GET(self):
        path = Path(self.translate_path(self.path.split("?")[0]))
        if not path.is_file():
            self.send_error(404)
            return
        data = path.read_bytes()
        RangeHandler.requests.append((path.name, self.headers.get("Range")))
        rng = self.headers.get("Range")
        if rng:
            start = int(rng.split("=")[1].split("-")[0])
            body = data[start:]
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{len(data) - 1}/{len(data)}")
        else:
            body = data
            self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if not rng and path.name in RangeHandler.fail_once:
            RangeHandler.fail_once.discard(path.name)
            self.wfile.write(body[: len(body) // 2])
            self.wfile.flush()
            self.connection.close()  # simulated interruption
            return
        self.wfile.write(body)


def make_tar(members):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for name, kind, payload in members:
            info = tarfile.TarInfo(name)
            if kind == "file":
                info.size = len(payload)
                tf.addfile(info, io.BytesIO(payload))
            elif kind == "symlink":
                info.type = tarfile.SYMTYPE
                info.linkname = payload
                tf.addfile(info)
    return buf.getvalue()


def make_zip(names):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for n in names:
            zf.writestr(n, b"x")
    return buf.getvalue()


class AcquireTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.serve, self.root = base / "serve", base / "root"
        self.serve.mkdir()
        (self.root / "manifests").mkdir(parents=True)
        handler = partial(RangeHandler, directory=str(self.serve))
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.base_url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        RangeHandler.requests.clear()
        RangeHandler.fail_once.clear()
        self.assets = []

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def add(self, name, payload, *, md5=None, status="selected", extract=None):
        (self.serve / name).write_bytes(payload)
        self.assets.append({
            "id": f"t:{name}", "collection": "T", "source": "src", "filename": name,
            "url": f"{self.base_url}/{name}", "size": len(payload),
            "checksum": {"md5": md5 or hashlib.md5(payload).hexdigest()},
            "role": "test", "status": status, "local_path": f"data/raw/T/{name}",
            "extract": name.endswith((".tar.gz", ".zip")) if extract is None else extract,
        })

    def run_acquire(self, *extra):
        manifest = {"sources": {"src": {"record_id": "0", "concept_id": "0", "licence": "test",
                                        "usage": "test"}}, "assets": self.assets}
        mpath = self.root / "manifests" / "sources.json"
        mpath.write_text(json.dumps(manifest))
        logs = []
        rc = acquire.run(["--manifest", str(mpath), "--root", str(self.root), "--retries", "3",
                          "--timeout", "10", *extra], log=logs.append)
        return rc, logs

    def inventory(self):
        lines = (self.root / "reports" / "acquisition_inventory.tsv").read_text().splitlines()
        cols = lines[0].split("\t")
        return {r["filename"]: r for r in (dict(zip(cols, l.split("\t"))) for l in lines[1:])}

    def test_download_verify_and_extract(self):
        self.add("a.tar.gz", make_tar([("dir/x.txt", "file", b"hello")]))
        rc, _ = self.run_acquire()
        self.assertEqual(rc, 0)
        self.assertEqual((self.root / "data/extracted/T/a/dir/x.txt").read_bytes(), b"hello")
        inv = self.inventory()["a.tar.gz"]
        self.assertEqual(inv["action"], "downloaded")
        self.assertEqual(len(inv["sha256"]), 64)

    def test_rerun_reuses_verified_files(self):
        self.add("b.bin", os.urandom(5000))
        self.run_acquire()
        n = len(RangeHandler.requests)
        rc, _ = self.run_acquire()
        self.assertEqual(rc, 0)
        self.assertEqual(len(RangeHandler.requests), n, "rerun must not hit the network")
        self.assertEqual(self.inventory()["b.bin"]["action"], "reused")

    def test_interrupted_download_resumes_with_range(self):
        payload = os.urandom(200_000)
        self.add("c.bin", payload)
        RangeHandler.fail_once.add("c.bin")
        acquire.time.sleep, orig = (lambda s: None), acquire.time.sleep
        try:
            rc, _ = self.run_acquire()
        finally:
            acquire.time.sleep = orig
        self.assertEqual(rc, 0)
        self.assertTrue(any(r[0] == "c.bin" and r[1] and r[1] != "bytes=0-" for r in RangeHandler.requests),
                        f"expected a Range resume request, got {RangeHandler.requests}")
        self.assertEqual((self.root / "data/raw/T/c.bin").read_bytes(), payload)

    def test_checksum_mismatch_is_rejected(self):
        self.add("d.bin", b"payload", md5="0" * 32)
        acquire.time.sleep, orig = (lambda s: None), acquire.time.sleep
        try:
            rc, logs = self.run_acquire()
        finally:
            acquire.time.sleep = orig
        self.assertEqual(rc, 1)
        self.assertFalse((self.root / "data/raw/T/d.bin").exists())
        self.assertFalse((self.root / "data/raw/T/d.bin.part").exists())
        self.assertTrue(any("md5 mismatch" in l for l in logs))

    def test_corrupted_local_file_is_replaced(self):
        payload = b"good-bytes" * 100
        self.add("e.bin", payload)
        self.run_acquire()
        dest = self.root / "data/raw/T/e.bin"
        os.chmod(dest, 0o644)
        dest.write_bytes(b"bad-bytes!" * 100)  # same size, wrong content
        rc, logs = self.run_acquire()
        self.assertEqual(rc, 0)
        self.assertEqual(dest.read_bytes(), payload)
        self.assertTrue(any("rejecting existing file" in l for l in logs))

    def test_excluded_assets_are_not_downloaded(self):
        self.add("f.bin", b"nope", status="excluded")
        rc, logs = self.run_acquire()
        self.assertEqual(rc, 0)
        self.assertFalse((self.root / "data/raw/T/f.bin").exists())
        self.assertEqual(self.inventory()["f.bin"]["action"], "excluded")
        self.assertEqual(RangeHandler.requests, [])

    def _assert_unsafe(self, name, payload):
        self.add(name, payload)
        rc, logs = self.run_acquire()
        self.assertEqual(rc, 1)
        self.assertTrue(any("FAILED" in l for l in logs), logs)
        stem = acquire.archive_stem(name)
        self.assertFalse((self.root / "data/extracted/T" / stem).exists())
        self.assertFalse((self.root / "data/extracted/T/evil.txt").exists())
        self.assertFalse((self.root / "evil.txt").exists())

    def test_rejects_tar_traversal(self):
        self._assert_unsafe("g.tar.gz", make_tar([("../../evil.txt", "file", b"x")]))

    def test_rejects_tar_absolute_path(self):
        self._assert_unsafe("h.tar.gz", make_tar([("/tmp/evil.txt", "file", b"x")]))

    def test_rejects_tar_escaping_symlink(self):
        self._assert_unsafe("i.tar.gz", make_tar([("ok/link", "symlink", "../../../etc/passwd")]))

    def test_allows_internal_symlink(self):
        self.add("j.tar.gz", make_tar([("d/a.txt", "file", b"a"), ("d/l", "symlink", "a.txt")]))
        rc, _ = self.run_acquire()
        self.assertEqual(rc, 0)

    def test_rejects_zip_traversal(self):
        self._assert_unsafe("k.zip", make_zip(["../evil.txt"]))


if __name__ == "__main__":
    unittest.main()
