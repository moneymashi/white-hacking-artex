#!/usr/bin/env python3
"""Evidence-only advisor. No model tools, target execution, or ARTEX task creation."""

from datetime import datetime, timedelta
import hashlib
import http.client
import json
from pathlib import Path
import subprocess
import sys

from kblife_public_probe import HOSTS, KST, in_window
from kblife_openai_client import MODEL as OPENAI_MODEL, OpenAIError, complete as openai_complete


LOCAL_MODEL = "http://100.119.60.112:8002/v1"
AI_PROFILES = {"qwen": (LOCAL_MODEL, "qwen38-27b"),
               "openai": ("https://api.openai.com/v1", OPENAI_MODEL)}
REASONS = {
    "authentication_boundary": "인증 결과와 서버 업무 권한의 연결 검증",
    "authorization_boundary": "고정 A/B 객체의 소유권·역할 검증",
    "data_minimization": "서버 응답의 중요정보 최소화",
    "deployment_hygiene": "현재 배포물·오류 처리 검토",
    "test_prerequisites": "테스트 계정·합성 데이터·정상 대조 준비",
}
STATUS = {
    "observed": "공개 메타데이터 관찰", "collecting": "수집 중단·미확정",
    "outside_window": "실행 시간대 밖·미점검", "disabled": "공개 관찰 비활성·미점검",
    "setup_only": "설정 확인·미점검", "not_run": "미실행(앞선 중단 또는 시간 상한)",
    "connection_failed": "연결 실패·미확정", "tls_verification_failed": "TLS 검증 실패·원인 확인 필요",
    "dns_scope_rejected": "비공개 주소 또는 DNS 범위 위반·차단",
    "collector_failed": "수집기 실패·미확정",
}


def load_cases(root):
    catalog = json.loads((root / "config/kblife-security-cases.json").read_text())
    cases = catalog["cases"]
    expected = {f"W-{i}" for i in range(1, 17)} | {f"M-{i}" for i in range(1, 9)}
    if catalog.get("historical_only") is not True or {c["id"] for c in cases} != expected or len(cases) != 24:
        raise ValueError("invalid_historical_catalog")
    for case in cases:
        for field in ("hosts", "priority", "title", "remediation", "acceptance", "prerequisites", "owner_role", "scope"):
            if not case.get(field):
                raise ValueError("missing_case_field")
    return cases


def validate_config(config):
    settings = config["security_advisor"]
    scope = config["scope"]
    limits = {"max_requests": 8, "concurrency": 1, "minimum_interval_seconds": 1,
              "collector_timeout_seconds": 45, "profile": "public_https_head_only"}
    if (any(settings.get(key) != value for key, value in limits.items())
            or settings["ai"]["timeout_seconds"] != 35
            or settings["ai"]["mode"] != "evidence_only_no_tools"
            or scope["selected_hosts"] != list(HOSTS) or scope["protocols"] != ["https"]
            or scope["ports"] != [443] or scope["include_subdomains"]
            or scope["allow_host_discovery"] or scope["follow_out_of_scope_redirects"]
            or config["schedule"]["start_local"] != "07:00"
            or config["schedule"]["end_local"] != "08:00"
            or (settings["ai"]["base_url"], settings["ai"]["model"])
            != AI_PROFILES.get(settings["ai"]["provider"])):
        raise ValueError("unsupported_scope_or_model")
    return settings


def collect_public(settings, now, record_setup=False, run=subprocess.run):
    reason = ("setup_only" if record_setup else "outside_window" if not in_window(now)
              else "disabled" if not settings["public_metadata_enabled"] else None)
    if reason:
        return [{"host": h, "status": reason, "attempted": False} for h in HOSTS]
    # Separate process bounds DNS, TLS, slow headers, sleeps and all socket operations.
    seconds_left = (now.replace(hour=8, minute=0, second=0, microsecond=0) - now).total_seconds()
    try:
        result = run([sys.executable, str(Path(__file__).with_name("kblife_public_probe.py"))],
                     capture_output=True, text=True, timeout=min(45, seconds_left), check=False)
        raw = result.stdout
        default = "not_run" if result.returncode == 0 else "collector_failed"
    except subprocess.TimeoutExpired as error:
        raw = error.stdout or ""
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8", errors="replace")
        default = "not_run"
    except OSError:
        raw, default = "", "collector_failed"
    rows = {h: {"host": h, "status": default, "attempted": False} for h in HOSTS}
    for line in raw.splitlines():
        try:
            row = json.loads(line)
            if row["host"] in rows and row["status"] in STATUS:
                rows[row["host"]] = row
        except (ValueError, KeyError, TypeError):
            continue  # A killed child may leave its final JSON line incomplete.
    return list(rows.values())


