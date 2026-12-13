from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from run_citysignal_verification import latest_failed_report


class LatestFailedReportTests(unittest.TestCase):
    def test_selects_newest_failed_run_and_ignores_newer_pass(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_dir = Path(temporary_directory)
            reports = (
                ("2026-11-20_100000_verification_old", "FAIL"),
                ("2026-11-25_100000_verification_latest_failure", "FAIL"),
                ("2026-11-26_100000_verification_pass", "PASS"),
            )
            for run_id, verdict in reports:
                run_dir = output_dir / run_id
                run_dir.mkdir()
                (run_dir / "verification.json").write_text(
                    json.dumps({"run_id": run_id, "verdict": verdict, "checks": []}),
                    encoding="utf-8",
                )

            selected = latest_failed_report(output_dir)

            self.assertIsNotNone(selected)
            report_path, report = selected
            self.assertEqual(report["run_id"], reports[1][0])
            self.assertEqual(report_path.parent.name, reports[1][0])


if __name__ == "__main__":
    unittest.main()