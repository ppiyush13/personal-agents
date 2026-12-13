#!/usr/bin/env bash
# Prove the whole loop works before you get on stage.
set -euo pipefail
cd "$(dirname "$0")/.."

PORT="${PORT:-8787}"
uv run python -m uvicorn mockworld.app:app --host 127.0.0.1 --port "$PORT" \
  --log-level warning &
WORLD_PID=$!
trap 'kill $WORLD_PID 2>/dev/null || true' EXIT

for _ in $(seq 1 40); do
  if curl -fsS "http://127.0.0.1:$PORT/healthz" >/dev/null 2>&1; then break; fi
  sleep 0.25
done

echo "world up on :$PORT"
curl -fsS "http://127.0.0.1:$PORT/api/state" | head -c 200; echo

echo "-- one chore --"
uv run pa pay bill_pge

echo "-- full demo --"
uv run pa demo
