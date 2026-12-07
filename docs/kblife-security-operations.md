# KB라이프 일일 보안 분석 운영

현재 배포 및 이관 절차: [ARTEX 운영 환경과 서버 이관](artex-deployment-migration.md). 2026-11-03 ARTEX 기본 모델은 Qwen 프로필 1로 복귀했으며, 아래 2026-10-25 기록은 당시 상태다. 일일 분석기의 OpenAI 설정은 유지한다. Python 실행은 `uv run --locked python`을 사용한다.

2026-10-25 변경: 준비 상태만 출력하던 일일 보고서를 공개 HTTPS 관찰, 과거 취약점 조치표, AI 후속 검증 추천으로 확장했다. 매일 07:00 Asia/Seoul에 생성이 시작되고 완료된 보고서를 기존 수신자에게 발송한다. 수집 최대 45초와 AI 분석 최대 35초가 필요하므로 발송은 07:00 직후이며 정확히 07:00:00 수신을 보장하지 않는다.

## 실행 흐름

`systemd timer → kblife_daily_preflight.py → 공개 HEAD 관찰 → 승인된 요약의 OpenAI 추천 → 근거 JSON/보고서 → 기존 Gmail 발송기`

- 설정: `config/kblife-assessment.json`, 조치 기준: `config/kblife-security-cases.json`.
- 매일 보고서: `docs/report/report_YYYYMMDD.md`. 같은 날 기존 기록을 보존하고 추가한다.
- 개별 실행 근거: `docs/report/evidence_YYYYMMDD_<실제 생성시각>.json`. 실제 관찰이 있는 날만 전일 비교용 `evidence_YYYYMMDD.json`을 갱신한다. 실패만 있거나 시간 밖에 재실행한 기록이 성공 관찰 기준선을 덮어쓰지 않는다.
- 기존 메일의 본문 원문 전송, 수신자, 발송 영수증, 동일 내용 중복 방지 정책을 유지한다. 발송 영수증은 `.local-state/mail`에 저장한다.

## 구현된 자동화와 판정 경계

고정된 외부 8개 호스트의 HTTPS 443 `HEAD /`만 요청한다. 실행당 최대 8회, 동시성 1, 요청 간 최소 1초, 재시도·프록시·리디렉션 없음. 전체 실행은 별도 프로세스와 타이머로 45초 이내에 제한하고 08:00에 중단한다. DNS의 모든 결과가 공인 주소일 때 하나를 고정해 연결하고 원래 호스트 이름으로 TLS 인증서를 검증한다. 429/503 관찰 시 나머지 대상은 미실행으로 남긴다.

저장하는 정보는 대상명, 시각, 결과 상태, HTTP 상태 코드, TLS 검증 성공 여부, 네 가지 보안 헤더의 존재 여부뿐이다. 응답 본문·쿠키·Location 원문·고객정보는 수집 근거에 저장하지 않는다. HEAD 헤더 부재는 검토 신호이며 실제 GET 응답·대체 정책·적용 경로를 확인하기 전 취약점으로 확정하지 않는다. 3xx·401·403·404·연결 실패 역시 안전/수정 판정의 근거가 아니다.

과거 24개 항목은 19개 외부 항목과 5개 내부 항목으로 구분한다. 내부 W-12~W-16은 카탈로그의 후속 과제이며 외부 실행 범위에 포함하지 않는다. 공개 HEAD 검사는 인증 우회·IDOR·개인정보 노출·XSS·앱 취약점이나 번들 내용을 검증하지 않는다. `execution_enabled=false`와 `execution_requirements`는 이런 별도 인증 회귀 실행기의 미구성 상태를 유지한다. `security_advisor`가 새 공개 관찰/보고 경로를 제어한다.

## ARTEX 및 AI 역할

ARTEX `/api/health`를 읽어 가용성을 확인하고, 일일 분석기는 승인된 요약만 OpenAI `gpt-6-astra`에 직접 전송한다. ARTEX 기본 모델도 GPT-6 Astra 프로필 ID 3으로 전환했으며 Qwen 프로필은 비활성으로 보존했다. 일일 분석은 ARTEX의 자율 에이전트 실행과 분리되어 있다. ARTEX 작업 생성·도구 실행·finding 상태 변경 API를 호출하지 않는다. ARTEX 작업 템플릿만 설정해도 실제 회귀 실행기가 생기는 것은 아니다.

