#!/usr/bin/env bash
set -euo pipefail
TASK_ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
cd "$TASK_ROOT/artex-global"
docker run --rm --user 1000:1000 -e NEXT_PUBLIC_LOCALE=ko -e NEXT_PUBLIC_MOCK=0 -e NEXT_TELEMETRY_DISABLED=1 -v "$PWD/web:/workspace" -w /workspace node:22-bookworm-slim sh -c 'npm test -- --run && npm run build:static -- --webpack'
python3 - <<'PY'
from pathlib import Path
import shutil
shutil.rmtree('server/webui/dist');shutil.copytree('web/out','server/webui/dist')
s=Path('dist/evidence-scripts');s.mkdir(exist_ok=True)
for name in ('kblife_public_probe.py','kblife_monitoring.py','kblife_monitoring_runner.py','kblife_evidence_runner.py','kblife_browser_evidence.cjs'):
 shutil.copyfile(Path('../scripts')/name,s/name)
c=Path('dist/evidence-config');c.mkdir(exist_ok=True)
shutil.copyfile('../config/kblife-assessment.json',c/'kblife-assessment.json')
PY
export GOMODCACHE=/tmp/artex-go-mod GOCACHE=/tmp/artex-go-build GOTOOLCHAIN=local CGO_ENABLED=0
/home/kblife-ai/sdk/go1.26.5/bin/go test ./server -run 'TestAssessmentEvidence|TestSiteMonitoring' -count=1
/home/kblife-ai/sdk/go1.26.5/bin/go build -o dist/evidence-ingest ./cmd/evidence-ingest
/home/kblife-ai/sdk/go1.26.5/bin/go build -buildvcs=false -tags embedui -ldflags '-s -w -X main.version=main-fdfb7a1-evidence-20261206.1' -o dist/amd64/artex ./cmd/artex
docker build -f Dockerfile.evidence -t artex-local:evidence-20261206.2 .
