import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import kblife_openai_client as client


class OpenAIClientTest(unittest.TestCase):
    def test_no_key_or_network_access_without_explicit_evidence_approval(self):
        with patch.object(client, "read_key") as key, \
                patch.object(client.http.client, "HTTPSConnection") as connection:
            for approved in (False, None, "true", 1):
                with self.assertRaisesRegex(client.OpenAIError, "external_evidence_not_approved"):
                    client.complete([], {}, external_evidence_approved=approved)
            key.assert_not_called()
            connection.assert_not_called()

    def test_key_permissions_and_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "key"
            path.write_text("sk-synthetic-test")
            path.chmod(0o600)
            self.assertEqual(client.read_key(path), "sk-synthetic-test")
            path.chmod(0o644)
            with self.assertRaises(client.OpenAIError):
                client.read_key(path)
            link = Path(directory) / "link"
            link.symlink_to(path)
            with self.assertRaises(OSError):
                client.read_key(link)

    def test_fixed_tls_endpoint_bounded_output_store_false_and_no_tools(self):
        connection = Mock()
        connection.getresponse.return_value = Mock(status=200)
        connection.getresponse.return_value.read.return_value = b'{"choices": []}'
        with patch.object(client, "read_key", return_value="sk-synthetic-test"), \
                patch.object(client.http.client, "HTTPSConnection", return_value=connection) as factory:
            result = client.complete([{"role": "user", "content": "Synthetic test"}],
                                     {"type": "json_object"}, external_evidence_approved=True)
        factory.assert_called_once_with("api.openai.com", 443, timeout=25)
        self.assertEqual(connection.request.call_args.args, ("POST", "/v1/chat/completions"))
        body = json.loads(connection.request.call_args.kwargs["body"])
        self.assertFalse(body["store"])
        self.assertEqual(body["max_completion_tokens"], 4096)
        self.assertNotIn("temperature", body)
        self.assertNotIn("top_p", body)
        self.assertEqual(body["reasoning_effort"], "medium")
        self.assertEqual(body["model"], "gpt-6-astra")
        self.assertNotIn("tools", body)
        self.assertEqual(result, {"choices": []})
        connection.close.assert_called_once()

    def test_api_errors_never_read_or_echo_provider_body(self):
        for status, category in [(401, "authentication_failed"), (403, "permission_denied"),
                                 (429, "quota_or_rate_limit"), (302, "service_http_error")]:
            connection = Mock()
            response = connection.getresponse.return_value = Mock(status=status)
            response.read.return_value = b'private echoed credentials'
            with patch.object(client, "read_key", return_value="sk-synthetic-test"), \
                    patch.object(client.http.client, "HTTPSConnection", return_value=connection):
                with self.assertRaisesRegex(client.OpenAIError, category):
                    client.complete([], {}, external_evidence_approved=True)
            response.read.assert_not_called()


if __name__ == "__main__":
    unittest.main()
