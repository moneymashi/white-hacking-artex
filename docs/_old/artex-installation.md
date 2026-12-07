# ARTEX 로컬 설치 및 운영

설치일: 2026-10-19 (Asia/Seoul). 용도: KB라이프 정기 취약점 점검 준비와 기존 보고서 검토.

## 설치 결과

| 항목 | 값 |
| --- | --- |
| 설치 폴더 | `/home/kblife-ai/project/kblife-white-hacking-artex/artex-global` |
| 공식 저장소 | <https://github.com/jiwoochris/artex-global> |
| 설치 릴리스 | `v0.3.15-global.1` |
| 소스 / 이미지 revision | `d6964594a0221cd921b85056d604bce9d8ce54df` |
| Compose 프로젝트 | `kblife-artex` |
| 관리 UI | <http://127.0.0.1:8787> |
| 녹화 프록시 | `127.0.0.1:8788` |
| 관리자 ID | `ARTEX` |
| 관리자 초기 비밀번호 | `artex-global/.env`의 `ARTEX_ADMIN_PASSWORD` 값 |
| PostgreSQL | 전용 PostgreSQL 16 컨테이너, 호스트 포트 미공개 |
| DB 저장소 | Docker volume `kblife-artex_pgdata` |
| 증거 / 트래픽 저장소 | `artex-global/data/` |
| 재기동 정책 | `unless-stopped` |

기존 `docs/kblife-report.md`는 수정하지 않았다. 공식 소스는 이미지와 동일한 릴리스 태그에 detached HEAD로 고정했다. `docker-compose.override.yml`에서 ARTEX와 PostgreSQL 이미지의 digest를 고정했으므로 단순 재기동으로 버전이 바뀌지 않는다. `ARTEX_TAG`만 바꿔도 override의 digest가 우선한다.

`.env`는 임의 생성한 DB·관리자 비밀번호와 초기 설정 토큰을 포함하며 권한은 `0600`이다. 관리자 계정은 초기화되어 `/setup`을 거칠 필요가 없다. UI에서 비밀번호를 바꾸면 `.env`의 초기 비밀번호와 달라질 수 있다. 파일 내용과 로그인 토큰은 검증 로그에 출력하지 않았다.

## 적용한 설정

| 설정 | 적용값 / 의미 |
| --- | --- |
| 출력 언어 | `ko` — 에이전트 출력 / 서버 설정. 브라우저 UI 언어는 별도 사용자 환경설정 |
| worker 수 | 1 |
| 작업 동시 실행 | 활성화, 최대 1개 |
| 트래픽 캡처 / 증거 자동 바인딩 | 활성화 |
| LLM 원문 녹화 | 비활성화 |
| 웹 검색 / 외부 알림 | 비활성화 |
| planner / worker 제약 주입 | 활성화 |
| LLM 연결 | `qwen38-27b` / `http://100.119.60.112:8002/v1`, 기본 프로필 활성화 (2026-10-20) |
| LLM API 키 | 서버가 비밀키 없이 자리표시자 `local-no-auth`로 응답. ARTEX 필수 입력값으로만 저장 |
| KB라이프 대상 작업 / 일일 트리거 | 미생성 |
| KB라이프 범위 템플릿 | ID `1`, 외부 8개 허용 / 개발망 2개 제외 |
| 확정 실행 창 | 매일 07:00~08:00 `Asia/Seoul`; 실제 검사 실행기 연결 대기 |
| 정기 사전점검 보고서 | 매일 07:00 사용자 systemd 타이머 활성화, `docs/report/report_YYYYMMDD.md` |
| 보고서 이메일 | 서버 OAuth 인증 및 예약 서비스 실제 발송·원문 일치 확인 완료. 현재 Google 앱은 Testing이며 장기 운용을 위한 In production 전환과 재인증 대기 |

worker 및 작업 개수 제한은 HTTP 요청 속도 제한이 아니다. 녹화 기능도 개인정보 마스킹 기능이 아니다. 테스트 계정과 합성 데이터로 검증하고, LLM에 전달되는 도구 결과 및 트래픽의 보관·마스킹 기준을 정한 뒤 실측을 연결한다. 현재 인스턴스에는 KB라이프 자산이나 고객 데이터가 입력되지 않았다.

## 운영 명령

아래 명령은 설치 폴더에서 실행한다.

```bash
cd /home/kblife-ai/project/kblife-white-hacking-artex/artex-global
docker compose ps
docker compose up -d --wait
curl --fail --silent http://127.0.0.1:8787/api/health
docker compose logs --tail=100 artex
```

일시 정지와 재시작:

```bash
docker compose stop
docker compose start
```

DB와 `data/`는 함께 백업한다. `docker compose down -v`는 DB volume을 삭제하므로 일반 중지 절차에 사용하지 않는다. 업그레이드는 DB와 증거 백업 후 별도 검증을 거쳐 소스 태그와 override digest를 함께 바꾼다. UI의 바이너리 자체 업데이트도 고정 이미지와 실행 버전을 다르게 만들 수 있으므로 Compose 이미지 교체 방식으로 관리한다.

127.0.0.1은 이 서버를 뜻한다. 다른 PC에서 접근할 때는 기존 SSH 접속 정보를 사용해 로컬 포워딩한다.

```bash
ssh -N -L 8787:127.0.0.1:8787 <이-서버의-SSH-접속대상>
```

## 검증 범위와 다음 준비물

최초 설치 검증 결과는 [artex-verification.json](artex-verification.json)에 기록했다. 설치 검증은 로컬 API·인증·DB·정적 UI 및 재시작 후 설정 유지까지다. 2026-10-20에는 [LLM 설정](_old/artex-llm-configuration.md)과 [LLM 연결 검증](_old/artex-llm-verification.json)을 추가했다. 모델 응답·스트리밍·합성 도구 호출 왕복을 확인했으며, 브라우저 조작과 대상 취약점 재현은 아직 검증하지 않았다.

LLM 연결과 [범위·시간·보고서 설정](kblife-scope-schedule.md)은 완료했다. 실제 일일 점검 연결에 남은 입력은 검사 경로·메서드, 테스트 계정/데이터, 요청량 상한이며, 해당 조건을 강제하는 검사 실행기 검증이 필요하다. 현재 예약은 준비 상태와 미실행 사유를 기록한다. 비밀값은 이 문서나 보고서에 기재하지 않는다.

기능별 적용 방안과 자동/검토 경계는 [kblife-artex-review.md](kblife-artex-review.md)에 정리했다.
