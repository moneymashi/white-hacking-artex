#!/usr/bin/env python3
"""Send the completed report unchanged, recording delivery separately from the report."""

import argparse
from datetime import datetime
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import format_datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo


KST = ZoneInfo("Asia/Seoul")


def prepare(root, report_path):
    config = json.loads((root / "config/kblife-assessment.json").read_text())
    settings = config["reporting"]["email"]
    report_path = report_path.resolve()
    if (report_path.parent != (root / "docs/report").resolve()
            or not re.fullmatch(r"report_\d{8}\.md", report_path.name)):
        raise ValueError("Expected docs/report/report_YYYYMMDD.md")
    if settings["transport"] != "gmail_api_gws_oauth" or settings["body"] != "exact_report_utf8":
        raise ValueError("Unsupported mail configuration")
    with (report_path.parent / ".daily-report.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_SH)
        data = report_path.read_bytes()
    data.decode("utf-8")  # Fail before sending if the report is not valid UTF-8.
    receipt = {
        "report": str(report_path.relative_to(root.resolve())),
        "report_sha256": hashlib.sha256(data).hexdigest(),
        "from": settings["sender"],
        "to": settings["to"],
        "subject": settings["subject"],
    }
    key = hashlib.sha256(json.dumps(receipt, sort_keys=True).encode()).hexdigest()
    message = EmailMessage(policy=SMTP)
    message["From"] = settings["sender"]
    message["To"] = settings["to"]
    message["Subject"] = settings["subject"]
    message["Date"] = format_datetime(datetime.now(KST))
    message["Message-ID"] = f"<{key}@kblife-artex.local>"
    message.set_content(data, maintype="text", subtype="plain", cte="base64")
    message.set_param("charset", "utf-8")
    return settings, key, receipt, message.as_bytes()


def save_receipt(path, receipt):
    receipt["updated_at"] = datetime.now(KST).isoformat()
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8") as out:
        json.dump(receipt, out, ensure_ascii=False, indent=2)
        out.write("\n")
        out.flush()
        os.fsync(out.fileno())
    temporary.replace(path)


def gmail_access_token(binary, run):
    # Capture gws credentials in memory only; never print or persist the export.
    exported = run([binary, "auth", "export", "--unmasked"],
                   capture_output=True, text=True, timeout=10)
    if exported.returncode != 0:
        raise ValueError("Credential export failed")
    credentials = json.loads(exported.stdout)
    fields = {key: credentials[key] for key in ("client_id", "client_secret", "refresh_token")}
    fields["grant_type"] = "refresh_token"
    request = Request("https://oauth2.googleapis.com/token",
                      data=urlencode(fields).encode(),
                      headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urlopen(request, timeout=20) as response:
        token = json.load(response)["access_token"]
    if not isinstance(token, str) or not token:
        raise ValueError("Missing access token")
    return token


def deliver_report(root, report_path, dry_run=False, run=subprocess.run):
    settings, key, receipt, raw = prepare(root, report_path)
    if not settings["enabled"]:
        return {**receipt, "status": "disabled"}, 0
    state_dir = root / ".local-state/mail"
    state_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    receipt_path = state_dir / f"{key}.json"
    with (state_dir / ".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"status": "overlap_skipped"}, 0
        if receipt_path.exists() and not dry_run:
            previous = json.loads(receipt_path.read_text())
            if previous["status"] == "sent":
                return {**previous, "status": "already_sent"}, 0
            if previous["status"] in {"submitting", "unknown"}:
                return {**previous, "status": "unknown"}, 3

        def finish(status, code, **fields):
            receipt.update(status=status, **fields)
            if not dry_run:
                save_receipt(receipt_path, receipt)
            return receipt, code

        if dry_run:
            return finish("dry_run", 0)

        binary = settings["gws_binary"]
        try:
            auth = run([binary, "auth", "status"], capture_output=True,
                       text=True, timeout=30)
            account = json.loads(auth.stdout)
            if (auth.returncode != 0 or not isinstance(account, dict)
                    or account.get("token_valid") is not True
                    or account.get("user") != settings["sender"]):
                return finish("pending_auth", 2, reason="server_gmail_login_required")
            token = gmail_access_token(binary, run)
        except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
            return finish("pending_auth", 2, reason="server_auth_check_failed")

        # gws 0.8.0 uploads use application/octet-stream, which Gmail rejects.
        # Send RFC 822 directly, keeping both tokens and report bytes out of argv.
        request = Request(
            "https://gmail.googleapis.com/upload/gmail/v1/users/me/messages/send?uploadType=media",
            data=raw, headers={"Authorization": f"Bearer {token}",
                               "Content-Type": "message/rfc822"})
        finish("submitting", 3)
        try:
            with urlopen(request, timeout=45) as result:
                response = json.load(result)
        except HTTPError as error:
            status = "failed" if error.code in {400, 401, 403, 404, 413, 415, 429} else "unknown"
            return finish(status, 2 if status == "failed" else 3,
                          reason="gmail_api_error", http_status=error.code)
        except OSError:
            return finish("unknown", 3, reason="send_connection_failed_check_sent_mail")
        except ValueError:
            return finish("unknown", 3, reason="invalid_send_response")
        if isinstance(response, dict) and response.get("id"):
            return finish("sent", 0, message_id=response["id"], transport=settings["transport"])
        return finish("unknown", 3, reason="missing_message_id")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    root = Path(__file__).resolve().parents[1]
    try:
        receipt, code = deliver_report(root, args.report, args.dry_run)
    except (OSError, ValueError, KeyError, TypeError):
        print("Mail failed: report/configuration could not be read or validated")
        return 2
    print(json.dumps(receipt, ensure_ascii=False))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
