"""Serve saved monitoring results on the local loopback interface."""
from datetime import date, datetime
from email.utils import parsedate_to_datetime
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo

REPORTS = Path(__file__).resolve().parents[1] / "docs" / "report"
SNAPSHOT = REPORTS.parents[1] / ".local-state" / "monitoring" / "sites.json"
KST = ZoneInfo("Asia/Seoul")
STATUS = {"observed": "응답 확인", "connection_failed": "연결 실패",
          "outside_window": "점검 시간 외"}


def latest_evidence():
    try:
        snapshot = json.loads(SNAPSHOT.read_bytes())
        checked = datetime.fromisoformat(snapshot["generated_at"]).astimezone(KST)
        if snapshot["sites"] and all(isinstance(row, dict) and "host" in row for row in snapshot["sites"]):
            return {"date": checked.date().isoformat(), "observations": snapshot["sites"]}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    for path in sorted(REPORTS.glob("evidence_*.json"), reverse=True):
        if path.is_symlink():
            continue
        try:
            data = json.loads(path.read_bytes())
            date.fromisoformat(data["date"])
            if isinstance(data["observations"], list) and all(
                isinstance(row, dict) for row in data["observations"]
            ):
                return data
        except (OSError, ValueError, TypeError, KeyError):
            continue
    return None


def kst_time(value):
    if not value:
        return "—"
    try:
        try:
            stamp = datetime.fromisoformat(value)
        except ValueError:
            stamp = parsedate_to_datetime(value)
        if stamp.tzinfo is None:
            return "—"
        return stamp.astimezone(KST).strftime("%Y-%m-%d %H:%M:%S")
    except (ValueError, TypeError, OverflowError):
        return "—"


def site_row(row):
    state = STATUS.get(row.get("status"), row.get("status", "미점검"))
    if row.get("error_stage"):
        stage = row["error_stage"].upper()
        reason = {"timeout": "시간 초과", "name_not_found": "이름 조회 실패",
                  "resolution_failed": "조회 오류", "refused": "연결 거부"}.get(row.get("error_category"), "")
        state = " · ".join(x for x in (state, stage, reason) if x)
    tls = row.get("tls_verified", row.get("tls_valid"))
    tls_label = "미확인"
    if tls is True:
        tls_label = row.get("tls_version") or "검증 성공"
    elif tls is False:
        tls_label = "검증 실패"
    headers = row.get("headers_present")
    header_label = "미관찰"
    if isinstance(headers, dict):
        header_label = ", ".join(name for key, name in (
            ("strict-transport-security", "HSTS"), ("content-security-policy", "CSP"),
            ("x-frame-options", "XFO"), ("x-content-type-options", "XCTO")
        ) if headers.get(key)) or "4개 모두 없음"
    values = (row.get("name", row["host"]), row["host"], state, row.get("http_status", "—"),
              tls_label, kst_time(row.get("certificate_not_after")),
              f"{row['latency_ms']} ms" if "latency_ms" in row else "—",
              header_label, kst_time(row.get("observed_at")))
    return "<tr>" + "".join(f"<td>{escape(str(v))}</td>" for v in values) + "</tr>"


def dashboard(data):
    checked = data["date"]
    rows = data["observations"]
    received = sum(row.get("status") == "observed" for row in rows)
    body = "".join(site_row(row) for row in rows)
    report = "report_" + date.fromisoformat(checked).strftime("%Y%m%d") + ".md"
    link = f'<p><a href="/{report}">일일 보고서 열기 ↗</a></p>' if (REPORTS / report).is_file() else ""
    return f"""<!doctype html><html lang="ko"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>KB라이프 모니터링</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#f4f6f8;color:#162c41;font:16px/1.6 Inter,system-ui,sans-serif}}
main{{max-width:1480px;margin:auto;padding:clamp(18px,5vw,48px)}}h1{{font-size:clamp(26px,5vw,42px);margin:0}}
section{{overflow-x:auto;background:white;padding:clamp(12px,3vw,24px);border-radius:12px;margin-top:24px}}table{{min-width:1000px}}
h2{{font-size:20px;margin:0}}table{{width:100%;border-collapse:collapse}}th,td{{text-align:left;padding:9px 4px;border-bottom:1px solid #dde4ea;overflow-wrap:anywhere}}
th{{color:#4e6274}}a{{color:#075888}}</style><main><h1>KB라이프 모니터링</h1>
<p>최근 저장된 점검일 <strong>{escape(checked)}</strong></p><section><h2>대상별 관찰 결과</h2>
<p>{len(rows)}개 대상 중 {received}개에서 HTTP 응답을 확인했습니다.</p>
<table><thead><tr><th>사이트</th><th>호스트</th><th>관찰 상태</th><th>HTTP</th><th>TLS</th>
<th>인증서 만료 KST</th><th>소요 시간</th><th>관찰된 보안 헤더</th><th>점검 시각 KST</th></tr></thead>
<tbody>{body}</tbody></table>{link}</section></main></html>"""


class DashboardHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path in {"/", "/dashboard"}:
            data = latest_evidence()
            if data is None:
                self.send_error(503, "No saved monitoring results")
                return
            payload = dashboard(data).encode()
            media = "text/html"
        elif re.fullmatch(r"/report_[0-9]{8}\.md", self.path):
            path = REPORTS / self.path[1:]
            if path.is_symlink() or not path.is_file():
                self.send_error(404)
                return
            payload = path.read_bytes()
            media = "text/plain"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", media + "; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(payload)


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 8790), DashboardHandler).serve_forever()
