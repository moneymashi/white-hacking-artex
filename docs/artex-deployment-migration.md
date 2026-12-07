# ARTEX 운영 환경과 서버 이관

## 2026-12-05 샘플 입력 자료 등록

공개 OWASP WSTG·API Security Top 10·Juice Shop 교육 사례와 NIST 자산관리 자료를 참고해 자산 20개와 미검증 취약점 시나리오 20개를 등록했다. 입력 안내와 전체 목록은 [샘플 입력 안내](artex-sample-input-guide.md), 원본은 `config/artex-sample-catalog.json`이다. 모두 `example.test`·문서용 IP 기반 가상 자료이며 취약점은 `pending`, 실제 증거는 미수집이다. 자동 점검·트래픽 생성·실제 결함 확인을 수행한 것이 아니다.

샘플 회사는 `[샘플] 보험 서비스 점검 입력 예시`, 배치 표식은 `artex-training-20261205`다. 트랜잭션 등록 후 같은 SQL 재실행에서 추가 삽입 0건을 확인했다. API에서 자산 20개·검토 대기 20개·연결 자산과 상세 보고서 20개를 검증했고 브라우저 목록도 확인했다. 기존 대시보드는 모든 상태를 확인된 취약점으로 집계했으므로 `confirmed` 상태만 집계하도록 고쳤다. 현재 확인된 취약점은 0이다.

현재 이미지는 `artex-local:samples-20261205`, 바이너리 버전은 `main-fdfb7a1-samples-20261205`다. Python 테스트 61개, TypeScript 검사와 정적 UI 빌드가 통과했다. 검증 자료는 `.local-state/deployment/sample-catalog-verification.json`과 `sample-findings.png`, `sample-assets.png`, `sample-dashboard.png`에 있다.

## 2026-12-05 모니터링 수집 복구

초기 화면의 07:00 결과는 이전 서버에서 반입된 TCP 실패 기록이었다. 새 서버에는 일일 timer가 없어 새 수집이 진행되지 않았다. 현재 서버에서 12:44 KST HEAD, 12:45 KST 제한된 GET, 12:49 KST 실제 수집 컨테이너 경로를 검증했다. 8개 모두 HTTP 응답을 확보했으며 HEAD 결과는 200 7개·302 1개, TLS 인증서 검증 8개 통과였다. 이 결과는 업무 기능·로그인·취약점 조치 완료를 의미하지 않는다.

현재 웹 실행 이미지는 `artex-local:monitoring-20261205`, 바이너리 버전은 `main-fdfb7a1-monitoring-20261205`다.

현재 자동 수집은 Compose의 `monitoring` 서비스가 담당한다. Python 3.12 표준 라이브러리만 사용하며 매일 **07:00 Asia/Seoul**에 8개 지정 호스트의 HTTPS HEAD를 각 1회 수집한다. 재시도·대상 확대·인증·공격 요청·AI 호출·메일 발송이 없고, 429/503 응답에서는 나머지 수집을 중단한다. 자식 수집 프로세스는 55초, 부모 대기는 60초로 제한한다. 컨테이너 재시작 후 다음 07:00을 예약하며 놓친 일정을 즉시 보충하지 않는다.

```sh
cd artex-global
docker compose up -d --pull never monitoring
docker compose ps
docker compose logs --tail 30 monitoring
# 운영자가 즉시 메타데이터 점검을 요청한 경우에만:
docker compose exec -T monitoring python scripts/kblife_monitoring_runner.py --once
```

`monitoring`에는 scripts/config를 읽기 전용, docs/report와 .local-state/monitoring을 쓰기 가능한 디렉터리로 연결한다. 관리자 비밀번호·DB 자격증명·Docker 소켓은 주입하지 않는다. `restart: unless-stopped`와 heartbeat 기반 healthcheck가 적용된다. 이전 서버의 일일 메일/AI timer는 이번 수집 서비스와 별개이므로 함께 활성화해 중복 점검하지 않도록 한다.

