#!/usr/bin/env python3
"""Explicitly requested, bounded public GET assessment; no login or exploit payloads."""
import argparse
from datetime import datetime
from html.parser import HTMLParser
import http.client
import json
from pathlib import Path
import re
import signal
import socket
import ssl
import time
from urllib.parse import urljoin, urlsplit

from kblife_public_probe import HOSTS, KST, PinnedHTTPSConnection, observe, public_address

MAX_BYTES = 262144
MAX_REQUESTS_PER_HOST = 3


class PageSignals(HTMLParser):
    def __init__(self):
        super().__init__()
        self.mixed_active_content = 0
        self.password_fields = 0
        self.insecure_form_actions = 0
        self.meta_csp = False
        self.meta_refresh = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ('script', 'iframe', 'link', 'object'):
            value = a.get('src') or a.get('href') or a.get('data') or ''
            if value.lower().startswith('http://'):
                self.mixed_active_content += 1
        if tag == 'input' and (a.get('type') or '').lower() == 'password':
            self.password_fields += 1
        if tag == 'form' and (a.get('action') or '').lower().startswith('http://'):
            self.insecure_form_actions += 1
        if tag == 'meta':
            equiv = (a.get('http-equiv') or '').lower()
            self.meta_csp |= equiv == 'content-security-policy'
            self.meta_refresh |= equiv == 'refresh'


def summarize_headers(pairs):
    headers = {}
    cookies = []
    for name, value in pairs:
        name = name.lower()
        if name == 'set-cookie':
            # Discard cookie names and values; record attributes only.
            attrs = {part.strip().split('=', 1)[0].lower(): part.strip().split('=', 1)[-1]
                     for part in value.split(';')[1:]}
            cookies.append({'secure': 'secure' in attrs, 'httponly': 'httponly' in attrs,
                            'samesite': attrs.get('samesite', '').lower() if attrs.get('samesite', '').lower() in ('lax','strict','none') else 'absent_or_invalid'})
        else:
            headers[name] = headers.get(name, '') + (', ' if name in headers else '') + value
    csp = headers.get('content-security-policy', '')
    hsts = headers.get('strict-transport-security', '')
    maxage = re.search(r'(?:^|;)\s*max-age\s*=\s*(\d+)', hsts, re.I)
    frame = re.search(r'(?:^|;)\s*frame-ancestors\s+([^;]+)', csp, re.I)
    return headers, {'headers_present': {name: bool(headers.get(name)) for name in (
        'strict-transport-security','content-security-policy','x-content-type-options','x-frame-options')},
        'hsts_max_age': int(maxage.group(1)) if maxage else None,
        'hsts_include_subdomains': 'includesubdomains' in hsts.lower(),
        'csp_report_only': bool(headers.get('content-security-policy-report-only')),
        'csp_frame_ancestors': bool(frame),
        'frame_ancestors_restrictive': bool(frame and '*' not in frame.group(1).split() and "http:" not in frame.group(1).split() and "https:" not in frame.group(1).split()),
        'x_frame_options_valid': headers.get('x-frame-options','').lower().strip() in ('deny','sameorigin'),
        'nosniff_valid': headers.get('x-content-type-options','').lower().strip() == 'nosniff',
        'cookie_attributes': cookies,
        'server_banner_present': bool(headers.get('server') or headers.get('x-powered-by'))}


