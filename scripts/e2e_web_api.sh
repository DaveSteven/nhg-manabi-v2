#!/bin/sh
# API server for the Playwright runs (apps/web). Prepares its own database,
# then serves it. Never writes to the development database.
#   e2e_web_api.sh e2e    synthetic data in `<DB>_pw`
#   e2e_web_api.sh review copy of the dev database in `<DB>_review`
# Requires the local PostgreSQL container and the root .env.
set -eu
MODE="$1"
PORT="$2"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="$ROOT/backend/.venv/bin/python"
set -a
. "$ROOT/.env"
set +a
# Set (even if empty) so backend/.env cannot supply them: no real mail.
export RESEND_API_KEY="" AUTH_MODE="" APP_ENV="development"
if [ "$MODE" = "e2e" ]; then
  export MEDIA_STORAGE_DIR="$ROOT/apps/web/e2e/.artifacts/media"
else
  export MEDIA_STORAGE_DIR="$ROOT/data/v2-media"
fi
cd "$ROOT/backend"
DATABASE_URL="$("$PY" "$ROOT/scripts/e2e_web_prepare.py" "$MODE")"
export DATABASE_URL
exec "$PY" -m uvicorn app.main:app --host 127.0.0.1 --port "$PORT"
