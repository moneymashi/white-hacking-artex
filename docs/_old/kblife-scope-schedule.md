# KB라이프 점검 범위·시간대 설정

상태: **외부 8개, 매일 07:00~08:00 한국시간, 일자별 보고서 경로 확정**. ARTEX 템플릿 ID `1`에 저장하고 API 재조회로 검증했다. 매일 07시 사전점검 보고서 예약은 활성화했다. 실제 취약점 검사는 테스트 계정·데이터와 검사 실행기 연결 전까지 비활성 상태다.

[설정 명세](../config/kblife-assessment.json), [ARTEX 템플릿 요청값](../config/kblife-task-template.json), [검증 기록](kblife-scope-schedule-verification.json).

## 확정 대상

[기존 보고서](kblife-report.md)의 중복 호스트를 합치면 외부 8개, 개발망 2개다. 모바일 웹과 AOS/iOS가 같은 호스트를 쓰더라도 채널별 검증 기록은 구분한다.

| 구분 | 호스트 | 보고서 항목 |
| --- | --- | --- |
| 외부 | `www.kblife.co.kr` | W-1, W-2 |
| 외부 | `m.kblife.co.kr` | W-3, W-4, W-5, M-1, M-2, M-3 |
| 외부 | `omobile.kblife.co.kr` | W-6, W-7 |
| 외부 | `id.kblife.co.kr` | W-8 |
| 외부 | `www.sfa.kblife.co.kr` | W-9, W-10 |
| 외부 | `www.kbgoldenlife.co.kr` | 기존 발견 없음; 기준선 후보 |
| 외부 | `m.kbgoldenlife.co.kr` | W-11 |
| 외부 | `sfa-ftr.kblife.co.kr` | M-4, M-5, M-6, M-7, M-8 |
| 제외: 개발망 | `tadmin.kblife.co.kr` | W-12, W-13, W-14, W-15 |
| 제외: 개발망 | `goldenadm-dev1.kblife.co.kr` | W-16 |

외부 8개를 명세의 `selected_hosts`와 템플릿의 `exact_domain` 허용 규칙으로 등록했다. 개발망 2개에는 명시적인 차단 규칙을 넣었다. HTTPS 443, 정확히 일치하는 호스트만 사용하도록 정했으며 서브도메인 전체 허용과 자동 대상 확대는 포함하지 않는다. HTTPS·포트·네트워크 범위의 실제 강제는 후속 검사 실행기에서 검증한다.

검사 종류의 초기값은 읽기 중심 회귀 점검이다. 호스트 등록이 인증 우회·계정/상담/게시물 변경 또는 모든 URL의 탐색 실행을 의미하지 않는다. 보고서 내 경로·테스트 계정·객체·메서드·요청량은 후속 점검 시나리오에서 구체화한다.

## 시간대

시각 기준은 `Asia/Seoul`이며 매일 **07:00 이상 08:00 미만**, 최대 3,600초다. 지연 시작 시에도 종료 시각은 08:00이며 최대 한 시간을 추가로 부여하지 않는다.

사전점검 보고서 실행기는 파일 잠금으로 중복 동시 실행을 건너뛰고 07:00~08:00 밖에서는 시간대 이탈을 기록한다. 예약에는 `Persistent=false`를 적용하여 서버 중단 중 놓친 일정을 기동 직후 보충하지 않는다. 실제 검사의 08:00 중단과 요청량 제한은 후속 검사 실행기가 구현해야 할 요구사항이다.

ARTEX의 `interval_sec=86400`은 고정된 한국시간 실행과 다르고 새 트리거가 즉시 시작될 수 있어 사용하지 않았다. 대신 사용자 systemd 타이머 `kblife-daily-preflight.timer`에 `OnCalendar=*-*-* 07:00:00 Asia/Seoul`을 등록했다. 사용자 linger가 이미 활성화되어 있어 로그인 세션이 없어도 사용자 서비스가 유지되며, 실행 시점에 서버가 켜져 있어야 한다.

