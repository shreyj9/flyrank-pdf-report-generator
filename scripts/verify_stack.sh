#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

if [[ ! -f .env ]]; then
  cp .env.example .env
fi

if ! command -v docker >/dev/null 2>&1; then
  echo "Docker is not installed or not on PATH." >&2
  exit 1
fi

docker compose up -d --build

API_PORT="$(awk -F= '$1 == "API_PORT" {print $2}' .env | tail -n1)"
API_PORT="${API_PORT:-8000}"
BASE_URL="http://localhost:${API_PORT}"

for _ in {1..60}; do
  if curl -fsS "$BASE_URL/health" >/dev/null 2>&1; then
    break
  fi
  sleep 2
done

curl -fsS "$BASE_URL/health" >/dev/null
python3 -m pytest -q
BASE_URL="$BASE_URL" python3 scripts/test_reports.py
docker compose logs worker --no-color > docs/worker-log-proof.txt

echo
echo "PDF report verification passed."
echo "Generated docs/report-job-proof.txt, docs/generated-report-proof.pdf, and docs/worker-log-proof.txt."
