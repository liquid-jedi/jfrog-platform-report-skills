import importlib.util
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("live_builder", ROOT / "scripts" / "build_report_from_live_evidence.py")
BUILDER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BUILDER)


class PeriodLabelTests(unittest.TestCase):
    def test_cross_month_week_names_both_months(self):
        zone = ZoneInfo("Asia/Kolkata")
        start = datetime(2026, 11, 30, tzinfo=zone)
        end = datetime(2026, 12, 6, 23, 59, 59, tzinfo=zone)
        self.assertEqual(
            BUILDER.format_period_label(start, end, "weekly"),
            "November 30, 2026 – December 6, 2026",
        )

    def test_same_month_week_is_compact_but_unambiguous(self):
        start = datetime(2026, 11, 9)
        end = datetime(2026, 11, 15)
        self.assertEqual(BUILDER.format_period_label(start, end, "weekly"), "November 9–15, 2026")

    def test_monthly_period_uses_month_and_year(self):
        start = datetime(2026, 11, 1)
        end = datetime(2026, 11, 30)
        self.assertEqual(BUILDER.format_period_label(start, end, "monthly"), "November 2026")


if __name__ == "__main__":
    unittest.main()
