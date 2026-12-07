from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from kblife_monitoring_runner import collect_once, next_run, scheduler, KST, HOSTS


class MonitoringRunnerTest(unittest.TestCase):
    @patch('kblife_monitoring_runner.time.sleep', side_effect=InterruptedError)
    @patch('kblife_monitoring_runner.subprocess.run')
    @patch('kblife_monitoring_runner.datetime')
    def test_scheduler_fires_at_seven_then_records_next_day(self, clock, run, sleep):
        clock.now.side_effect = [datetime(2026,12,5,6,59,59,tzinfo=KST)] + [
            datetime(2026,12,5,7,0,1,tzinfo=KST)] * 4
        run.return_value.returncode = 0
        run.return_value.stdout = '{"result":"complete","observed":8,"total":8}'
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaises(InterruptedError):
                scheduler(root)
            state = json.loads((root/'.local-state/monitoring/collector.json').read_text())
            self.assertEqual(state['next_run'], '2026-12-06T07:00:00+09:00')
            self.assertEqual(state['last_run']['observed'], 8)
            self.assertEqual(run.call_count, 1)
            self.assertIn('scheduled', run.call_args.args[0])
            self.assertEqual(run.call_args.kwargs['timeout'], 60)

    def test_next_run_is_korea_seven_and_rolls_to_next_day(self):
        before = datetime(2026, 12, 5, 6, 59, 59, tzinfo=KST)
        self.assertEqual(next_run(before).isoformat(), '2026-12-05T07:00:00+09:00')
        self.assertEqual(next_run(before.astimezone(timezone.utc)), next_run(before))
        self.assertEqual(next_run(before.replace(hour=7)).day, 6)

    @patch('kblife_monitoring_runner.time.sleep')
    @patch('kblife_monitoring_runner.observe')
    def test_completed_scheduled_run_publishes_all_hosts_and_failure_counts(self, observe, sleep):
        observe.side_effect = lambda host, emit, **kwargs: {
            'host':host, 'status':'connection_failed', 'error_stage':'tcp', 'method':'HEAD'}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'config').mkdir()
            (root/'config/kblife-assessment.json').write_text(json.dumps({'scope': {'candidate_hosts': []}}))
            result = collect_once(root, 'scheduled')
            self.assertEqual(result['observed'], 0)
            self.assertEqual(observe.call_count, 8)
            snapshot = json.loads((root/'.local-state/monitoring/sites.json').read_text())
            self.assertEqual([s['host'] for s in snapshot['sites']], list(HOSTS))
            self.assertEqual(snapshot['history'][0]['observed'], 0)
            self.assertEqual(snapshot['history'][0]['total'], 8)
            self.assertEqual(snapshot['completed_at'], result['completed_at'])
