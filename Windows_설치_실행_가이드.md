# Windows 11 설치·실행 가이드

이 저장소를 새 Windows 11 PC에서 clone 받아 ARTEX 대시보드, PostgreSQL, 일일 모니터링 수집기를 띄우는 절차입니다.

## 0. 먼저 알아 둘 것

**WSL2(Ubuntu) 안에서 실행합니다.** Windows PowerShell에서 바로 실행하지 않습니다. 이 프로젝트는 Linux 서버용으로 만들어져서 다음 부분이 Windows 네이티브에서 동작하지 않습니다.

- Python 운영 스크립트가 Linux 전용 모듈 `fcntl`을 씁니다(`kblife_monitoring_runner.py`, `kblife_daily_preflight.py` 등).
- 웹 빌드 명령 `npm run build:static`이 Linux 셸 문법(`NEXT_EXPORT=1 next build`)입니다.
- 실행 이미지는 linux/amd64 바이너리를 담습니다.

Docker Desktop도 어차피 WSL2 위에서 돌기 때문에 추가 부담은 크지 않습니다. Go와 Node는 설치하지 않아도 됩니다. 빌드는 Docker 컨테이너 안에서 합니다.

**저장소에 들어 있지 않은 것** (비밀값이거나 서버마다 다른 자료라서 일부러 뺐습니다)

| 빠진 것 | 새 PC에서 처리 |
|---|---|
| `artex-global/.env` (DB·관리자 비밀번호) | 3단계에서 새로 만듭니다 |
| `artex-global/.secrets/jwt.key` (로그인 서명 키) | 3단계에서 새로 만듭니다 |
| `artex-global/docker-compose.override.yml` | 예시 파일을 복사합니다 |
| `artex-global/dist/` (빌드된 바이너리) | 4단계에서 소스로 빌드합니다 |
| 운영 DB, `.local-state/`, `evidence/`, `artex-global/data/` | 빈 상태로 시작합니다. 기존 자료가 필요하면 9단계 |

## 1. Windows 준비

1. **관리자 PowerShell**에서 WSL2와 Ubuntu를 설치하고 재부팅합니다.
   ```powershell
   wsl --install -d Ubuntu-24.04
   ```
   재부팅 후 Ubuntu가 열리면 Linux 사용자 이름과 비밀번호를 만듭니다.

