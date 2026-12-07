from datetime import datetime, timezone
import fcntl
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "daily_preflight", ROOT / "scripts/kblife_daily_preflight.py")
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


class DailyPreflightTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "config").mkdir()
        self.config = json.loads((ROOT / "config/kblife-assessment.json").read_text())
        self.config["security_advisor"]["enabled"] = False
        self.config["reporting"]["scheduler"]["enabled"] = True
        self.save_config()

    def save_config(self):
        (self.root / "config/kblife-assessment.json").write_text(json.dumps(self.config))

    def test_filename_uses_korean_date_and_setup_is_not_a_scan(self):
        path, code = runner.write_daily_report(
            self.root, datetime(2026, 10, 19, 15, 5, tzinfo=timezone.utc), True)
        self.assertEqual(path.name, "report_20261020.md")
        self.assertEqual(code, 0)
        self.assertIn("설정 확인 — 실점검 미실행", path.read_text())
        self.assertIn("검사 시도: 0건", path.read_text())

    def test_window_start_inclusive_end_exclusive(self):
        for hour, minute, expected in [(6, 59, "시간대 밖"), (7, 0, "보류"),
                                       (7, 59, "보류"), (8, 0, "시간대 밖")]:
            with self.subTest(hour=hour, minute=minute):
                body = runner.describe_attempt(
                    self.config, datetime(2026, 10, 20, hour, minute, tzinfo=runner.KST), False)
                self.assertIn(expected, body)

    def test_same_day_attempts_preserve_existing_report(self):
        now = datetime(2026, 10, 20, 7, tzinfo=runner.KST)
        path, _ = runner.write_daily_report(self.root, now)
        with path.open("a") as report:
            report.write("\n기존 수동 기록\n")
        runner.write_daily_report(self.root, now)
        text = path.read_text()
        self.assertIn("기존 수동 기록", text)
        self.assertEqual(text.count("# KB라이프 일일 점검 기록"), 1)
        self.assertEqual(text.count("## 2026-10-20 07:00:00 KST"), 2)

    def test_disabled_schedule_is_recorded_as_skipped(self):
        self.config["reporting"]["scheduler"]["enabled"] = False
        self.save_config()
        path, _ = runner.write_daily_report(
            self.root, datetime(2026, 10, 20, 7, tzinfo=runner.KST))
        self.assertIn("건너뜀 — 사전점검 예약 비활성", path.read_text())

    def test_bad_config_still_produces_failure_report(self):
        (self.root / "config/kblife-assessment.json").write_text("{invalid")
        path, code = runner.write_daily_report(self.root)
        self.assertEqual(code, 1)
        self.assertIn("설정 파일 읽기 또는 검증 실패", path.read_text())

    def test_overlap_skips_without_creating_second_report(self):
        directory = self.root / "docs/report"
        directory.mkdir(parents=True)
        with (directory / ".daily-report.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            path, code = runner.write_daily_report(self.root)
        self.assertIsNone(path)
        self.assertEqual(code, 0)
        self.assertEqual(list(directory.glob("report_*.md")), [])

    def test_mail_runs_after_report_exists_even_for_failed_assessment(self):
        path, _ = runner.write_daily_report(self.root)
        body = path.read_bytes()
        def send(command, **kwargs):
            self.assertEqual(Path(command[-1]).read_bytes(), body)
            return SimpleNamespace(returncode=0)
        with patch.object(runner, "write_daily_report", return_value=(path, 1)), \
                patch.object(runner.sys, "argv", ["preflight", "--email"]), \
                patch.object(runner.subprocess, "run", side_effect=send) as mock_send:
            self.assertEqual(runner.main(), 1)
            mock_send.assert_called_once()

    def test_setup_record_does_not_send_mail(self):
        path, _ = runner.write_daily_report(self.root)
        with patch.object(runner, "write_daily_report", return_value=(path, 0)), \
                patch.object(runner.sys, "argv", ["preflight", "--record-setup", "--email"]), \
                patch.object(runner.subprocess, "run") as mock_send:
            self.assertEqual(runner.main(), 0)
            mock_send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
