import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("preflight", ROOT / "scripts" / "preflight_collection.py")
PREFLIGHT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PREFLIGHT)


class CollectionPreflightTests(unittest.TestCase):
    def test_large_workload_requires_acknowledgement(self):
        workloads = [PREFLIGHT.estimate(20_730_291, 2000, 1, 1800, 250_000,
                                        "curation-audit", "Curation audit events")]
        plan = PREFLIGHT.assess(workloads, page_threshold=500, raw_bytes_threshold=1024 ** 3,
                                context={"server_id": "example", "date_from": "a", "date_to": "b"})
        self.assertEqual(plan["status"], "acknowledgement_required")
        self.assertEqual(plan["workloads"][0]["estimated_pages"], 10366)
        self.assertTrue(plan["fingerprint"])
        self.assertGreater(plan["estimate"]["elapsed_minutes_high"], 60)

    def test_normal_workload_is_ready(self):
        workloads = [PREFLIGHT.estimate(20_000, 2000, 1, 1800, 250_000,
                                        "curation-audit", "Curation audit events")]
        plan = PREFLIGHT.assess(workloads, page_threshold=500, raw_bytes_threshold=1024 ** 3,
                                context={"server_id": "example", "date_from": "a", "date_to": "b"})
        self.assertEqual(plan["status"], "ready")
        self.assertFalse(plan["large_collection"])

    def test_fingerprint_changes_with_period_or_volume(self):
        one = PREFLIGHT.assess([PREFLIGHT.estimate(10, 5, 1, 10, 100, "x", "X")],
                               page_threshold=500, raw_bytes_threshold=1024 ** 3,
                               context={"server_id": "s", "date_from": "a", "date_to": "b"})
        two = PREFLIGHT.assess([PREFLIGHT.estimate(11, 5, 1, 10, 100, "x", "X")],
                               page_threshold=500, raw_bytes_threshold=1024 ** 3,
                               context={"server_id": "s", "date_from": "a", "date_to": "c"})
        self.assertNotEqual(one["fingerprint"], two["fingerprint"])


if __name__ == "__main__":
    unittest.main()
