import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("local_logs", ROOT / "scripts" / "analyze_artifactory_logs.py")
LOCAL_LOGS = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(LOCAL_LOGS)


class ArtifactoryLocalLogTests(unittest.TestCase):
    def test_large_local_input_requires_bound_fingerprint(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "large.log"
            path.write_bytes(b"x" * 20)
            start = datetime(2026, 11, 1, tzinfo=timezone.utc)
            end = datetime(2026, 11, 2, tzinfo=timezone.utc)
            value = LOCAL_LOGS.input_preflight([path], start, end, file_threshold=10, total_threshold=100)
            self.assertTrue(value["large_collection"])
            self.assertEqual(len(value["fingerprint"]), 16)

    def test_complete_week_is_aggregated_without_ips_or_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            access = root / "artifactory-access.log"
            request = root / "artifactory-request.log"
            access.write_text("\n".join([
                "2026-11-29T18:30:00.000Z [a] [ACCEPTED DOWNLOAD] npm-remote-cache:left-pad.tgz for client : alice / 10.0.0.1 [token]",
                "2026-12-01T10:00:00.000Z [b] [DENIED DEPLOY] docker-local:image for client : ci-bot / 10.0.0.2 [token]",
                "2026-12-06T18:29:59.000Z [c] [ACCEPTED LOGIN] for client : alice / 10.0.0.1 [token]",
            ]) + "\n", encoding="utf-8")
            request.write_text(
                "2026-12-01T10:00:00.000Z|t|10.0.0.1|alice|GET|api/test|200|0|42|12|npm\n",
                encoding="utf-8",
            )
            payload = LOCAL_LOGS.analyze(
                [access], [request],
                datetime(2026, 11, 29, 18, 30, tzinfo=timezone.utc),
                datetime(2026, 12, 6, 18, 29, 59, tzinfo=timezone.utc),
            )
            self.assertTrue(payload["complete"])
            self.assertEqual(payload["metrics"]["active_authenticated_identities"], 2)
            self.assertEqual(payload["metrics"]["denied_access_events"], 1)
            rendered = json.dumps(payload)
            self.assertNotIn("10.0.0.1", rendered)
            self.assertNotIn("left-pad.tgz", rendered)

    def test_partial_file_is_not_promoted_as_complete_week(self):
        with tempfile.TemporaryDirectory() as tmp:
            access = Path(tmp) / "access.log"
            access.write_text(
                "2026-12-01T10:00:00.000Z [a] [ACCEPTED LOGIN] for client : alice / 10.0.0.1 [token]\n",
                encoding="utf-8",
            )
            payload = LOCAL_LOGS.analyze(
                [access], [],
                datetime(2026, 11, 29, 18, 30, tzinfo=timezone.utc),
                datetime(2026, 12, 6, 18, 29, 59, tzinfo=timezone.utc),
            )
            self.assertEqual(payload["status"], "partial")
            self.assertFalse(payload["complete"])

    def test_cli_requires_a_log_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run([
                sys.executable, str(ROOT / "scripts" / "analyze_artifactory_logs.py"),
                "--date-from", "2026-11-29T18:30:00Z", "--date-to", "2026-12-06T18:29:59Z",
                "--output", str(Path(tmp) / "out.json"),
            ], text=True, capture_output=True)
            self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