AI 입력은 정제된 외부 과거 항목 요약과 정규화된 공개 관찰값이다. AI 출력은 존재하는 case ID 3~5개와 미리 정의한 검토 사유만 허용한다. 자유 생성 문장·새 취약점·수정 판정·도구 호출은 보고서에 채택하지 않는다. AI는 후속 확인 순서를 추천하고, 보완책·합격 기준은 검토 가능한 카탈로그에서 제공한다.

모델 연결 실패, 형식 오류, 시간 초과는 보고서에 명시된다. 이때 조치표는 기존 보고서 기반 규칙형 제안이며 AI가 분석했다고 표시하지 않는다. 2026-10-25 사용자가 Qwen 서비스 중단 및 요약 자료의 OpenAI 전송 승인을 확인했다. 현재 `ai.enabled=true`, `external_evidence_approved=true`로 OpenAI 분석이 활성화되어 있다.

## 사람이 제공하면 이어서 자동화할 입력

1. M-1/M-5/M-6: 테스트 인증기관 연동, 전용 계정/단말, 실제 인증 경로, 서버 권한/업무 단계 판정 기준.
2. W-7/W-10/M-4: A/B 테스트 계정과 각각의 고정 합성 객체, 정상 대조 요청·응답. 식별자 열거는 사용하지 않는다.
3. 개인정보 항목: 합성 식별값, 최소한의 API 응답 fixture와 업무상 필요 필드 목록.
4. W-11/M-7: 현재 배포 HTML/manifest, 번들·앱 산출물과 버전/해시. CI 정적 검사를 연결한다.
5. 관리자·저장형 XSS·상태 변경 항목: 별도 격리 환경과 테스트 객체의 복구 절차.

W-7의 파라미터, W-9의 정보 종류, W-16의 표기, M-1의 인증 경로 불일치는 원문 확인 과제로 유지한다. 정상 대조와 음성 대조가 모두 유효해야 reproduced/fixed 판정 경로를 연결할 수 있다.

## 점검·운영 명령

```sh
python3 -m unittest discover -s tests -v
pyright scripts/kblife_daily_preflight.py scripts/kblife_public_probe.py scripts/kblife_security_advisor.py
python3 scripts/kblife_daily_preflight.py --record-setup
systemctl --user status kblife-daily-preflight.timer
journalctl --user -u kblife-daily-preflight.service -n 30 --no-pager
```

`--record-setup`은 기존 준비 상태만 확인하며 대상 접속·AI 호출·메일 발송을 하지 않는다. 기본 실행은 시간 안이면 공개 관찰을 수행하고 시간 밖이면 이를 미점검으로 표시하면서 분석 보고서를 만든다. `--email`을 붙여야 즉시 메일을 발송한다. 검증 시에는 생성된 보고서를 `kblife_report_mail.py <보고서 경로> --dry-run`으로 확인한다.

새 분석을 일시 중지하려면 `security_advisor.enabled=false`로 설정하면 기존 준비 상태 보고로 돌아간다. 공개 접속만 멈추려면 `public_metadata_enabled=false`, AI만 멈추려면 `ai.enabled=false`로 설정한다. 승인된 고정 범위와 상한을 다른 값으로 바꾸면 실행은 실패로 기록된다.

## OpenAI 전환 완료 (2026-10-25)

사용자 요청에 따라 OpenAI API의 `gpt-4.1-mini`에 합성 연결 요청을 수행해 HTTP 200 및 OK 응답을 확인했다. API 키는 `.local-state/openai-api-key`에 소유자 전용 권한 0600으로 저장했다. 코드·설정 JSON·보고서에 키를 기록하지 않는다. 최초 ARTEX 프로필 ID 2의 합성 연결 테스트 후 활성화했으며, 이후 사용자 요청으로 GPT-6 Astra 프로필 ID 3으로 전환했다. ID 2는 비활성으로 보존했다. 자동 전환 풀 제외 설정은 유지하며 신규 작업은 생성하지 않았다. 실제 프로필 연결 결과는 `docs/artex-openai-verification.json`을 확인한다.

`scripts/kblife_openai_client.py`는 고정된 `https://api.openai.com/v1/chat/completions`에만 연결하며, 명시적 `external_evidence_approved=True`가 없으면 키 읽기 전에 차단한다. 인증 오류의 원문 본문은 읽거나 로그로 남기지 않는다. 요청에는 `store=false`, 추론 강도 `medium`, 추론·본문 합산 최대 출력 4,096토큰을 지정한다. 이 설정은 API 전체 데이터 보존 정책을 없애는 의미가 아니다.