- `.local-state/monitoring/collector.json`: 30초마다 수집기 실행 신호·다음 예약 시각 기록. API가 파일을 읽어 화면에 전달한다. 2분 이상 갱신되지 않으면 예약 정상으로 표시하지 않는다.
- `.local-state/monitoring/sites.json`: 마지막 완료 실행의 8개 결과와 최근 30회 이력. 완료 마커가 없는 수집 중 파일은 이전 완료 결과를 대체하지 않는다. 완료된 새 실패는 그대로 게시한다.
- 화면의 새로고침은 저장 자료를 읽으며, 대상 요청을 실행하지 않는다. 이력은 시각·방식·응답 수·2xx/3xx·실패 수를 표로 보여 준다.
- HTTP 응답과 업무 기능 정상 여부를 구분한다. TLS 미관찰·실패, DNS/TCP/TLS/HTTP 오류를 구분하고 보안 헤더 누락은 확인된 취약점에 합산하지 않는다. ARTEX 분석 작업이 없는 0 집계의 의미를 별도로 안내한다.

로컬 빌드는 Node 22로 `NEXT_PUBLIC_LOCALE=ko npm run build:static -- --webpack`, `web/out`을 `server/webui/dist`에 복사한 후 Go 1.26.5로 embedded UI 바이너리를 생성한다. Python 테스트 58개, 프런트엔드 테스트 18개와 Go server 테스트를 통과했다. 실제 배포 검증 자료는 `.local-state/deployment/`에 보존한다. 최종 Chromium 검증에서 로그인·HTTP 8/8·TLS 8/8·이력 30회·한국어 기본 표시·1440px/390px 가로 넘침 없음·실제 60초 API 재조회와 heartbeat 갱신·브라우저 오류 0개를 확인했다. `monitoring-verification-20261205.json`, `dashboard-fixed-desktop.png`, `dashboard-fixed-mobile.png`가 증거이며, 배포 바이너리 SHA-256은 `d93ecb1d0838934cc1b68b90a0d33fc99faa4ae7a65202ac47be74e7b380bb9f`로 빌드 산출물과 일치한다.

## 2026-12-05 현재 서버 배포

`kblife-white-hacking-artex-20261205T121801.tar.gz`를 프로젝트 루트에 압축 해제했다. 현재 대시보드는 Tailscale 연결 장치에서 **http://100.119.60.112:8787/dashboard**, 같은 서버에서는 **http://127.0.0.1:8787/dashboard**로 접속한다. 아래 11월 기록의 `100.71.190.124`는 이전 서버 주소다.

- Compose 프로젝트: `kblife-artex`. ARTEX와 PostgreSQL은 `restart: unless-stopped`로 실행한다.
- 관리자 이름: `kblife`. 비밀번호는 비공개 `artex-global/.env`의 `ARTEX_ADMIN_PASSWORD` 값이다. 과거 DB 해시와 환경 파일이 달라 이번 새 DB의 비밀번호를 환경 파일 값으로 초기화했다.
- 원본 압축에는 최신 DB 덤프와 실행 이미지가 없다. 빈 새 볼륨 `kblife-artex_pgdata`에 `.local-state/upgrades/20261103/artex-before.dump`를 복원했다. 이 백업의 작업은 0개이며 LLM 프로필 3개가 있다. 11월 3일 이후 DB 변경은 포함되지 않는다. 파일로 보관된 보고서와 모니터링 자료는 압축 파일의 자료를 유지한다.
- 고정 런타임 이미지를 내려받고 `Dockerfile.monitoring`과 동봉된 `dist/amd64/artex`로 `artex-local:main-fdfb7a1-monitoring`을 빌드했다. 현재 `.env`에 `ARTEX_TAILSCALE_IP=100.119.60.112`를 설정했다.
- `.venv`를 현재 서버의 Python 3.12.3으로 다시 만들고 `uv sync --locked`를 수행했다. 운영 스크립트 테스트 53개가 통과했다.
- `/api/health`, `/dashboard`는 loopback과 Tailscale 주소 모두 HTTP 200이다. 관리자 로그인 및 인증된 `/api/site-monitoring`은 HTTP 200, 저장된 사이트는 8개다. 비인증 모니터링 API는 HTTP 401이다.
- 기본 Qwen 프로필의 `http://100.119.60.112:8002/v1/models`는 HTTP 200이며 설정 모델 ID와 일치한다. 모델 생성 요청이나 신규 점검 작업은 실행하지 않았다.
- Chromium에서 Tailscale 주소의 관리자 로그인과 한국어 대시보드 표시를 확인했다. 모니터링 8개 사이트가 표시되고 브라우저 오류는 0개다. 화면과 검증 결과는 `.local-state/deployment/dashboard-20261205.png`, `.local-state/deployment/verification.json`에 저장했다.
- 일일 실행 timer와 메일 발송은 이번 웹 배포에서 새로 활성화하지 않았다. 정기 작업 이전 시 아래 이관 절차에 따라 기존 서버와 중복 실행 여부를 확인한다.