2. **Docker Desktop**을 설치합니다 (https://www.docker.com/products/docker-desktop/).
   - Settings → General → **Use the WSL 2 based engine** 켜기
   - Settings → Resources → WSL integration → **Ubuntu-24.04** 켜기
   - 메모리는 8GB 이상을 권장합니다 (웹 빌드가 메모리를 많이 씁니다).

3. 이후 모든 명령은 **Ubuntu 터미널**에서 실행합니다. Docker가 보이는지 확인합니다.
   ```bash
   docker version
   docker compose version
   ```

## 2. 도구 설치와 clone

Ubuntu 터미널에서 실행합니다.

```bash
sudo apt update && sudo apt install -y git curl openssl gh
curl -LsSf https://astral.sh/uv/install.sh | sh
source ~/.bashrc

gh auth login -h github.com          # moneymashi 계정 (비공개 저장소라 로그인 필요)
gh auth setup-git

cd ~
gh repo clone moneymashi/white-hacking-artex kblife-white-hacking-artex
cd ~/kblife-white-hacking-artex
```

> **반드시 WSL 홈(`~`) 아래에 clone하세요.** `/mnt/c/...`(Windows 드라이브)에 두면 빌드가 몇 배 느려지고, 파일 권한과 줄바꿈(CRLF) 문제가 생깁니다.

## 3. 비밀값과 실행 설정 만들기

```bash
cd ~/kblife-white-hacking-artex/artex-global

# (1) .env — 예시를 복사한 뒤 값을 채웁니다
cp .env.example .env
cat >> .env <<EOF

COMPOSE_PROJECT_NAME=kblife-artex
ARTEX_ADMIN_USERNAME=kblife
EOF
sed -i "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$(openssl rand -hex 24)/" .env
sed -i "s/^ARTEX_LANG=.*/ARTEX_LANG=ko/" .env
chmod 600 .env
```

`nano .env`로 열어 **`ARTEX_ADMIN_PASSWORD=`에 관리자 비밀번호(8자 이상)를 적습니다.** 첫 기동 때 이 값으로 관리자 `kblife` 계정이 만들어집니다. 비워 두면 로그에 찍히는 설정 토큰으로 `/setup` 화면에서 직접 만들어야 합니다.

```bash
# (2) JWT 서명 키 — 반드시 "파일"로 먼저 만들어야 합니다.
#     없는 상태로 compose 를 띄우면 Docker 가 같은 이름의 "폴더"를 만들어 artex 가 기동하지 못합니다.
mkdir -p .secrets
openssl rand -base64 36 | tr -d '\n' > .secrets/jwt.key
chmod 600 .secrets/jwt.key

# (3) Compose override — Windows 용 예시를 복사합니다
cp docker-compose.override.example.yml docker-compose.override.yml

# (4) 컨테이너가 쓰는 폴더 미리 만들기 (없으면 root 소유로 생겨 수집기가 쓰지 못합니다)
mkdir -p ../.local-state/monitoring ../evidence data
```

## 4. 빌드 (Docker 안에서)

`artex-global/`에서 차례로 실행합니다. 처음에는 의존성 다운로드 때문에 10~20분쯤 걸립니다.

```bash
cd ~/kblife-white-hacking-artex/artex-global

# (1) 웹 화면 정적 빌드 → web/out
docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp \
  -e NEXT_PUBLIC_LOCALE=ko -e NEXT_PUBLIC_MOCK=0 -e NEXT_TELEMETRY_DISABLED=1 \
  -v "$PWD/web:/workspace" -w /workspace node:22-bookworm-slim \
  sh -c 'npm ci --no-audit --no-fund && npm run build:static -- --webpack'

# (2) 웹 결과물을 Go 바이너리에 넣을 위치로 복사
mkdir -p server/webui && rm -rf server/webui/dist && cp -r web/out server/webui/dist

# (3) ARTEX 바이너리 빌드 → dist/amd64/artex
docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp \
  -e GOCACHE=/tmp/gocache -e GOMODCACHE=/tmp/gomod \
  -e CGO_ENABLED=0 -e GOOS=linux -e GOARCH=amd64 \
  -v "$PWD:/src" -w /src golang:1.26 \
  go build -buildvcs=false -tags embedui \
    -ldflags '-s -w -X main.version=main-fdfb7a1-win' \
    -o dist/amd64/artex ./cmd/artex

# (4) 실행 이미지 빌드 (Chromium·Playwright 포함이라 1~2GB)
docker build -t artex-local:win .
```

## 5. 실행

```bash
cd ~/kblife-white-hacking-artex/artex-global
docker compose up -d --pull never
docker compose ps
```

`postgres`, `artex`, `monitoring` 세 개가 `running`이면 됩니다. `monitoring`은 첫 heartbeat 전까지 잠깐 `starting`으로 보입니다.

**접속 확인**

```bash
curl -s http://127.0.0.1:8787/api/health
```

Windows 브라우저에서 **http://localhost:8787/dashboard** 로 들어가 `kblife` / `.env`의 `ARTEX_ADMIN_PASSWORD`로 로그인합니다. Docker Desktop이 WSL의 127.0.0.1 포트를 Windows로 넘겨 주므로 Windows 브라우저에서 그대로 열립니다.

**자주 쓰는 명령**

```bash
docker compose logs -f artex          # 서버 로그
docker compose logs --tail 30 monitoring
docker compose stop                   # 중지 (DB 자료는 볼륨에 남음)
docker compose up -d --pull never     # 다시 시작
```

## 6. LLM 설정

새 DB에는 LLM 프로필이 없습니다. 대시보드에서 **System → Settings**로 들어가 등록합니다.

- 기존 서버가 쓰던 모델은 llama.cpp(OpenAI 호환) `http://100.119.60.112:8002/v1`입니다. 이 주소는 **Tailscale 망 안에서만** 열립니다. 이 PC를 Tailscale에 등록하고 같은 tailnet에 연결해야 쓸 수 있습니다.
- 다른 OpenAI/Anthropic 키를 쓰려면 화면에서 입력하거나 `.env`의 `OPENAI_API_KEY` 또는 `ANTHROPIC_API_KEY`에 넣고 `docker compose up -d`로 다시 띄웁니다.

## 7. 모니터링 수집기

`monitoring` 컨테이너가 매일 **07:00 (Asia/Seoul)** 에 `config/kblife-assessment.json`의 승인된 8개 호스트로 HTTPS HEAD 요청을 1회씩 보냅니다. 결과는 대시보드 상단에 표시됩니다.

- 놓친 07:00 일정은 소급 실행하지 않습니다. 운영자가 요청한 경우에만 즉시 실행합니다.
  ```bash
  docker compose exec -T monitoring python scripts/kblife_monitoring_runner.py --once
  ```
- **기존 Linux 서버와 동시에 돌리지 마세요.** 같은 대상에 하루 두 번 요청이 나갑니다. 이 PC로 운영을 옮기는 게 아니라면 `docker compose stop monitoring`으로 꺼 둡니다.
- 점검 범위와 규칙은 루트의 `AGENTS.md`, `docs/kblife-evidence-operations.md`를 따릅니다.

## 8. Python 운영 스크립트

저장소 루트에서 실행합니다. 외부 의존성은 없고 Python 3.12.3을 씁니다.

```bash
cd ~/kblife-white-hacking-artex
uv sync --locked
uv run --locked python -m unittest discover -s tests -v
```

현재 61개 중 `test_security_advisor.PublicProbeTest.test_head_only_redirect_not_followed_and_sensitive_headers_not_saved` 1개가 실패합니다. 원래 Linux 서버에서도 똑같이 실패하는 기존 결함이며, 이번 설치와는 관계없습니다.

## 9. (선택) 기존 서버 DB 가져오기

기존 서버의 작업·LLM 프로필을 이어 쓰려면 DB 덤프를 **보안 경로로** 옮겨 복원합니다. 덤프는 GitHub에 올리지 않습니다. 반드시 **빈 새 DB에만** 복원하세요.

```bash
# 기존 서버에서 (artex 중지 후)
docker exec kblife-artex-postgres-1 sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > artex.dump

# 새 PC — artex 를 띄우기 전, postgres 만 띄운 상태에서
cd ~/kblife-white-hacking-artex/artex-global
docker compose up -d postgres
docker compose exec -T postgres sh -c 'pg_restore --exit-on-error --no-owner --no-acl -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < /path/to/artex.dump
docker compose up -d --pull never
```

복원하면 관리자 비밀번호는 DB에 저장된 **기존 서버의 비밀번호**가 됩니다. 새 `.env`의 `ARTEX_ADMIN_PASSWORD`로 바꾸려면 `artex-global/reset-password.sh`를 실행합니다(`--help`로 사용법 확인).

## 10. 소스를 바꾼 뒤 다시 반영하기

```bash
cd ~/kblife-white-hacking-artex
git pull
cd artex-global
# 4단계 (1)~(4) 를 다시 실행한 뒤
docker compose up -d --pull never
```

`scripts/`와 `config/`만 바뀌었다면 빌드 없이 `docker compose restart monitoring`이면 됩니다. 이 두 폴더는 컨테이너에 그대로 연결되어 있습니다.

## 11. 이 가이드에 포함하지 않은 것

| 항목 | 이유 |
|---|---|
| `evidence` 서비스 (Playwright 증적 수집) | 별도 바이너리 `evidence-ingest`와 전용 이미지가 필요합니다. `scripts/build_evidence_release.sh`를 참고하되, 안에 적힌 Go 경로(`/home/kblife-ai/sdk/...`)를 이 PC에 맞게 고쳐야 합니다. |
| `codex-cli` 서비스 | OpenAI Codex 실행 파일(약 285MB)이 필요한데, GitHub 파일 크기 한도(100MB)를 넘어 저장소에 넣지 않았습니다. |
| 일일 보고서·메일 timer (`config/systemd/`) | OpenAI 키(`.local-state/openai-api-key`)와 메일 로그인이 따로 필요합니다. 또 기존 서버와 중복 발송될 위험이 있습니다. 운영을 옮길 때만 `docs/artex-deployment-migration.md`의 이관 절차를 따르세요. WSL Ubuntu는 systemd를 지원하므로 같은 방식으로 설치할 수 있습니다. |

## 12. 문제 해결

| 증상 | 조치 |
|---|---|
| `artex`가 계속 재시작하고 로그에 `jwt key` 오류 | `artex-global/.secrets/jwt.key`가 폴더로 생겼는지 확인합니다. 폴더면 지우고 3단계 (2)를 다시 한 뒤 `docker compose up -d --force-recreate artex`를 실행합니다. |
| `POSTGRES_PASSWORD 를 설정하세요` 오류 | `.env`가 `artex-global/` 안에 있는지, 값이 비어 있지 않은지 확인합니다. |
| 8787 포트 사용 중 | Windows에서 다른 프로그램이 8787을 쓰고 있습니다. 그 프로그램을 끄거나 `docker-compose.yml`의 포트를 바꿉니다. |
| `monitoring`이 계속 `unhealthy` | `.local-state/monitoring` 폴더의 소유자가 현재 사용자(uid 1000)인지 확인합니다 (`ls -ld ../.local-state/monitoring`). |
| `start.sh: not found` 또는 `\r` 오류 | `/mnt/c` 아래에 clone했거나 Windows Git으로 clone한 경우입니다. 2단계대로 WSL 홈에 다시 clone합니다. |
| 웹 빌드 중 메모리 부족으로 종료 | Docker Desktop → Resources에서 메모리를 늘립니다. |
