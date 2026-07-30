#!/usr/bin/env bash
set -euo pipefail
exec uvicorn main:app --host 0.0.0.0 --port "${API_PORT:-8000}" --reload