운영 명령(프로젝트의 `artex-global/`에서 실행):

```sh
docker compose ps
docker compose up -d --pull never
docker compose stop artex
```

이미지를 다시 만들 때:

```sh
docker build -f ../.local-state/upgrades/20261103/Dockerfile.monitoring -t artex-local:main-fdfb7a1-monitoring .
```

2026-11-03 기준으로 ARTEX 최신 main `fdfb7a17b7da5e2de716c0e98475ec77a41c64c6`를 소스 빌드하여 운영한다. 대시보드는 Tailscale 연결 장치에서 http://100.71.190.124:8787/dashboard 로 접속하고 기존 ARTEX 관리자 계정으로 로그인한다. 같은 서버에서는 http://127.0.0.1:8787/dashboard 도 사용할 수 있다. Tailscale ACL에 따라 다른 장치의 접근이 제한될 수 있다.

## 로그인 계정

2026-11-03 관리자 이름을 `kblife`로 변경했다. 비밀번호는 비공개 `.env`와 DB에 보존하며 문서에는 기록하지 않는다. 사용자 이름은 `ARTEX_ADMIN_USERNAME` 환경 변수로 설정한다. 로그인 화면과 백엔드에 로컬 수정이 있으므로 소스 이관 시 수정된 파일 및 `server/auth_username_test.go`를 함께 보존한다. 상류 업데이트 시 이 변경을 유지해야 한다. 현재 실행 이미지 버전은 `main-fdfb7a1-monitoring`이다.

## 실행 구성

| 항목 | 현재 값 |
| --- | --- |
| 프로젝트 | `/home/kblife-ai/project/kblife-white-hacking-artex` |
| 원본 소스 | `artex-global/`, https://github.com/jiwoochris/artex-global |
| 실행 | Docker Compose 프로젝트 `kblife-artex` |
| ARTEX 이미지 | `artex-local:main-fdfb7a1-monitoring` (로컬 빌드 이미지) |
| DB | Compose PostgreSQL 16, `pgdata` named volume |
| 웹 포트 | loopback 및 Tailscale IP의 8787 |
| 트래픽 프록시 | loopback 8788 |
| 기본 LLM | 프로필 1, OpenAI Chat Completions, `http://100.119.60.112:8002/v1` |
| 모델 ID | `/models/Qwen3.8-27B/Qwen3.8-27B-UD-Q5_K_XL.gguf` |
| Python | uv 0.10.9, Python 3.12.3, `.venv` |
| 일일 예약 | 사용자 systemd timer, 07:00 Asia/Seoul |

모델 서버는 현재 llama.cpp이며 API는 OpenAI 호환이다. 프로필과 API 키는 DB에 저장된다. 일일 보고서 분석기는 별도의 OpenAI 설정을 사용한다. ARTEX 기본 LLM 변경이 일일 분석기의 모델을 변경하지 않는다.

