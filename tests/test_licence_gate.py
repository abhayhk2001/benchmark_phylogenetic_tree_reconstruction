import json
from pathlib import Path
import unittest


class LicenceGateTests(unittest.TestCase):
    def test_requests_do_not_relax_local_only_image_gate(self):
        root = Path(__file__).resolve().parents[1]
        requests = json.loads((root / "manifests/sources.json").read_text())["licence_requests"]
        pins = json.loads((root / "envs/pins.json").read_text())
        for source, image in (("fastBE", "fastbe"), ("pearsim", "pearsim")):
            self.assertIn(requests[source]["status"], ("awaiting_written_confirmation", "deferred_user_follow_up"))
            self.assertIsNone(requests[source]["response"])
            self.assertFalse(requests[source]["redistributable"])
            self.assertTrue(requests[source]["url"].startswith(pins["sources"][source]["repo"] + "/issues/"))
            self.assertFalse(pins["sources"][source]["redistributable"])
            self.assertFalse(pins["images"][image]["redistributable"])
            lock = json.loads((root / f"envs/{image}/lock/image.json").read_text())
            self.assertEqual(lock["labels"]["bench.redistributable"], "false")


if __name__ == "__main__":
    unittest.main()
