#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if ! command -v uv >/dev/null 2>&1; then
  echo "uv is missing. See the Windows setup instructions in README.md."
  exit 1
fi
if [ ! -f .env ]; then
  cp .env.example .env
fi
uv sync --locked --extra dev
echo "Open http://127.0.0.1:8080 in your browser. Press Ctrl+C to stop."
exec uv run --no-sync uvicorn webhook_lab.main:app --app-dir src --host 127.0.0.1 --port 8080 --no-access-log