def local_json(method, host, port, path, payload=None):
    conn = http.client.HTTPConnection(host, port, timeout=25 if payload else 3)
    try:
        data = None if payload is None else json.dumps(payload).encode()
        conn.request(method, path, body=data, headers={"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError("local_service_http_error")
        raw = response.read(65537)
        if len(raw) > 65536:
            raise ValueError("local_response_too_large")
        return json.loads(raw)
    finally:
        conn.close()


def recommendation_format(case_ids):
    return {"type": "json_schema", "json_schema": {
        "name": "security_review_priorities", "strict": True, "schema": {
            "type": "object", "additionalProperties": False, "required": ["recommendations"],
            "properties": {"recommendations": {"type": "array", "minItems": 3, "maxItems": 5,
                "items": {"type": "object", "additionalProperties": False,
                          "required": ["case_id", "reason"], "properties": {
                              "case_id": {"type": "string", "enum": case_ids},
                              "reason": {"type": "string", "enum": list(REASONS)}}}}}}}}


def analyze(payload):
    provider = payload["ai_provider"]
    if provider not in AI_PROFILES:
        raise ValueError("unsupported_provider")
    result = {"artex": "unavailable", "ai": "disabled", "recommendations": [],
              "provider": provider, "model": AI_PROFILES[provider][1]}
    try:
        health = local_json("GET", "127.0.0.1", 8787, "/api/health")
        if health.get("ok") is True and health.get("service") == "artex":
            result["artex"] = "healthy"
    except (OSError, ValueError, AttributeError, http.client.HTTPException):
        pass  # Explicit unavailable status is retained; advisory still runs.
    if not payload["ai_enabled"]:
        return result
    prompt = (
        "You are a defensive security advisor. Historical cases are NOT current verified findings. "
        "You have no tools. Choose 3 to 5 external case IDs for next validation work. "
        "Return ONLY JSON: {\"recommendations\":[{\"case_id\":\"M-1\","
        "\"reason\":\"authentication_boundary\"}]}. "
        "reason must be one of: " + ", ".join(REASONS) + ". "
        "Do not invent IDs, findings or completion claims. Prioritize historical impact and missing evidence."
    )
    try:
        allowed = {c["id"] for c in payload["evidence"]["cases"]}
        messages = [{"role": "system", "content": prompt},
                    {"role": "user", "content": json.dumps(payload["evidence"], ensure_ascii=False)}]
        if provider == "openai":
            response = openai_complete(messages, recommendation_format(sorted(allowed)),
                                       external_evidence_approved=payload.get("external_evidence_approved", False))
        else:
            response = local_json("POST", "100.119.60.112", 8002, "/v1/chat/completions", {
                "model": "qwen38-27b", "temperature": 0, "max_tokens": 1200, "messages": messages})
        content = response["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        items = parsed["recommendations"]
        if not isinstance(items, list) or not 3 <= len(items) <= 5:
            raise ValueError("invalid_recommendations")
        if len({i["case_id"] for i in items}) != len(items):
            raise ValueError("duplicate_recommendations")
        for item in items:
            if set(item) != {"case_id", "reason"} or item["case_id"] not in allowed or item["reason"] not in REASONS:
                raise ValueError("invalid_recommendation")
        result.update(ai="ok", recommendations=items)
    except OpenAIError as error:
        result["ai"] = str(error)  # Sanitized category; provider error bodies are never echoed.
    except (OSError, ValueError, KeyError, IndexError, TypeError, http.client.HTTPException):
        result["ai"] = "failed_or_invalid_response"
    return result


def request_analysis(settings, cases, observations, run=subprocess.run):
    # Only curated historical summaries and normalized observations leave this process.
    payload = {"ai_enabled": settings["ai"]["enabled"], "ai_provider": settings["ai"]["provider"],
               "external_evidence_approved": settings["ai"].get("external_evidence_approved", False), "evidence": {
        "historical_only": True, "current_vulnerabilities": "not_verified",
        "cases": [{key: c[key] for key in ("id", "priority", "title", "prerequisites")}
                  for c in cases if c["scope"] == "external"],
        "observations": [{key: r[key] for key in ("host", "status", "http_status", "headers_present") if key in r}
                         for r in observations],
    }}
    try:
        proc = run([sys.executable, str(Path(__file__)), "--analyze"], input=json.dumps(payload),
                   capture_output=True, text=True, timeout=35, check=False)
        if proc.returncode != 0:
            raise ValueError("analysis_process_failed")
        return json.loads(proc.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return {"artex": "unknown", "ai": "timeout_or_process_failed", "recommendations": [],
                "provider": settings["ai"]["provider"], "model": settings["ai"]["model"]}


def compare_previous(root, now, rows):
    path = root / "docs/report" / f"evidence_{now - timedelta(days=1):%Y%m%d}.json"
    try:
        previous = json.loads(path.read_text())
        if previous.get("date") != f"{now - timedelta(days=1):%Y-%m-%d}":
            raise ValueError("stale_baseline")
        old = {r["host"]: r for r in previous["observations"]}
    except (OSError, ValueError, KeyError, TypeError):
        return ["전일 관찰 근거 없음 — 신규 기준선이며 취약점 신규 발견을 의미하지 않음."]
    changes = []
    for row in rows:
        before = old.get(row["host"], {})
        if before.get("status") != "observed" or row["status"] != "observed":
            changes.append(f"{row['host']}: 전일/당일 관찰 불완전 — 변화 판정 불가")
        elif any(before.get(key) != row.get(key) for key in ("http_status", "headers_present")):
            changes.append(f"{row['host']}: HTTP 상태 또는 헤더 존재 여부 변경 — 배포/WAF 설정 확인")
    return changes or ["관찰 가능한 HTTP 상태·헤더 존재 여부 변화 없음. 취약점 수정 여부는 별도 검증 필요."]


def render(cases, rows, analysis, changes, evidence_ref):
    observed = sum(r["status"] == "observed" for r in rows)
    attempted = sum(r.get("attempted") is True for r in rows)
    lines = [
        "- 상태: **보안 분석·조치 제안 보고서 생성**",
        f"- 공개 HTTPS HEAD 요청 시도: {attempted}건 / 응답 관찰: {observed}/8개 대상",
        "- 인증·인가·취약점 재현 검사 시도: 0건. 현재 취약점 유무·조치 완료는 **미검증**.",
        "- 근거: 과거 보고서 24개 고유 항목(웹 16 + 모바일 8), 현재 공개 관찰, 로컬 서비스 상태.",
        "- 일정: 매일 07:00 KST 생성 시작 후 발송. 공개 관찰 허용 시간 07:00~08:00 KST.",
        f"- 실행 근거: `{evidence_ref}` (원문 응답·쿠키·개인정보 미저장)",
        "", "### 대상별 현재 관찰", "", "| 대상 | 관찰 결과 | HTTP |", "| --- | --- | --- |",
    ]
    lines += [f"| `{r['host']}` | {STATUS[r['status']]} | {r.get('http_status', '—')} |" for r in rows]
    lines += ["", "### 전일 대비", ""] + [f"- {change}" for change in changes]
    lines += ["", "### 공개 관찰에서 확인할 보완 과제", ""]
    hints = []
    for row in rows:
        if row["status"] == "observed" and 200 <= row["http_status"] < 300:
            missing = [k for k, present in row["headers_present"].items() if not present]
            if missing:
                hints.append(f"`{row['host']}`: HEAD 응답에서 {', '.join(missing)} 미관찰. 실제 GET·적용 경로·대체 정책을 검토한다. 헤더 부재만으로 취약점 확정 불가.")
    lines += [f"- {hint}" for hint in hints] or ["- 해석 가능한 추가 헤더 과제 없음. 미점검·차단·리디렉션은 안전 판정의 근거가 아니다."]
    lines += ["", "### 우선 조치 및 재검증 계획", "",
              "과거 발견에 대한 검토 과제다. 담당은 제안 역할이며 현재 미조치/조치 완료를 단정하지 않는다.", "",
              "| 우선 | 항목 | 대상 | 보완책 | 담당 역할 |", "| --- | --- | --- | --- | --- |"]
    external = [c for c in cases if c["scope"] == "external"]
    for case in sorted(external, key=lambda c: c["priority"]):
        lines.append(f"| {case['priority']} | {case['id']} {case['title']} | {', '.join(case['hosts'])} | {case['remediation']} | {case['owner_role']} |")
    lines += ["", "### AI agent 협업 결과", "",
              f"- ARTEX API 상태: `{analysis['artex']}`. 작업 생성·자율 도구 실행은 연결하지 않음.",
              f"- AI 분석: `{analysis.get('provider', 'unknown')}` / `{analysis.get('model', 'unknown')}` — `{analysis['ai']}`.",
              "- 역할: 수집기는 고정 관찰, AI는 후속 검증 순서 추천, 담당자는 합성 계정·fixture 및 변경 검토, 검증기는 정상/음성 대조로 판정."]
    if analysis["ai"] == "ok":
        for item in analysis["recommendations"]:
            lines.append(f"- AI 검토 추천 {item['case_id']}: {REASONS[item['reason']]} (미검증 제안)")
    else:
        lines.append("- AI 분석 미완료: 위 조치표는 원문 기반 규칙형 제안이다. AI가 검토했다고 간주하지 않는다.")
    lines += ["", "### 자동화 범위와 다음 준비 작업", "",
              "- 구현됨: 8개 공개 호스트 HEAD /, 요청 최대 8회·동시성 1·재시도/리디렉션 없음·요청 사이 1초, 전체 수집 45초 상한.",
              "- 구현됨: DNS 공인 주소 검증·IP 고정·TLS 인증서 검증, 429/503 시 후속 관찰 중단, 근거 저장·전일 비교·AI 추천·기존 메일 경로.",
              "- 다음 1순위: M-1/M-5/M-6의 테스트 인증 흐름과 A/B 합성 계정을 확보하고 서버측 권한 판정 기준을 확정한다.",
              "- 다음 2순위: W-7/W-10/M-4의 고정 소유 객체와 정상 대조를 준비해 객체 인가 회귀를 연결한다.",
              "- 배포 파이프라인 협업: W-11/M-7의 현재 번들·앱 산출물과 해시를 제공하면 정적 분석을 회귀화할 수 있다. 현재 HEAD 검사는 번들을 분석하지 않는다.",
              "- 내부망 W-12~W-16은 외부 8개 실행 범위에서 제외. 별도 내부 실행 환경·합성 객체·복구 절차가 필요하다.",
              "", "### 항목별 검증 완료 기준 / 필요한 입력", ""]
    for case in cases:
        lines += [f"- **{case['id']}**{' (내부망·범위 제외)' if case['scope'] == 'internal' else ''}: {case['acceptance']}",
                  f"  - 필요한 입력: {'; '.join(case['prerequisites'])}"]
    lines += ["", "출처: `docs/kblife-report.md`, `docs/kblife-artex-review.md`, `config/kblife-security-cases.json`.",
              "통제된 테스트 결과가 없으면 reproduced/fixed로 변경하지 않는다. 네트워크 실패·404·로그인 실패·WAF 차단은 수정 증거가 아니다."]
    return "\n".join(lines)


def build_advisory(root, config, now, record_setup=False):
    settings = validate_config(config)
    cases = load_cases(root)
    rows = collect_public(settings, now, record_setup)
    analysis = ({"artex": "not_checked", "ai": "setup_only", "recommendations": []}
                if record_setup else request_analysis(settings, cases, rows))
    changes = compare_previous(root, now, rows)
    evidence = {"schema_version": 1, "date": f"{now:%Y-%m-%d}", "generated_at": now.isoformat(),
                "historical_cases": 24, "vulnerability_verdict": "not_verified",
                "observations": rows, "analysis": analysis, "changes": changes,
                "catalog_sha256": hashlib.sha256((root / "config/kblife-security-cases.json").read_bytes()).hexdigest()}
    directory = root / "docs/report"
    # Keep each attempt immutable; publish a daily baseline only for real observations.
    stamp = datetime.now(KST).strftime("%Y%m%dT%H%M%S%f")
    path = directory / f"evidence_{now:%Y%m%d}_{stamp}.json"
    path.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n")
    if any(r["status"] == "observed" for r in rows):
        latest = directory / f"evidence_{now:%Y%m%d}.json"
        temporary = latest.with_suffix(".tmp")
        temporary.write_bytes(path.read_bytes())
        temporary.replace(latest)
    if not record_setup:
        from kblife_monitoring import publish_latest
        publish_latest(root)
    return render(cases, rows, analysis, changes, str(path.relative_to(root)))


if __name__ == "__main__":
    if sys.argv[1:] != ["--analyze"]:
        raise SystemExit("Use kblife_daily_preflight.py for daily reporting")
    print(json.dumps(analyze(json.load(sys.stdin)), ensure_ascii=False))
