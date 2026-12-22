import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("repo_scans", ROOT / "scripts" / "collect_repository_scan_snapshots.py")
REPO_SCANS = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(REPO_SCANS)


class RepositoryScanSnapshotTests(unittest.TestCase):
    def test_top_repositories_are_selected_in_report_order(self):
        report = {"xray": {"top_affected_repositories": [["repo-a", 20], ["repo-b", 10]]}}
        self.assertEqual(REPO_SCANS.select_repositories(report, [], 1), [("repo-a", "top_affected_repository")])

    def test_explicit_repositories_take_precedence_and_deduplicate(self):
        report = {"xray": {"top_affected_repositories": [["repo-a", 20]]}}
        self.assertEqual(
            REPO_SCANS.select_repositories(report, ["chosen", "chosen"], 10),
            [("chosen", "user_selected")],
        )

    def test_status_shape_is_normalized(self):
        payload = {"data": {"items": [
            {"status": "DONE", "count": 236},
            {"status": "NOT SCANNED", "count": 14},
            {"status": "FAILED", "count": 2},
        ]}}
        status = REPO_SCANS.normalize_status(payload)
        self.assertEqual(status["done"], 236)
        self.assertEqual(status["not_scanned"], 14)
        self.assertEqual(status["failed"], 2)

    def test_empty_status_is_unavailable_not_zero(self):
        self.assertIsNone(REPO_SCANS.normalize_status({"data": {"items": None}}))

    def test_delta_is_labelled_as_inventory_not_scan_executions(self):
        previous = {"period_key": "2026-11-29", "scan_status": {"done": 221, "failed": 5}}
        current = {"done": 236, "failed": 2, "pending": 0, "scanning": 0, "not_scanned": 14}
        value = REPO_SCANS.comparison(current, previous)
        self.assertEqual(value["delta"]["done"], 15)
        self.assertIn("not scan-execution counts", value["note"])

    def test_first_snapshot_has_no_invented_delta(self):
        value = REPO_SCANS.comparison({"done": 1}, None)
        self.assertEqual(value["status"], "unavailable")


if __name__ == "__main__":
    unittest.main()