`artex-global/docker-compose.override.yml`에 로컬 이미지, Tailscale 포트, JWT 키 마운트가 정의된다. `artex-global/.secrets/jwt.key`를 `/app/jwt.key`에 마운트하여 컨테이너 교체 시 로그인 서명 키가 유지되도록 했다. 이 파일과 `.env`, DB, `.local-state`는 비밀 자료이며 Git에 올리지 않는다. 기존 `.env`의 `COMPOSE_PROJECT_NAME`을 유지해야 동일 DB 볼륨을 사용한다.

Tailscale Serve는 현재 사용자에게 설정 권한이 없어 사용하지 않았다. Docker가 Tailscale IPv4에 직접 포트를 게시한다. 공인 IP나 LAN 전체 주소에는 추가로 게시하지 않았다. Tailscale IP가 바뀌면 `artex-global/.env`에 `ARTEX_TAILSCALE_IP=<새 주소>`를 설정하고 Compose를 재생성한다.

## uv 패키지 관리

프로젝트 루트에서 실행한다. 현재 운영 스크립트는 Python 표준 라이브러리만 사용하므로 외부 Python 의존성은 없다. ARTEX 본체의 Go, Next.js 및 컨테이너 내 도구는 각각 Go modules, npm lockfile, Docker로 관리한다.

```sh
uv sync --locked
uv run --locked python -m unittest discover -s tests -v
```

새 Python 실행 의존성은 `uv add <패키지>`, 개발 의존성은 `uv add --dev <패키지>`로 추가하고 `pyproject.toml`과 `uv.lock`을 함께 보존한다. `.python-version`은 3.12.3으로 고정했다. 이관 시 `.venv`를 복사하지 말고 새 서버에서 `uv sync --locked`로 생성한다.

`config/systemd/kblife-daily-preflight.service` 및 설치된 사용자 서비스는 `uv run --locked --no-sync`를 사용한다. 예약 중 의존성을 설치하지 않도록 배포 시 먼저 `uv sync --locked`를 수행한다. uv 실행 파일은 `%h/.local/bin/uv`를 가정한다. 하위 Python 프로세스는 `sys.executable`을 사용하여 같은 환경을 상속한다.

## 이관 전 백업

동일한 linux/amd64 서버로 이관할 때 로컬 이미지를 함께 옮기면 프런트엔드와 Go 재빌드가 필요 없다. ARM 서버로 옮길 때에는 대상 아키텍처로 새 빌드가 필요하다. 소스와 `.env`만 복사하면 DB와 로컬 이미지는 복구되지 않는다.

일일 timer를 일시 중지하고 실행 중인 보고서 서비스가 끝난 것을 확인한 후 수행한다. 아래 명령은 프로젝트 루트 기준이다. ARTEX 중지 후 파일과 DB를 백업하고 원래 서버를 다시 기동한다. 최종 전환 시 두 서버에서 예약 작업이 동시에 실행되지 않게 한다.

```sh
systemctl --user stop kblife-daily-preflight.timer
systemctl --user is-active kblife-daily-preflight.service
mkdir -p .local-state/migration
chmod 700 .local-state/migration
(cd artex-global && docker compose stop artex)
docker exec kblife-artex-postgres-1 sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > .local-state/migration/artex.dump
docker image save artex-local:main-fdfb7a1-monitoring postgres@sha256:721873c34ceb9f8d8fc265984940dc982404c105f19ad51be9fdc5970a6080ea > .local-state/migration/images.tar
```

이어서 프로젝트 전체를 `.venv`, `artex-global/web/node_modules`, 빌드 캐시를 제외하고 소유자·권한을 유지하여 보안 전송한다. `.git`과 무시된 파일도 함께 옮겨야 한다. 특히 다음을 포함한다.

