#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export DATABASE_URL="${TEST_DATABASE_URL:-sqlite:////tmp/madster-test-$$.db}"
export IP_DAILY_LIMIT=10000 GLOBAL_DAILY_LIMIT=10000 AI_MODE=mock
(cd backend && python -m alembic upgrade head && exec python -m uvicorn app.main:app --port 8000) > /tmp/madster-api-$$.log 2>&1 &
backend=$!
(cd frontend && exec npm start -- --hostname 127.0.0.1) > /tmp/madster-web-$$.log 2>&1 &
frontend=$!
trap 'kill "$backend" "$frontend" 2>/dev/null || true' EXIT
for i in $(seq 1 40); do
  if curl -fsS http://localhost:8000/health >/dev/null 2>&1 && curl -fsS http://localhost:3000 >/dev/null 2>&1; then break; fi
  if [ "$i" -eq 40 ]; then cat /tmp/madster-api-$$.log /tmp/madster-web-$$.log; exit 1; fi
  sleep 1
done
cd frontend
npm test
