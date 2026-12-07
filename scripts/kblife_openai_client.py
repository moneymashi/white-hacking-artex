"""Fixed OpenAI transport; caller must explicitly authorize external evidence."""

import http.client
import json
import os
from pathlib import Path
import stat

MODEL = "gpt-6-astra"
KEY_PATH = Path(__file__).resolve().parents[1] / ".local-state/openai-api-key"


class OpenAIError(ValueError):
    """Sanitized category only, never a provider error body or credential."""


def read_key(path=KEY_PATH):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "r") as credential:
        info = os.fstat(credential.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077 or info.st_uid != os.getuid():
            raise OpenAIError("credential_permissions")
        key = credential.read(4097).strip()
    if not key.startswith("sk-") or len(key) > 4096 or any(c.isspace() for c in key):
        raise OpenAIError("invalid_credential_file")
    return key


def complete(messages, response_format, *, external_evidence_approved=False):
    if external_evidence_approved is not True:
        raise OpenAIError("external_evidence_not_approved")
    try:
        key = read_key()
    except (OSError, ValueError):
        raise OpenAIError("credential_unavailable") from None
    # Fixed verified TLS endpoint; no environment proxy or redirect following.
    connection = http.client.HTTPSConnection("api.openai.com", 443, timeout=25)
    try:
        body = {"model": MODEL, "messages": messages, "reasoning_effort": "medium",
                "max_completion_tokens": 4096, "store": False,
                "response_format": response_format}
        connection.request("POST", "/v1/chat/completions", body=json.dumps(body).encode(),
                           headers={"Authorization": "Bearer " + key,
                                    "Content-Type": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            category = {401: "authentication_failed", 403: "permission_denied",
                        429: "quota_or_rate_limit"}.get(response.status, "service_http_error")
            raise OpenAIError(category)
        raw = response.read(65537)
        if len(raw) > 65536:
            raise OpenAIError("response_too_large")
        return json.loads(raw)
    except (OSError, http.client.HTTPException):
        raise OpenAIError("connection_failed") from None
    finally:
        connection.close()
