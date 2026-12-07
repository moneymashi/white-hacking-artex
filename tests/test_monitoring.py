import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from kblife_monitoring import HOSTS, normalize, publish_latest


class MonitoringTest(unittest.TestCase):
    def test_failure_is_not_healthy_and_secrets_and_out_of_scope_are_dropped(self):
        sites = normalize([{'host': HOSTS[0], 'status': 'connection_failed', 'cookie': 'secret'},
                           {'host': 'internal.invalid', 'status': 'observed', 'http_status': 200}], {}, '2026-11-03T00:00:00+09:00')
        self.assertEqual(len(sites), 8)
        self.assertEqual(sum(s['status'] == 'observed' for s in sites), 0)
        self.assertNotIn('secret', json.dumps(sites))
        self.assertNotIn('http_status', sites[0])
        self.assertEqual(sites[1]['status'], 'not_checked')

    def test_last_redirect_result_wins_and_tls_is_preserved(self):
        sites = normalize([{'host': HOSTS[0], 'status': 'observed', 'http_status': 302},
                           {'host': HOSTS[0], 'status': 'observed', 'http_status': 200,
                            'tls_valid': True, 'headers_present': {'strict-transport-security': True}}], {}, 'now')
        self.assertEqual(sites[0]['http_status'], 200)
        self.assertTrue(sites[0]['tls_verified'])
        self.assertFalse(sites[0]['headers_present']['content-security-policy'])

    def test_newer_failed_collection_replaces_old_success_but_setup_does_not(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'config').mkdir(); (root/'docs/report').mkdir(parents=True)
            (root/'config/kblife-assessment.json').write_text(json.dumps({'scope': {'candidate_hosts': []}}))
            for name, stamp, row in [
                ('old', '2026-11-01T07:00:00+09:00', {'status':'observed','http_status':200}),
                ('new', '2026-11-02T07:00:00+09:00', {'status':'connection_failed'}),
                ('setup', '2026-11-03T07:00:00+09:00', {'status':'outside_window'}),
            ]:
                (root/f'docs/report/evidence_20261103_{name}.json').write_text(json.dumps(
                    {'generated_at': stamp, 'observations':[{'host':HOSTS[0], **row}]}))
            (root/'docs/report/evidence_20261103_broken.json').write_text('{')
            result = publish_latest(root)
            self.assertEqual(result['sites'][0]['status'], 'connection_failed')
            self.assertEqual(len(result['history']), 2)
            self.assertEqual(result['history'][-1]['observed'], 0)
            self.assertEqual(json.loads((root/'.local-state/monitoring/sites.json').read_text()), result)

    def test_interrupted_collection_retains_explicit_incomplete_and_unchecked(self):
        sites = normalize([{'host':HOSTS[0],'status':'started'}], {}, 'now')
        self.assertEqual(sites[0]['status'], 'incomplete')
        self.assertEqual(sites[1]['status'], 'not_checked')

    def test_in_progress_run_does_not_replace_completed_run(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'config').mkdir(); (root/'docs/report').mkdir(parents=True)
            (root/'config/kblife-assessment.json').write_text(json.dumps({'scope': {'candidate_hosts': []}}))
            for name, complete in [('old', True), ('new', False)]:
                at = '2026-12-05T07:00:00+09:00' if complete else '2026-12-05T08:00:00+09:00'
                rows = [{'kind':'authorization','at':at},
                        {'host': HOSTS[0], 'status':'observed','http_status':200}]
                if complete:
                    rows.append({'kind':'complete','at':at})
                (root/f'docs/report/live_assessment_{name}.jsonl').write_text(
                    '\n'.join(json.dumps(row) for row in rows))
            result = publish_latest(root)
            self.assertEqual(result['source'], 'live_assessment_old.jsonl')
            self.assertEqual(len(result['history']), 1)
            self.assertEqual(result['history'][0]['http_ok'], 1)
