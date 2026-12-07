#!/usr/bin/env python3
"""Bounded, unauthenticated HTTPS metadata observations; never exploit verification."""

from datetime import datetime
import http.client
import hashlib
import ipaddress
import json
import signal
import socket
import ssl
import time
from zoneinfo import ZoneInfo


KST = ZoneInfo("Asia/Seoul")
HOSTS = (
    "www.kblife.co.kr", "m.kblife.co.kr", "omobile.kblife.co.kr",
    "id.kblife.co.kr", "sfa.kblife.co.kr", "www.kbgoldenlife.co.kr",
    "m.kbgoldenlife.co.kr", "sfa-ftr.kblife.co.kr",
)


def in_window(now):
    local = now.astimezone(KST)
    return local.hour == 7


def public_address(host):
    addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    ips = list(dict.fromkeys(item[4][0] for item in addresses))
    if not ips or any(not ipaddress.ip_address(ip).is_global for ip in ips):
        raise ValueError("non_public_dns")
    return ips[0]


class PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host, address):
        self.error_stage = "tcp"
        self.tls_context = ssl.create_default_context()
        super().__init__(host, port=443, timeout=4, context=self.tls_context)
        self.address = address

    def connect(self):
        raw = socket.create_connection((self.address, 443), timeout=self.timeout)
        try:
            self.error_stage = "tls"
            self.sock = self.tls_context.wrap_socket(raw, server_hostname=self.host)
        except Exception:
            raw.close()
            raise


def observe(host, emit, now=lambda: datetime.now(KST), *, authorized_now=False):
    if host not in HOSTS:
        raise ValueError("host_out_of_scope")
    row = {"host": host, "status": "collecting", "attempted": False,
           "method": "HEAD", "observed_at": now().isoformat()}
    emit(dict(row))
    if not authorized_now and not in_window(now()):
        return {**row, "status": "outside_window"}
    connection = None
    started = time.monotonic()
    stage = "dns"
    try:
        address = public_address(host)
        if not authorized_now and not in_window(now()):
            return {**row, "status": "outside_window"}
        connection = PinnedHTTPSConnection(host, address)
        stage = "connect"
        connection.connect()
        row["tls_valid"] = True
        row["tls_version"] = connection.sock.version()
        row["connected_address"] = address
        row["certificate_sha256"] = hashlib.sha256(connection.sock.getpeercert(binary_form=True)).hexdigest()
        certificate = connection.sock.getpeercert() or {}
        expiry = certificate.get("notAfter")
        if isinstance(expiry, str):
            row["certificate_not_after"] = datetime.fromtimestamp(
                ssl.cert_time_to_seconds(expiry), KST).isoformat()
        if not authorized_now and not in_window(now()):
            return {**row, "status": "outside_window"}
        stage = "http"
        row["attempted"] = True
        emit(dict(row))
        connection.request("HEAD", "/", headers={"User-Agent": "KBLife-Security-Metadata/1.0",
                                                   "Connection": "close"})
        response = connection.getresponse()
        # Store presence only: no raw headers, cookies, redirects or response body.
        headers = {name.lower(): value for name, value in response.getheaders()}
        return {**row, "status": "observed", "http_status": response.status,
                "tls_valid": True, "latency_ms": round((time.monotonic() - started) * 1000),
                "headers_present": {name: bool(headers.get(name)) for name in (
                    "strict-transport-security", "content-security-policy",
                    "x-content-type-options", "x-frame-options")}}
    except ssl.SSLCertVerificationError:
        row.update(status="tls_verification_failed", error_stage="tls",
                   error_category="certificate_verification", tls_valid=False)
    except ValueError:
        if stage != "dns":
            raise
        row.update(status="dns_scope_rejected", error_stage="dns")
    except (OSError, http.client.HTTPException) as error:
        if stage == "connect" and connection is not None:
            stage = connection.error_stage
        if isinstance(error, socket.gaierror):
            category = "name_not_found" if error.errno == socket.EAI_NONAME else "resolution_failed"
        elif isinstance(error, TimeoutError):
            category = "timeout"
        elif isinstance(error, ConnectionRefusedError):
            category = "refused"
        else:
            category = "protocol_or_network_error"
        row.update(status="connection_failed", error_stage=stage, error_category=category)
    finally:
        if connection is not None:
            connection.close()
    row["latency_ms"] = round((time.monotonic() - started) * 1000)
    return row


def main():
    def emit(row):
        print(json.dumps(row), flush=True)
    def deadline_reached(_signum, _frame):
        raise SystemExit(124)
    signal.signal(signal.SIGALRM, deadline_reached)
    now = datetime.now(KST)
    remaining = (now.replace(hour=8, minute=0, second=0, microsecond=0) - now).total_seconds()
    signal.setitimer(signal.ITIMER_REAL, min(45, remaining) if in_window(now) else 45)
    try:
        for host in HOSTS:
            row = observe(host, emit)
            emit(row)
            if row.get("http_status") in {429, 503}:
                break
            if in_window(datetime.now(KST)):
                time.sleep(1)  # Single concurrency; at most eight HEAD requests, no retry.
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)


if __name__ == "__main__":
    main()