- `artex-global/.env`, `docker-compose.override.yml`, `.secrets/`, `data/`: 관리자 설정, JWT 키, 작업 공간 및 트래픽 자료.
- `.local-state/migration/artex.dump`, `images.tar`: DB와 실행 이미지.
- `config/`, `scripts/`, `tests/`, `docs/`, `pyproject.toml`, `uv.lock`, `.python-version`.
- `.local-state/mail/`: 메일 중복 발송 방지 기록. `.local-state/openai-api-key`: 일일 분석 자격 증명.
- `vpn/private/` 등 별도 접속 설정은 필요한 경우 비밀 파일로 이전한다.

Gmail CLI 로그인 정보는 프로젝트 외부에 있을 수 있다. 새 서버에서 별도 로그인 및 기존 발송 계정을 확인해야 한다. VPN과 Tailscale 장치 등록도 새 서버에서 수행한다. 비밀 키와 백업은 공개 저장소에 업로드하지 않는다.

백업만 수행하고 기존 서버 운영을 계속할 경우 다음으로 복구한다.

```sh
(cd artex-global && docker compose up -d --pull never)
systemctl --user start kblife-daily-preflight.timer
```

## 새 서버 복구 순서

1. Docker Engine과 Compose, uv, Tailscale을 설치하고 Tailscale/VPN 연결을 구성한다. 새 서버에서 모델 서버 `100.119.60.112:8002`에 접근할 수 있어야 한다.
2. 프로젝트를 복사하고 `docker load -i .local-state/migration/images.tar`를 실행한다.
3. `artex-global/.env`의 `ARTEX_TAILSCALE_IP`를 새 서버 IP로 설정한다. Compose 프로젝트 이름은 기존 `kblife-artex`로 유지한다. JWT 파일이 실제 파일로 존재하며 운영 사용자가 읽을 수 있는지 확인한다.
4. 프로젝트 루트에서 `uv sync --locked`를 실행한다.
5. `cd artex-global` 후 `docker compose up -d postgres`로 DB를 띄우고 healthy 상태를 기다린다.
6. 새로 만든 빈 DB에만 아래 복원 명령을 실행한다. 기존 자료가 있는 DB에 덮어쓰지 않는다.

```sh
docker compose exec -T postgres sh -c 'pg_restore --exit-on-error --no-owner --no-acl -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < ../.local-state/migration/artex.dump
docker compose up -d --no-deps --pull never artex
```

7. 새 서버의 `/api/health`, `/dashboard`, 관리자 로그인, LLM 설정의 연결 테스트를 확인한다. 신규 점검 작업이나 메일 발송 없이 먼저 확인한다.
8. `config/systemd/kblife-daily-preflight.service`의 WorkingDirectory와 `--project`, 스크립트 절대 경로를 새 경로로 수정한다. `%h/.local/bin/uv` 위치도 확인한다. service와 timer를 `~/.config/systemd/user/`에 복사하고 `systemctl --user daemon-reload`를 실행한다.
9. 메일 인증과 비밀 파일 권한을 확인하고 기존 서버의 timer를 중지한 뒤 새 서버에서 `systemctl --user enable --now kblife-daily-preflight.timer`를 실행한다. 로그인 없이 예약을 유지해야 하면 관리자가 해당 사용자에 대해 linger를 설정한다.

## 소스 재빌드와 롤백

사용자 이름 변경 이미지용 Dockerfile은 `.local-state/upgrades/20261103/Dockerfile.kblife`에 보존했다. 최신 main 빌드용 Dockerfile은 `.local-state/upgrades/20261103/Dockerfile`에 보존했다. 변경이 없었던 기존 런타임 이미지를 기반으로 새 바이너리와 스크립트·skills를 넣었다. 프런트엔드는 `web/`에서 `npm ci`, `npm run build:static`으로 빌드 후 `web/out/`을 `server/webui/dist/`에 복사했다. Go 1.26 컨테이너에서 `CGO_ENABLED=0 go build -buildvcs=false -tags embedui -ldflags '-s -w -X main.version=main-fdfb7a1' -o dist/amd64/artex ./cmd/artex`로 빌드했다. 빌드 컨테이너의 Git 소유권 검사 때문에 VCS 자동 stamp를 끄고 버전에 커밋을 명시했다.

