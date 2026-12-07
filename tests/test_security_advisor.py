from datetime import datetime, timezone
import json
from pathlib import Path
import socket
import ssl
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import kblife_public_probe as probe
import kblife_security_advisor as advisor
import kblife_daily_preflight as daily
import kblife_openai_client as openai_client


class PublicProbeTest(unittest.TestCase):
    def test_only_public_dns_is_accepted_including_mixed_answers(self):
        for ips in (["127.0.0.1"], ["10.1.2.3"], ["100.64.1.1"], ["::1"],
                    ["169.254.169.254"], ["8.8.8.8", "10.0.0.1"], []):
            answers = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 443)) for ip in ips]
            with patch.object(probe.socket, "getaddrinfo", return_value=answers):
                with self.assertRaises(ValueError):
                    probe.public_address(probe.HOSTS[0])

    def test_connect_pins_ip_and_preserves_tls_server_hostname(self):
        conn = probe.PinnedHTTPSConnection(probe.HOSTS[0], "8.8.8.8")
        raw = Mock()
        context = Mock()
        conn.tls_context = context
        with patch.object(probe.socket, "create_connection", return_value=raw) as connect:
            conn.connect()
        connect.assert_called_once_with(("8.8.8.8", 443), timeout=4)
        context.wrap_socket.assert_called_once_with(raw, server_hostname=probe.HOSTS[0])

    def test_window_uses_kst_and_never_resolves_outside_window(self):
        self.assertTrue(probe.in_window(datetime(2026, 10, 24, 22, tzinfo=timezone.utc)))
        self.assertFalse(probe.in_window(datetime(2026, 10, 24, 23, tzinfo=timezone.utc)))
        with patch.object(probe, "public_address") as dns:
            result = probe.observe(probe.HOSTS[0], Mock(),
                                   lambda: datetime(2026, 10, 25, 8, tzinfo=probe.KST))
        self.assertEqual(result["status"], "outside_window")
        dns.assert_not_called()

    def test_unknown_host_rejected_without_dns(self):
        with patch.object(probe, "public_address") as dns:
            with self.assertRaises(ValueError):
                probe.observe("tadmin.kblife.co.kr", Mock())
        dns.assert_not_called()

    def test_head_only_redirect_not_followed_and_sensitive_headers_not_saved(self):
        response = Mock(status=302)
        response.getheaders.return_value = [("Set-Cookie", "private-secret"),
                                            ("Location", "https://outside.invalid/secret"),
                                            ("Strict-Transport-Security", "max-age=100")]
        connection = Mock()
        connection.getresponse.return_value = response
        connection.sock.version.return_value = "TLSv1.3"
        connection.sock.getpeercert.return_value = {"notAfter": "Nov  5 15:00:00 2027 GMT"}
        with patch.object(probe, "public_address", return_value="8.8.8.8"), \
                patch.object(probe, "PinnedHTTPSConnection", return_value=connection):
            row = probe.observe(probe.HOSTS[0], Mock(),
                                lambda: datetime(2026, 10, 25, 7, tzinfo=probe.KST))
        self.assertEqual(connection.request.call_args.args, ("HEAD", "/"))
        connection.request.assert_called_once()
        response.read.assert_not_called()
        self.assertEqual(row["http_status"], 302)
        self.assertEqual(row["certificate_not_after"], "2027-11-06T00:00:00+09:00")
        self.assertNotIn("secret", json.dumps(row))
        self.assertTrue(row["headers_present"]["strict-transport-security"])

    def test_certificate_failure_never_requests_http(self):
        connection = Mock()
        connection.connect.side_effect = ssl.SSLCertVerificationError("bad cert")
        with patch.object(probe, "public_address", return_value="8.8.8.8"), \
                patch.object(probe, "PinnedHTTPSConnection", return_value=connection):
            row = probe.observe(probe.HOSTS[0], Mock(),
                                lambda: datetime(2026, 10, 25, 7, tzinfo=probe.KST))
        self.assertEqual(row["status"], "tls_verification_failed")
        connection.request.assert_not_called()

    def test_dns_and_tcp_failures_keep_their_distinct_stages(self):
        with patch.object(probe, "public_address", side_effect=socket.gaierror(socket.EAI_NONAME, "no name")):
            dns_row = probe.observe(probe.HOSTS[0], Mock(), authorized_now=True)
        with patch.object(probe, "public_address", return_value="8.8.8.8"), \
                patch.object(probe.socket, "create_connection", side_effect=TimeoutError):
            tcp_row = probe.observe(probe.HOSTS[0], Mock(), authorized_now=True)
        self.assertEqual((dns_row["error_stage"], dns_row["error_category"]), ("dns", "name_not_found"))
        self.assertEqual((tcp_row["error_stage"], tcp_row["error_category"]), ("tcp", "timeout"))
        for row in (dns_row, tcp_row):
            self.assertFalse(row["attempted"])
            self.assertNotIn("http_status", row)
            self.assertNotIn("tls_valid", row)
            self.assertGreaterEqual(row["latency_ms"], 0)

    def test_backpressure_stops_remaining_hosts(self):
        for code in (429, 503):
            with patch.object(probe, "observe", return_value={"http_status": code}) as observe, \
                    patch.object(probe.time, "sleep"), patch("builtins.print"):
                probe.main()
            observe.assert_called_once()


class AdvisorTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "config").mkdir()
        (self.root / "docs/report").mkdir(parents=True)
        self.config = json.loads((ROOT / "config/kblife-assessment.json").read_text())
        for name in ("kblife-assessment.json", "kblife-security-cases.json"):
            (self.root / "config" / name).write_bytes((ROOT / "config" / name).read_bytes())
        self.settings = self.config["security_advisor"]
        self.now = datetime(2026, 10, 25, 7, tzinfo=probe.KST)
        self.rows = [{"host": h, "status": "outside_window", "attempted": False} for h in probe.HOSTS]

    def test_catalog_has_24_unique_historical_cases_and_internal_exclusions(self):
        cases = advisor.load_cases(self.root)
        self.assertEqual(len(cases), 24)
        self.assertEqual({c["id"] for c in cases if c["scope"] == "internal"},
                         {f"W-{i}" for i in range(12, 17)})
        for cid in ("W-7", "W-9", "W-16", "M-1"):
            case = next(c for c in cases if c["id"] == cid)
            self.assertTrue(any("확인" in p for p in case["prerequisites"]))

    def test_scope_and_model_changes_fail_closed(self):
        self.config["scope"]["selected_hosts"].append("evil.invalid")
        with self.assertRaises(ValueError):
            advisor.validate_config(self.config)
        self.config["scope"]["selected_hosts"].pop()
        self.settings["ai"]["base_url"] = "https://other-model.invalid"
        with self.assertRaises(ValueError):
            advisor.validate_config(self.config)

    def test_out_of_window_setup_or_disabled_never_starts_collector(self):
        run = Mock()
        for now, setup, enabled in [(self.now.replace(hour=8), False, True),
                                    (self.now, True, True), (self.now, False, False)]:
            self.settings["public_metadata_enabled"] = enabled
            rows = advisor.collect_public(self.settings, now, setup, run)
            self.assertEqual(len(rows), 8)
            self.assertFalse(any(r["attempted"] for r in rows))
        run.assert_not_called()

    def test_collector_timeout_preserves_partial_attempt_without_success_claim(self):
        row = {"host": probe.HOSTS[0], "status": "collecting", "attempted": True}
        run = Mock(side_effect=subprocess.TimeoutExpired("probe", 45, output=json.dumps(row).encode()))
        rows = advisor.collect_public(self.settings, self.now, run=run)
        self.assertEqual(rows[0]["status"], "collecting")
        self.assertTrue(rows[0]["attempted"])
        self.assertTrue(all(r["status"] == "not_run" for r in rows[1:]))
        self.assertLessEqual(run.call_args.kwargs["timeout"], 45)

    def test_ai_request_has_no_tools_raw_responses_or_internal_cases(self):
        run = Mock(return_value=SimpleNamespace(returncode=0, stdout=json.dumps({
            "artex": "healthy", "ai": "failed_or_invalid_response", "recommendations": []})))
        rows = [{**self.rows[0], "cookie": "secret", "body": "private"}]
        advisor.request_analysis(self.settings, advisor.load_cases(self.root), rows, run)
        payload = json.loads(run.call_args.kwargs["input"])
        self.assertNotIn("secret", json.dumps(payload))
        self.assertNotIn("private", json.dumps(payload))
        self.assertNotIn("W-16", json.dumps(payload))
        self.assertNotIn("tools", payload)

    def test_analysis_schema_rejects_invented_case_and_free_text(self):
        payload = {"ai_enabled": True, "ai_provider": "qwen", "evidence": {"cases": [{"id": "M-1"}, {"id": "M-5"}, {"id": "M-6"}]}}
        valid = [{"case_id": cid, "reason": "authentication_boundary"} for cid in ("M-1", "M-5", "M-6")]
        for items, expected in [(valid, "ok"), ([{**i, "verdict": "fixed"} for i in valid], "failed_or_invalid_response"),
                                ([{**i, "case_id": "invented"} for i in valid], "failed_or_invalid_response")]:
            response = {"choices": [{"message": {"content": json.dumps({"recommendations": items})}}]}
            with patch.object(advisor, "local_json", side_effect=[{"ok": True, "service": "artex"}, response]) as call:
                result = advisor.analyze(payload)
            self.assertEqual(result["ai"], expected)
            self.assertNotIn("tools", call.call_args.args[-1])

    def test_ai_failure_still_produces_actionable_report_and_immutable_evidence(self):
        failure = {"artex": "unavailable", "ai": "timeout_or_process_failed", "recommendations": []}
        with patch.object(advisor, "collect_public", return_value=self.rows), \
                patch.object(advisor, "request_analysis", return_value=failure):
            path, code = daily.write_daily_report(self.root, self.now)
        self.assertEqual(code, 0)
        report = path.read_text()
        self.assertIn("AI 분석 미완료", report)
        self.assertIn("M-1", report)
        self.assertIn("서버", report)
        self.assertIn("미검증", report)
        self.assertEqual(len(list((self.root / "docs/report").glob("evidence_*.json"))), 1)
        self.assertFalse((self.root / "docs/report/evidence_20261025.json").exists())

    def test_openai_evidence_unapproved_never_reads_key_or_contacts_provider(self):
        payload = {"ai_enabled": True, "ai_provider": "openai", "evidence": {
            "cases": [{"id": cid} for cid in ("M-1", "M-5", "M-6")]}}
        with patch.object(advisor, "local_json", return_value={"ok": True, "service": "artex"}), \
                patch.object(openai_client, "read_key") as key, \
                patch.object(openai_client.http.client, "HTTPSConnection") as network:
            result = advisor.analyze(payload)
        self.assertEqual(result["ai"], "external_evidence_not_approved")
        key.assert_not_called()
        network.assert_not_called()

    def test_openai_approved_branch_validates_output_and_uses_enum_schema(self):
        ids = ("M-1", "M-5", "M-6")
        items = [{"case_id": cid, "reason": "authentication_boundary"} for cid in ids]
        payload = {"ai_enabled": True, "ai_provider": "openai", "external_evidence_approved": True,
                   "evidence": {"cases": [{"id": cid} for cid in ids]}}
        response = {"choices": [{"message": {"content": json.dumps({"recommendations": items})}}]}
        with patch.object(advisor, "local_json", return_value={"ok": True, "service": "artex"}), \
                patch.object(advisor, "openai_complete", return_value=response) as complete:
            result = advisor.analyze(payload)
        self.assertEqual(result["ai"], "ok")
        self.assertEqual(result["provider"], "openai")
        self.assertTrue(complete.call_args.kwargs["external_evidence_approved"])
        schema = complete.call_args.args[1]["json_schema"]
        self.assertTrue(schema["strict"])
        self.assertEqual(schema["schema"]["properties"]["recommendations"]["items"]["properties"]["case_id"]["enum"], list(ids))

    def test_disabled_openai_does_not_call_any_model(self):
        payload = {"ai_enabled": False, "ai_provider": "openai", "evidence": {"cases": []}}
        with patch.object(advisor, "local_json", return_value={"ok": True, "service": "artex"}) as local, \
                patch.object(advisor, "openai_complete") as complete:
            result = advisor.analyze(payload)
        self.assertEqual(result["ai"], "disabled")
        local.assert_called_once_with("GET", "127.0.0.1", 8787, "/api/health")
        complete.assert_not_called()

    def test_previous_day_only_and_failed_observation_not_fixed(self):
        old = {"date": "2026-10-24", "observations": self.rows}
        (self.root / "docs/report/evidence_20261024.json").write_text(json.dumps(old))
        changes = advisor.compare_previous(self.root, self.now, self.rows)
        self.assertEqual(len(changes), 8)
        self.assertTrue(all("판정 불가" in c for c in changes))

    def test_post_collection_failure_never_claims_zero_access(self):
        with patch.object(daily, "build_advisory", side_effect=OSError("disk full")):
            path, code = daily.write_daily_report(self.root, self.now)
        self.assertEqual(code, 1)
        self.assertIn("일부 관찰이 실행되었을 수 있음", path.read_text())
        self.assertNotIn("0건", path.read_text())


if __name__ == "__main__":
    unittest.main()
