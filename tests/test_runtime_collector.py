import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("collect_runtime_security", ROOT / "scripts" / "collect_runtime_security.py")
RUNTIME = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RUNTIME)


class FakeClient:
    def __init__(self, pages):
        self.pages = list(pages)

    def page(self, page_num):
        if not self.pages:
            raise AssertionError("unexpected page")
        return self.pages.pop(0)


class FakeEnrichmentClient:
    def resolve_manifest(self, row, index):
        return f'default/{row["repositoryPath"]}/{row["riskiestTag"]}/manifest.json'

    def artifact_summary(self, artifact_path, index):
        return {"artifacts": [{"issues": [
            {"issue_type": "security", "severity": "Critical", "issue_id": "XRAY-1",
             "cves": [{"cve": "CVE-1"}],
             "components": [{"fixed_versions": ["2.0"]}],
             "applicability_details": [{"result": "applicable"}]},
            {"issue_type": "security", "severity": "High", "issue_id": "XRAY-2",
             "components": [{"fixed_versions": []}], "applicability_details": []},
        ]}]}


class RuntimeCollectorTests(unittest.TestCase):
    def test_complete_pagination_and_summary(self):
        rows = [
            {"registry": "r", "repositoryPath": "repo/a", "name": "a", "workloadsCount": 2,
             "riskiestTagVulns": {"isScannedByXray": True, "critical": 2, "high": 3}},
            {"registry": "r", "repositoryPath": "repo/b", "name": "b", "workloadsCount": 1,
             "riskiestTagVulns": {"isScannedByXray": False, "critical": 0, "high": 0}},
        ]
        client = FakeClient([
            {"totalCount": 2, "images": rows[:1], "statistics": [{"key": "integrity_violation", "value": "1"}]},
            {"totalCount": 2, "images": rows[1:], "statistics": [{"key": "integrity_violation", "value": "1"}]},
        ])
        collected, statistics, pages = RUNTIME.collect(client)
        value = RUNTIME.summarize(collected, statistics, pages)
        self.assertEqual(value["metrics"]["running_images"], 2)
        self.assertEqual(value["metrics"]["scanned_images"], 1)
        self.assertEqual(value["metrics"]["critical_high_vulnerability_occurrences_on_riskiest_tags"], 5)
        self.assertEqual(value["metrics"]["images_with_integrity_violations"], 1)

    def test_incomplete_pagination_fails_instead_of_publishing_partial_totals(self):
        client = FakeClient([{"totalCount": 2, "images": [], "statistics": []}])
        with self.assertRaisesRegex(RuntimeError, "stopped"):
            RUNTIME.collect(client)

    def test_identical_display_rows_are_preserved_when_reported_total_includes_them(self):
        row = {"registry": "r", "repositoryPath": "repo/a", "name": "a"}
        client = FakeClient([{"totalCount": 2, "images": [row, row], "statistics": []}])
        rows, _statistics, _pages = RUNTIME.collect(client)
        self.assertEqual(len(rows), 2)

    def test_bounded_fix_enrichment_resolves_manifest_and_counts_fixes(self):
        rows = [{"registry": "r", "repositoryPath": "repo/image", "name": "image", "riskiestTag": "1.0",
                 "risks": ["critical_and_applicable_cves"], "riskiestTagVulns": {"total": 2}}]
        value = RUNTIME.enrich_top_risk(FakeEnrichmentClient(), rows, 10)
        self.assertEqual(value["status"], "available")
        self.assertEqual(value["images_enriched"], 1)
        self.assertEqual(value["metrics"]["fixable_critical_high_findings"], 1)
        self.assertEqual(value["metrics"]["fixable_applicable_critical_high_findings"], 1)

    def test_snapshot_trend_requires_prior_successful_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first = {"status": "available", "time_basis": "current_state", "collected_at": "2026-12-01T00:00:00Z",
                     "metrics": {"running_images": 10, "scanned_images": 4}}
            RUNTIME.attach_trend(first, [])
            RUNTIME.write_snapshot(first, root, "2026-12-06")
            second = {"status": "available", "time_basis": "current_state", "collected_at": "2026-12-08T00:00:00Z",
                      "metrics": {"running_images": 12, "scanned_images": 6}}
            prior = RUNTIME.comparable_snapshots(root, "2026-12-13")
            RUNTIME.attach_trend(second, prior)
            self.assertEqual(second["trend_status"], "available")
            self.assertEqual([row["running_image_tags"] for row in second["running_image_trend"]], [10, 12])

    def test_same_period_snapshot_is_replaced_not_compared_to_itself(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            value = {"status": "available", "time_basis": "current_state", "collected_at": "2026-12-08T00:00:00Z",
                     "metrics": {"running_images": 12}}
            RUNTIME.write_snapshot(value, root, "2026-12-13")
            self.assertEqual(RUNTIME.comparable_snapshots(root, "2026-12-13"), [])
            self.assertEqual(len(list(root.glob("*.json"))), 1)


if __name__ == "__main__":
    unittest.main()