def collect_host(host, emit):
    if host not in HOSTS:
        raise ValueError('host_out_of_scope')
    url = 'https://' + host + '/'
    seen = set()
    for index in range(MAX_REQUESTS_PER_HOST):
        parsed = urlsplit(url)
        if parsed.scheme != 'https' or parsed.hostname != host or parsed.port not in (None,443) or parsed.username or parsed.password:
            break
        if url in seen:
            break
        seen.add(url)
        row = {'host':host, 'path':parsed.path or '/', 'query_present':bool(parsed.query),
               'method':'GET', 'observed_at':datetime.now(KST).isoformat(), 'network_attempted':False,
               'http_attempted':False, 'status':'started', 'request_index':index+1}
        emit(dict(row))
        connection = None
        next_url = None
        started = time.monotonic()
        stage = 'dns'
        try:
            address = public_address(host)
            connection = PinnedHTTPSConnection(host,address)
            stage = 'tcp_or_tls'
            row['network_attempted'] = True
            emit(dict(row))
            connection.connect()
            row['tls_verified'] = True
            row['tls_version'] = connection.sock.version()
            cert = connection.sock.getpeercert() or {}
            expiry = cert.get('notAfter')
            if expiry:
                row['certificate_not_after'] = datetime.fromtimestamp(
                    ssl.cert_time_to_seconds(expiry), KST).isoformat()
            row['http_attempted'] = True
            emit(dict(row))
            stage = 'http'
            target = (parsed.path or '/') + ('?' + parsed.query if parsed.query else '')
            connection.request('GET',target,headers={'User-Agent':'KBLife-Authorized-Security-Review/1.0',
                'Accept':'text/html,application/xhtml+xml', 'Accept-Encoding':'identity','Connection':'close'})
            response = connection.getresponse()
            headers,summary = summarize_headers(response.getheaders())
            row.update(summary)
            row.update(status='observed',http_status=response.status)
            content_type = headers.get('content-type','').split(';',1)[0].strip().lower()
            row['content_type'] = content_type
            if 300 <= response.status < 400 and headers.get('location'):
                destination = urljoin(url,headers['location'])
                target_url = urlsplit(destination)
                row['redirect'] = {'scheme':target_url.scheme,'same_host':target_url.hostname==host,
                                   'query_present':bool(target_url.query)}
                if target_url.scheme=='https' and target_url.hostname==host and target_url.port in (None,443) and not target_url.username and not target_url.password:
                    next_url = destination
                    row['redirect']['followed_next'] = index+1 < MAX_REQUESTS_PER_HOST and destination not in seen
                else:
                    row['redirect']['followed_next'] = False
            if content_type in ('text/html','application/xhtml+xml'):
                stage = 'body'
                raw = response.read(MAX_BYTES+1)
                row['body_truncated'] = len(raw)>MAX_BYTES
                row['body_bytes_inspected'] = min(len(raw),MAX_BYTES)
                parser = PageSignals()
                parser.feed(raw[:MAX_BYTES].decode('utf-8',errors='replace'))
                row['page_signals'] = {key:value for key,value in vars(parser).items() if key in (
                    'mixed_active_content','password_fields','insecure_form_actions','meta_csp','meta_refresh')}
                # Only structural signals retained, no raw body or customer content.
        except ssl.SSLCertVerificationError as error:
            row.update(status='tls_verification_failed',error_stage='tls',
                       error_category='certificate_verification',tls_verified=False,verify_code=error.verify_code)
        except ValueError:
            row.update(status='scope_rejected',error_category='dns_or_url_scope')
        except (OSError,http.client.HTTPException) as error:
            if stage == 'tcp_or_tls' and connection is not None:
                stage = connection.error_stage
            category = ('name_not_found' if isinstance(error, socket.gaierror) else
                        'timeout' if isinstance(error, TimeoutError) else
                        'refused' if isinstance(error, ConnectionRefusedError) else 'protocol_or_network_error')
            # A truncated/timed-out body does not erase HTTP/TLS already observed.
            row.update(status='observed' if 'http_status' in row else 'connection_failed',
                       error_stage=stage,error_category=category)
            if 'http_status' in row:
                row['body_incomplete'] = True
        finally:
            if connection is not None:
                connection.close()
        row['latency_ms'] = round((time.monotonic() - started) * 1000)
        emit(row)
        time.sleep(1)
        if row.get('http_status') in (429,503):
            return False
        if not next_url or row['status']!='observed':
            break
        url = next_url
    return True


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--authorized-now',action='store_true',required=True,
                        help='Use only after explicit user request for immediate testing.')
    parser.add_argument('--head-only', action='store_true',
                        help='Observe only public HTTPS response metadata, once per host.')
    args = parser.parse_args()
    stamp=datetime.now(KST).strftime('%Y%m%dT%H%M%S')
    directory=Path(__file__).resolve().parents[1]/'docs/report'
    path=directory/f'live_assessment_{stamp}.jsonl'
    def deadline(_sig,_frame):
        raise SystemExit(124)
    signal.signal(signal.SIGALRM,deadline)
    signal.setitimer(signal.ITIMER_REAL,180)
    with path.open('x') as out:
        def emit(row):
            out.write(json.dumps(row,ensure_ascii=False)+'\n');out.flush()
        emit({'kind':'authorization','at':datetime.now(KST).isoformat(),
              'basis':'User explicitly requested an immediate public HTTPS check',
              'hosts':list(HOSTS),'request_limit':len(HOSTS) if args.head_only else 24,
              'body_limit_bytes':0 if args.head_only else MAX_BYTES,'deadline_seconds':180,
              'schedule_changed':False,'credentials_used':False,'mutations':False})
        print(str(path),flush=True)
        for host in HOSTS:
            if args.head_only:
                row = observe(host, emit, authorized_now=True)
                emit(row)
                time.sleep(1)
                proceed = row.get('http_status') not in (429, 503)
            else:
                proceed = collect_host(host, emit)
            if not proceed:
                emit({'kind':'stopped','reason':'429_or_503_backpressure'})
                break
        emit({'kind':'complete','at':datetime.now(KST).isoformat()})
    signal.setitimer(signal.ITIMER_REAL,0)
    from kblife_monitoring import publish_latest
    publish_latest(Path(__file__).resolve().parents[1])


if __name__=='__main__':
    main()
