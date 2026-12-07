import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import kblife_on_demand_assessment as live

class LiveAssessmentTest(unittest.TestCase):
    def test_cookie_values_never_retained(self):
        _, summary=live.summarize_headers([('Set-Cookie','SESSION=secret; Secure; HttpOnly; SameSite=Lax'),('X-Frame-Options','SAMEORIGIN')])
        self.assertNotIn('secret',json.dumps(summary))
        self.assertNotIn('SESSION',json.dumps(summary))
        self.assertEqual(summary['cookie_attributes'],[{'secure':True,'httponly':True,'samesite':'lax'}])
        self.assertTrue(summary['x_frame_options_valid'])

    def test_csp_report_only_is_not_enforcement(self):
        _, summary=live.summarize_headers([('Content-Security-Policy-Report-Only',"frame-ancestors 'none'"),('X-Frame-Options','ALLOW-FROM example.org')])
        self.assertTrue(summary['csp_report_only'])
        self.assertFalse(summary['csp_frame_ancestors'])
        self.assertFalse(summary['x_frame_options_valid'])

    def test_html_signals_do_not_store_content(self):
        parser=live.PageSignals()
        parser.feed('<script src="http://example.test/a.js"></script><form action="http://example.test/login"><input type="password" value="private"></form>')
        self.assertEqual(parser.mixed_active_content,1)
        self.assertEqual(parser.insecure_form_actions,1)
        self.assertEqual(parser.password_fields,1)

    def test_unknown_host_no_dns(self):
        with patch.object(live,'public_address') as dns:
            with self.assertRaises(ValueError):live.collect_host('127.0.0.1',lambda _:None)
            dns.assert_not_called()

    def test_external_redirect_not_followed_and_no_query_saved(self):
        response=Mock(status=302)
        response.getheaders.return_value=[('Location','https://outside.test/?token=private')]
        connection=Mock()
        connection.getresponse.return_value=response
        connection.sock.getpeercert.return_value={}
        rows=[]
        with patch.object(live,'public_address',return_value='8.8.8.8'),patch.object(live,'PinnedHTTPSConnection',return_value=connection),patch.object(live.time,'sleep'):
            live.collect_host(live.HOSTS[0],rows.append)
        self.assertEqual(connection.request.call_count,1)
        self.assertFalse(rows[-1]['redirect']['followed_next'])
        self.assertNotIn('private',str(rows))
        self.assertEqual(connection.request.call_args.args[0],'GET')

    def test_503_stops_collection(self):
        response=Mock(status=503)
        response.getheaders.return_value=[]
        connection=Mock()
        connection.getresponse.return_value=response
        connection.sock.getpeercert.return_value={}
        with patch.object(live,'public_address',return_value='8.8.8.8'),patch.object(live,'PinnedHTTPSConnection',return_value=connection),patch.object(live.time,'sleep'):
            self.assertFalse(live.collect_host(live.HOSTS[0],lambda _:None))

    def test_body_timeout_keeps_observed_http_and_tls(self):
        response=Mock(status=200)
        response.getheaders.return_value=[('Content-Type','text/html')]
        response.read.side_effect=TimeoutError()
        connection=Mock()
        connection.getresponse.return_value=response
        connection.sock.getpeercert.return_value={}
        rows=[]
        with patch.object(live,'public_address',return_value='8.8.8.8'),patch.object(live,'PinnedHTTPSConnection',return_value=connection),patch.object(live.time,'sleep'):
            live.collect_host(live.HOSTS[0],rows.append)
        self.assertEqual(rows[-1]['status'],'observed')
        self.assertEqual(rows[-1]['http_status'],200)
        self.assertTrue(rows[-1]['tls_verified'])
        self.assertTrue(rows[-1]['body_incomplete'])
        self.assertEqual(rows[-1]['error_stage'],'body')

if __name__=='__main__':unittest.main()