사용자가 “승인: 요약 자료를 OpenAI로 전송”으로 명시적으로 승인했다. 전송 범위는 외부 과거 취약점의 항목 ID·우선순위·요약·검증 준비사항과 외부 8개 사이트의 도메인·상태·HTTP 상태 코드·보안 헤더 존재 여부다. 고객정보·계정·쿠키·원문 응답은 전송 대상에서 제외한다. 활성화 이후 실제 분석에서 `ai=ok`를 확인했고 M-1, M-5, W-7, M-4, W-1의 후속 검증 추천을 보고서에 반영했다. 검증 시각은 12:39 KST로 공개 점검 시간 밖이므로 8개 대상 모두 접속 없이 `outside_window`로 기록했다. 이는 실제 취약점 재현·조치 완료 판정이 아니다.

공식 API 근거: [GPT-4.1 mini](https://developers.openai.com/api/docs/models/gpt-4.1-mini), [구조화된 응답](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=chat), [Chat Completions 요청](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create).

검증: 오프라인 회귀 테스트 42개 통과, pyright 오류 0건. 미승인 시 키·OpenAI 네트워크 접근 차단, 승인된 모의 요청의 스키마 검증, AI 비활성 보고서 생성 및 승인 후 실제 OpenAI 응답·보고서 반영 확인. 실제 키가 코드·설정·문서·테스트 파일에 포함되지 않음을 값 비출력 비교로 확인했다.


## GPT-6 Astra 적용 (2026-10-25)

사용자 지정 모델의 정확한 API ID는 `gpt-6-astra`다. 모델 조회 HTTP 200과 ARTEX 합성 연결 성공(2,544ms)을 확인한 뒤 프로필 ID 3을 기본값으로 활성화했다. ARTEX는 `openai-responses` 형식, 추론 강도 `high`, 출력 상한 8,192토큰을 사용한다. 일일 분석은 도구 없는 Chat Completions, 추론 강도 `medium`, 추론·본문 합산 상한 4,096토큰을 사용하며 35초 프로세스 제한을 유지한다. 지원하지 않는 `temperature`를 제거했다. 실행 중인 ARTEX 작업과 대화는 없었고 신규 작업도 생성하지 않았다.

승인된 요약 자료로 실제 일일 분석 `ai=ok`와 보고서 반영을 확인했다. 전송 범위·고객정보 제외·07:00 예약은 유지한다. 회귀 테스트 42개와 정적 검사 통과. 이 검증은 연결·출력 형식·운영 경로에 대한 것이며 이전 모델 대비 분석 품질 향상을 측정한 비교평가는 아니다. 기존 보고서는 생성 당시 모델을 그대로 보존한다. 근거: `docs/artex-astra-verification.json`.

공식 호환성 근거: [GPT-6 마이그레이션](https://developers.openai.com/api/docs/guides/latest-model), [GPT-6 Astra](https://developers.openai.com/api/docs/models/gpt-6-astra).


## 사용자 요청 즉시 점검 (2026-10-25)

사용자가 지금 즉시 점검하도록 명시하면 `python3 scripts/kblife_on_demand_assessment.py --authorized-now`로 일회성 공개 GET 점검을 수행한다. 오전 7시 자동 예약은 변경하지 않는다. 고정 8개 호스트·HTTPS 443만 허용하며 동일 호스트 리디렉션을 포함해 호스트당 최대 3회(전체 24회), 요청 간 1초, 전체 180초, HTML 검사 최대 256KiB로 제한한다. 인증·상태 변경·공격 페이로드는 없으며 원문 HTML·쿠키 값은 저장하지 않는다. HTTP 응답을 확보했을 때만 TLS·보안정책·쿠키 속성·HTML 구조 검토가 가능하다. 이 실행기는 인증 취약점이나 자율 침투 검사기가 아니다.

이번 실제 실행은 7개 호스트의 TCP 443 시간 초과와 1개 호스트의 DNS NXDOMAIN으로 HTTP 관찰을 확보하지 못했다. 따라서 신규 취약점은 확정할 수 없으며 접속 가능한 점검 환경에서 재실행해야 한다. 기존 기록의 `error_stage=tls`는 연결 함수 전체 단계 명칭이며 인증서 검증 실패 증거가 아니다. 별도 TCP 진단으로 연결 자체가 성립하지 않았음을 확인했고 이후 코드에서는 `tcp_or_tls`로 명확히 표시한다.