업데이트 전 DB 백업, 이전 이미지 ID 및 이전 override는 `.local-state/upgrades/20261103/`에 있다. 단순 이미지 롤백에는 기존 override의 이미지 값만 현재 override에 반영하여 현재 포트와 JWT 마운트를 유지한다. DB 스키마가 변경된 업데이트는 이미지 교체만으로 되돌리지 말고 백업 DB를 별도 복구한 뒤 확인한다.

## 확인 결과

2026-11-03: uv 실행 환경에서 오프라인 회귀 테스트 48개 통과. 최신 ARTEX 프런트엔드 빌드·TypeScript 검사 및 13개 테스트 통과, 백엔드 주요 6개 패키지 테스트 통과. Tailscale IP로 `/dashboard` HTTP 200, `/api/health` 정상, 비인증 API 접근 거부 확인. 최신 소스 적용 직후 기본 Qwen 프로필 연결 테스트 `OK` 확인. 다른 장치의 실제 브라우저 렌더링과 새 서버에서의 전체 복원은 이관 시 확인한다.

## 사이트 모니터링

대시보드 상단은 `/api/site-monitoring` 인증 API로 `.local-state/monitoring/sites.json`을 읽는다. 이 디렉터리는 ARTEX의 `/app/monitoring`에 읽기 전용으로 마운트한다. 이관 시 해당 디렉터리 및 `scripts/kblife_monitoring.py`도 보존한다. API 또는 화면 새로고침은 외부 사이트를 호출하지 않는다. 화면은 60초마다 저장 지표를 읽으며, 점검이 26시간 이상 지났으면 오래된 자료로 표시한다.

일일 보고서 생성 시 기존 07:00 KST HEAD 점검 결과를 게시한다. 명시적으로 요청된 즉시 점검은 `uv run --locked python scripts/kblife_on_demand_assessment.py --authorized-now`이며, 완료 후 저장 결과를 게시한다. 기존 자료만 다시 게시하려면 `uv run --locked python scripts/kblife_monitoring.py`를 실행한다. Python 외부 의존성 추가는 없다.

대상 수, HTTP 응답 확보 수, HTTP 2xx·3xx 수, 실패·미관찰 수, 보안 헤더 검토 대상 수 및 최근 30회 이력을 표시한다. 실패 시 TLS·HTTP·헤더는 관찰되지 않은 값으로 표시한다. 실제 관찰이 있을 때만 소요 시간과 인증서 만료일을 표시하며, 연결 실패를 사이트 장애나 취약점 없음으로 해석하지 않는다. 2026-11-03 즉시 점검은 7개 TCP/TLS 단계 실패와 1개 DNS 단계 실패로 HTTP 응답을 확보하지 못했다. 결과는 `docs/report/monitoring_20261103.md`에 기록했다.

추가 로컬 소스: `server/site_monitoring.go`, API 등록, `web/src/components/site-monitoring.tsx`, 대시보드 삽입, 각 테스트 및 `DESIGN.md`. 최신 모니터링 이미지 빌드 파일은 `.local-state/upgrades/20261103/Dockerfile.monitoring`이다. 상류 pull 시 계정 변경과 함께 로컬 변경을 유지한다.

실행 이미지 반영 후 Chromium으로 관리자 로그인 상태의 대시보드 8개 행 표시 및 브라우저 오류 0건을 확인했다. 모바일 390px에서도 문서 너비 390px로 화면 전체 가로 넘침이 없었다. 인증 API 200, 비인증 API 401 확인. 검증 자료와 화면은 `.local-state/monitoring/verification.json`, `dashboard.png`, `dashboard-mobile.png`에 보존한다. Python 52개, 프런트엔드 16개 테스트 및 백엔드 server 테스트·정적 빌드 통과.
