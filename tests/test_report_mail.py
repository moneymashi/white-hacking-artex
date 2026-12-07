from email import policy
from email.parser import BytesParser
import importlib.util
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("report_mail", ROOT / "scripts/kblife_report_mail.py")
mailer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mailer)


class ReportMailTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "config").mkdir()
        (self.root / "docs/report").mkdir(parents=True)
        self.config = json.loads((ROOT / "config/kblife-assessment.json").read_text())
        (self.root / "config/kblife-assessment.json").write_text(json.dumps(self.config))
        self.path = self.root / "docs/report/report_20261020.md"
        self.body = "# 한글 보고서\n\n| 대상 | 결과 |\n| --- | --- |\n| example.test | 미점검 |\n\n끝".encode()
        self.path.write_bytes(self.body)
        self.sent = []
        self.requests = []
        mocked = patch.object(mailer, "urlopen", self.fake_http)
        mocked.start()
        self.addCleanup(mocked.stop)

    def fake_gws(self, command, **kwargs):
        if command[1:3] == ["auth", "status"]:
            return SimpleNamespace(returncode=0, stdout=json.dumps({
                "token_valid": True, "user": "moneymashi@gmail.com"}))
        self.assertEqual(command[1:], ["auth", "export", "--unmasked"])
        return SimpleNamespace(returncode=0, stdout=json.dumps({
            "client_id": "test-client", "client_secret": "test-secret",
            "refresh_token": "test-refresh"}))

    def fake_http(self, request, timeout):
        self.requests.append(request)
        if request.full_url == "https://oauth2.googleapis.com/token":
            self.assertEqual(parse_qs(request.data.decode())["grant_type"], ["refresh_token"])
            return io.BytesIO(b'{"access_token":"test-access"}')
        self.assertEqual(request.full_url,
                         "https://gmail.googleapis.com/upload/gmail/v1/users/me/messages/send?uploadType=media")
        self.assertEqual(request.get_header("Authorization"), "Bearer test-access")
        self.sent.append(request.data)
        return io.BytesIO(b'{"id":"test-message-id"}')

    def test_exact_body_recipient_subject_and_private_payload(self):
        receipt, code = mailer.deliver_report(self.root, self.path, run=self.fake_gws)
        message = BytesParser(policy=policy.default).parsebytes(self.sent[0])
        self.assertEqual(message.get_payload(decode=True), self.body)
        self.assertEqual(message["To"], "moneymashi@gmail.com")
        self.assertEqual(message["Subject"], "[KBL-Artex] 취약점 매일배치 결과보고서")
        self.assertEqual(receipt["message_id"], "test-message-id")
        self.assertEqual(code, 0)
        self.assertEqual(self.path.read_bytes(), self.body)
        self.assertEqual(list((self.root / ".local-state/mail").glob("*.eml")), [])

    def test_same_successful_content_is_not_resent(self):
        mailer.deliver_report(self.root, self.path, run=self.fake_gws)
        receipt, code = mailer.deliver_report(self.root, self.path, run=self.fake_gws)
        self.assertEqual((receipt["status"], code), ("already_sent", 0))
        self.assertEqual(len(self.sent), 1)

    def test_gmail_upload_declares_rfc822_media_type(self):
        receipt, code = mailer.deliver_report(self.root, self.path, run=self.fake_gws)
        self.assertEqual(self.requests[-1].get_header("Content-type"), "message/rfc822")
        self.assertEqual((receipt["status"], code), ("sent", 0))

    def test_api_rejection_is_distinct_from_uncertain_server_failure(self):
        for http_code, expected_status in [(400, "failed"), (503, "unknown")]:
            with self.subTest(http_code=http_code):
                self.path.write_bytes(self.body + str(http_code).encode())
                def rejected(request, timeout):
                    if request.full_url == "https://oauth2.googleapis.com/token":
                        return self.fake_http(request, timeout)
                    raise HTTPError(request.full_url, http_code,
                                    "Potentially sensitive response body", {}, None)
                with patch.object(mailer, "urlopen", rejected):
                    receipt, code = mailer.deliver_report(self.root, self.path, run=self.fake_gws)
                self.assertEqual(receipt["status"], expected_status)
                self.assertEqual(receipt["http_status"], http_code)
                self.assertNotIn("Potentially sensitive", json.dumps(receipt))
                self.assertNotEqual(code, 0)

    def test_changed_report_can_be_sent_after_previous_success(self):
        mailer.deliver_report(self.root, self.path, run=self.fake_gws)
        self.path.write_bytes(self.body + "\n추가 결과\n".encode())
        receipt, code = mailer.deliver_report(self.root, self.path, run=self.fake_gws)
        self.assertEqual((receipt["status"], code), ("sent", 0))
        self.assertEqual(len(self.sent), 2)

    def test_missing_or_wrong_account_never_sends(self):
        for account in [{"auth_method": "none"},
                        {"token_valid": True, "user": "different@example.test"}]:
            def unavailable(command, **kwargs):
                self.assertEqual(command[1:3], ["auth", "status"])
                return SimpleNamespace(returncode=0, stdout=json.dumps(account))
            receipt, code = mailer.deliver_report(self.root, self.path, run=unavailable)
            self.assertEqual((receipt["status"], code), ("pending_auth", 2))
        self.assertEqual(self.path.read_bytes(), self.body)

    def test_login_then_retry_pending_report(self):
        def unavailable(command, **kwargs):
            return SimpleNamespace(returncode=0, stdout='{"auth_method":"none"}')
        mailer.deliver_report(self.root, self.path, run=unavailable)
        receipt, code = mailer.deliver_report(self.root, self.path, run=self.fake_gws)
        self.assertEqual((receipt["status"], code), ("sent", 0))

    def test_timeout_is_not_blindly_retried(self):
        def timeout(request, timeout):
            if request.full_url == "https://oauth2.googleapis.com/token":
                return self.fake_http(request, timeout)
            raise TimeoutError("Connection timed out")
        with patch.object(mailer, "urlopen", timeout):
            receipt, code = mailer.deliver_report(self.root, self.path, run=self.fake_gws)
        self.assertEqual((receipt["status"], code), ("unknown", 3))
        receipt, code = mailer.deliver_report(self.root, self.path, run=self.fake_gws)
        self.assertEqual((receipt["status"], code), ("unknown", 3))
        self.assertEqual(len(self.sent), 0)

    def test_dry_run_does_not_mark_report_sent(self):
        receipt, code = mailer.deliver_report(self.root, self.path, True, self.fake_gws)
        self.assertEqual((receipt["status"], code), ("dry_run", 0))
        self.assertEqual(list((self.root / ".local-state/mail").glob("*.json")), [])
        self.assertEqual(self.requests, [])

    def test_expired_refresh_token_does_not_send(self):
        def expired(request, timeout):
            self.assertEqual(request.full_url, "https://oauth2.googleapis.com/token")
            raise HTTPError(request.full_url, 400, "invalid_grant", {}, None)
        with patch.object(mailer, "urlopen", expired):
            receipt, code = mailer.deliver_report(self.root, self.path, run=self.fake_gws)
        self.assertEqual((receipt["status"], code), ("pending_auth", 2))
        self.assertEqual(self.sent, [])

    def test_cannot_email_arbitrary_local_file(self):
        other = self.root / "private.md"
        other.write_text("private data")
        with self.assertRaises(ValueError):
            mailer.deliver_report(self.root, other, run=self.fake_gws)


if __name__ == "__main__":
    unittest.main()
