#!/usr/bin/env python3
"""Generate the daily evidence/advisory report and optionally email it unchanged."""

import argparse
from datetime import datetime, time
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kblife_security_advisor import build_advisory


KST = ZoneInfo("Asia/Seoul")
REQUIREMENTS = {
    "request_limits_configured": "요청량 상한",
    "test_accounts_and_fixtures_configured": "테스트 계정·합성 데이터",
    "regression_checks_validated": "검사 코드 및 정상 대조 검증",
    "network_scope_enforcement_configured": "네트워크 범위 제한",
    "scheduler_runner_implemented": "실제 취약점 점검 실행기",
}


def describe_attempt(config, now, record_setup):
    schedule = config["schedule"]
    reporting = config["reporting"]
    if (schedule["timezone"] != "Asia/Seoul"
            or reporting["directory"] != "docs/report"
            or reporting["filename_pattern"] != "report_%Y%m%d.md"
            or reporting["date_timezone"] != "Asia/Seoul"):
        raise ValueError("Unsupported report or schedule configuration")
    start = time.fromisoformat(schedule["start_local"])
    end = time.fromisoformat(schedule["end_local"])
    if start >= end:
        raise ValueError("Expected a same-day execution window")
    if record_setup:
        status = "설정 확인 — 실점검 미실행"
    elif not reporting["scheduler"]["enabled"]:
        status = "건너뜀 — 사전점검 예약 비활성"
    elif not start <= now.time() < end:
        status = "건너뜀 — 실행 시간대 밖"
    else:
        status = "보류 — 실제 취약점 점검 실행기 미연결"
    lines = [
        f"- 상태: **{status}**",
        "- 실제 대상 접속 / 취약점 검사 시도: 0건",
        "- 판정: **미점검**. 취약점 유무 또는 조치 완료를 판단할 수 없음.",
        f"- 확정 시간: 매일 {schedule['start_local']}~{schedule['end_local']} (Asia/Seoul)",
        "- 점검 방식: 로컬 설정의 준비 상태만 기록. ARTEX 작업 생성 및 대상 서버 접속 없음.",
        "",
        "### 대상별 결과",
        "",
        "| 대상 | 결과 |",
        "| --- | --- |",
    ]
    lines.extend(f"| `{host}` | 미점검 |" for host in config["scope"]["selected_hosts"])
    lines.extend(["", "### 준비 상태 (설정 파일 기준)", ""])
    requirements = config["execution_requirements"]
    for key, label in REQUIREMENTS.items():
        state = "구성됨으로 기록" if requirements.get(key) is True else "미구성"
        lines.append(f"- {label}: {state}")
    lines.extend([
        "",
        "이 프로그램은 사전점검 보고서 전용이다. 준비 상태 값을 바꾸어도 실제 검사는 실행하지 않는다.",
        "후속 단계에서 계정·데이터와 검증된 검사 실행기를 연결해야 한다.",
    ])
    return "\n".join(lines)


def write_daily_report(root, now=None, record_setup=False):
    now = datetime.now(KST) if now is None else now.astimezone(KST)
    report_dir = root / "docs/report"
    report_dir.mkdir(parents=True, exist_ok=True)
    path = report_dir / f"report_{now:%Y%m%d}.md"
    with (report_dir / ".daily-report.lock").open("a", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return None, 0  # Another writer owns this attempt; skip the overlap.
        exit_code = 0
        try:
            config = json.loads((root / "config/kblife-assessment.json").read_text())
            body = describe_attempt(config, now, record_setup)
        except (OSError, ValueError, KeyError, TypeError):
            body = ("- 상태: **실패 — 설정 파일 읽기 또는 검증 실패**\n"
                    "- 실제 대상 접속 / 취약점 검사 시도: 0건\n"
                    "- 판정: **미점검**\n"
                    "- 후속 조치: config/kblife-assessment.json의 형식과 필수 설정을 확인한다.")
            exit_code = 1
        else:
            if (config.get("security_advisor", {}).get("enabled") is True
                    and config["reporting"]["scheduler"]["enabled"] and not record_setup):
                try:
                    body = build_advisory(root, config, now)
                except (OSError, ValueError, KeyError, TypeError):
                    body = ("- 상태: **실패 — 보안 분석 또는 근거 저장 실패**\n"
                            "- 실제 대상 접속 / 공개 요청 횟수: **확인 불가**. 일부 관찰이 실행되었을 수 있음.\n"
                            "- 취약점 판정: **미확정**. 실패를 미실행 또는 수정 완료로 해석하지 않는다.\n"
                            "- 후속 조치: 설정·서비스 로그와 docs/report/evidence_*.json을 확인한다.")
                    exit_code = 1
        empty = not path.exists() or path.stat().st_size == 0
        with path.open("a", encoding="utf-8") as report:
            if empty:
                report.write(f"# KB라이프 일일 점검 기록 — {now:%Y-%m-%d}\n\n")
            else:
                report.write("\n---\n\n")
            report.write(f"## {now:%Y-%m-%d %H:%M:%S} KST\n\n{body}\n")
        return path, exit_code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record-setup", action="store_true",
                        help="Record a setup check, explicitly without a vulnerability test")
    parser.add_argument("--email", action="store_true",
                        help="Email the completed report using the configured Gmail account")
    args = parser.parse_args()
    os.umask(0o077)
    path, exit_code = write_daily_report(
        Path(__file__).resolve().parents[1], record_setup=args.record_setup)
    print(path if path else "Skipped: another report writer is active")
    if path and args.email and not args.record_setup:
        mail = subprocess.run([
            sys.executable, str(Path(__file__).with_name("kblife_report_mail.py")), str(path)
        ], check=False)
        return exit_code or mail.returncode
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
