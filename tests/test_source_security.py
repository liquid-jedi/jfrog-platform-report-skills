import importlib.util
import json
import tempfile
import unittest
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
SPEC = importlib.util.spec_from_file_location("source_security", ROOT / "scripts" / "collect_source_security.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class SourceSecurityTests(unittest.TestCase):
    def test_missing_scanner_field_is_unavailable_not_zero(self):
        payloads = [{"scan_results": {"cves": []}}]
        count, present = MODULE.count_optional_list(payloads, "secrets", "secret_findings")
        self.assertIsNone(count)
        self.assertEqual(present, 0)

    def test_present_empty_scanner_field_is_observed_zero(self):
        payloads = [{"scan_results": {"secrets": []}}]
        count, present = MODULE.count_optional_list(payloads, "secrets", "secret_findings")
        self.assertEqual(count, 0)
        self.assertEqual(present, 1)

    def test_stable_key_is_deterministic(self):
        self.assertEqual(MODULE.stable_key("main"), MODULE.stable_key("main"))
        self.assertNotEqual(MODULE.stable_key("main"), MODULE.stable_key("release"))


class SourceSecurityMergeTests(unittest.TestCase):
    def test_merge_adds_period_metrics_and_preserves_unavailable_scanners(self):
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            report = temp / "report.json"
            evidence = temp / "source.json"
            output = temp / "out.json"
            report.write_text(json.dumps({"jas": {"status": "partial", "metrics": [], "note": "Config only."}}))
            evidence.write_text(json.dumps({
                "status": "available", "source": "test", "collected_at": "2026-12-12T00:00:00Z",
                "period": {"start": "2026-11-29T18:30:00Z", "end": "2026-12-06T18:29:59Z"},
                "metrics": {"repositories_scanned_in_period": 2, "commit_scan_events": 3,
                            "cve_findings": 7, "fixable_cve_findings": 4,
                            "secret_findings": None, "iac_findings": 0},
                "scanner_coverage": {"secrets": {"status": "unavailable"},
                                     "iac": {"status": "available"}},
            }))
            import subprocess, sys
            subprocess.run([sys.executable, str(ROOT / "scripts" / "merge_current_evidence.py"),
                            "--report", str(report), "--source-security-evidence", str(evidence),
                            "--output", str(output)], check=True, capture_output=True, text=True)
            merged = json.loads(output.read_text())
            metrics = {item["id"]: item for item in merged["jas"]["metrics"]}
            self.assertEqual(metrics["jas-source-fixable-cves"]["value"], 4)
            self.assertEqual(metrics["jas-source-iac"]["value"], 0)
            self.assertNotIn("jas-source-secrets", metrics)
            self.assertEqual(merged["jas"]["source_scans"]["scanner_coverage"]["secrets"]["status"], "unavailable")


if __name__ == "__main__":
    unittest.main()
