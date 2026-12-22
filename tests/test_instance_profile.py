import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
SPEC = importlib.util.spec_from_file_location("instance_profile", ROOT / "scripts" / "instance_profile.py")
PROFILE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PROFILE)


class InstanceProfileTests(unittest.TestCase):
    def test_proposal_uses_only_usable_capabilities(self):
        discovery = {"verified_at": "2026-12-12T00:00:00Z", "capabilities": {
            "artifactory": {"status": "available"}, "xray": {"status": "available"},
            "curation": {"status": "unlicensed"}, "apptrust": {"status": "unsupported"},
            "ai-security": {"status": "no_data"}, "access": {"status": "available"},
            "jas": {"status": "feature_detect_during_collection"}, "runtime": {"status": "unsupported"},
        }}
        with tempfile.TemporaryDirectory() as temp:
            original = PROFILE.default_profile_path
            PROFILE.default_profile_path = lambda server: Path(temp) / server / "economic-profile.json"
            try:
                value = PROFILE.propose("example", discovery, "Asia/Kolkata", "~/reports")
            finally:
                PROFILE.default_profile_path = original
        self.assertIn("artifactory", value["default_sections"])
        self.assertIn("access", value["default_sections"])
        self.assertNotIn("curation", value["default_sections"])
        self.assertNotIn("runtime", value["default_sections"])
        self.assertEqual(value["economic_model"]["status"], "not_configured")

    def test_saved_profile_summary_prompts_for_review(self):
        value = {"server_id": "example", "timezone": "UTC", "report_root": "~/reports",
                 "dashboard_preset": "full_available_platform", "default_sections": ["executive"],
                 "capabilities_verified_at": None, "capabilities": {}, "economic_model": {},
                 "large_collection_policy": "ask"}
        self.assertIn("refresh capability discovery", PROFILE.summary(value)["prompt"])


if __name__ == "__main__":
    unittest.main()