## 보고서

사용자의 `/docs/report/report_YYYYMMDD.md`는 **이 프로젝트 루트 아래** 경로로 적용했다.

```text
/home/kblife-ai/project/kblife-white-hacking-artex/docs/report/report_YYYYMMDD.md
```

날짜는 한국시간을 사용한다. 같은 날 추가 기록은 기존 보고서에 이어 쓰며, 실행 실패·보류·시간대 이탈도 기록한다. 실제 점검을 하지 않은 경우에는 `미점검`으로 표시한다. 계정·비밀키·토큰·원문 개인정보는 보고서에 넣지 않는다.

현재 [보고서 실행기](../scripts/kblife_daily_preflight.py)는 로컬 설정의 준비 상태를 기록한 뒤 [메일 발송 단계](kblife-email-delivery.md)를 호출한다. ARTEX나 대상 서버에 접속하지 않으며 설정의 준비 상태 값을 바꾸어도 실제 취약점 검사를 시작하지 않는다. `reporting.scheduler.enabled=true`는 이 사전점검 보고서 예약만 뜻하고, `execution_enabled=false`와 `schedule.enabled=false`는 실제 검사 실행이 아직 연결되지 않았다는 뜻이다.

메일 수신자는 `moneymashi@gmail.com`, 제목은 `[KBL-Artex] 취약점 매일배치 결과보고서`이며 본문은 보고서 원문 전체다. 서버 Gmail 로그인 전에는 자동 발송을 대기로 기록하며 보고서 파일은 계속 생성한다.

정기 실행 시 준비가 미완료이면 07시 사전점검 직후 보류 보고서를 남긴다. 향후 실제 검사를 연결하면 완료·실패·08시 중단까지의 결과를 같은 일자 보고서에 남긴다. ARTEX 보고서 API는 `GET /api/report?task=<id>`로 Markdown을 반환하지만 호스트 파일 저장은 별도 실행기가 담당해야 한다.

## 예약 운영

설치 원본은 [서비스](../config/systemd/kblife-daily-preflight.service)와 [타이머](../config/systemd/kblife-daily-preflight.timer)이며, 설치 위치는 `~/.config/systemd/user/`다.

```bash
systemctl --user list-timers kblife-daily-preflight.timer
systemctl --user status kblife-daily-preflight.timer
journalctl --user -u kblife-daily-preflight.service -n 30 --no-pager
```

예약 중지는 `systemctl --user disable --now kblife-daily-preflight.timer`, 재개는 `systemctl --user enable --now kblife-daily-preflight.timer`다. 명세의 `reporting.scheduler.enabled`도 실제 상태와 함께 갱신한다. 이 명령은 ARTEX 서비스 자체를 중지하지 않는다.

## 적용 결과와 남은 연결

현재 로컬 ARTEX에는 기본 LLM과 범위 템플릿 1개가 저장되어 있다. 실제 대상 작업은 생성하지 않았다.

1. 대상·시간·출력 경로를 저장하고 템플릿의 허용 8개/차단 2개 규칙을 재조회로 검증했다.
2. 보고서 실행기 테스트 6개, systemd 단위 검증, 서비스 실제 실행 및 보고서 생성을 확인했다.
3. 실제 취약점 점검은 테스트 계정/데이터·검사 코드·요청량 및 네트워크 범위 강제 검증 이후 연결한다. 이 단계에서 실제 검사를 08시에 종료하는 동작도 검증한다.

템플릿 저장은 작업을 시작하지 않는다. ARTEX의 자산 allow/block 규칙은 자산 등록과 의도/앵커 검사에 사용되며, 모든 Bash/브라우저 네트워크 요청을 통제하는 방화벽은 아니다. 실제 시간·네트워크 제한까지 검증되기 전에는 자동 실행이 준비되었다고 표시하지 않는다.
