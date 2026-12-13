#!/usr/bin/env bash
# Run the agent inside a smol machine (isolated microVM, own kernel).
#
#   bash scripts/smol_run.sh          # full run, needs NOTTE_API_KEY
#   CHECK_ONLY=1 bash scripts/smol_run.sh   # boot, copy, install, reach the world
#
# The API key is injected with --secret-env, so it is never stored in the
# machine's configuration or disk — the VM can use it but cannot read it.
set -euo pipefail
cd "$(dirname "$0")/.."

MACHINE="${MACHINE:-pa-sandbox}"
IMAGE="${IMAGE:-python:3.12-alpine}"
PORT="${PORT:-8787}"

HOST_IP="$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || echo 127.0.0.1)"
echo "host world: http://$HOST_IP:$PORT"

if ! curl -fsS "http://127.0.0.1:$PORT/healthz" >/dev/null 2>&1; then
  echo "starting the world on 0.0.0.0:$PORT"
  uv run python -m uvicorn mockworld.app:app --host 0.0.0.0 --port "$PORT" \
    --log-level warning >/dev/null 2>&1 &
  WORLD_PID=$!
  trap 'kill $WORLD_PID 2>/dev/null || true' EXIT
  for _ in $(seq 1 40); do
    curl -fsS "http://127.0.0.1:$PORT/healthz" >/dev/null 2>&1 && break
    sleep 0.25
  done
fi

smolvm machine rm --name "$MACHINE" --force >/dev/null 2>&1 || true
smolvm machine create --net --image "$IMAGE" --name "$MACHINE" >/dev/null
smolvm machine start --name "$MACHINE"
echo "machine $MACHINE is up"

smolvm machine exec --name "$MACHINE" -- mkdir -p /workspace
smolvm machine cp ./src "$MACHINE":/workspace/src
smolvm machine cp ./scripts/guest_demo.py "$MACHINE":/workspace/guest_demo.py
smolvm machine cp ./evals "$MACHINE":/workspace/evals

echo "installing the agent's dependencies in the guest"
smolvm machine exec --name "$MACHINE" --timeout 10m -- \
  pip install --quiet --no-cache-dir playwright notte-sdk python-dotenv traceroot

ENVARGS=(-e "WORLD_BASE_URL=http://$HOST_IP:$PORT" -e "BROWSER_BACKEND=notte" -e "HEADLESS=true")

CMD=(smolvm machine exec --name "$MACHINE" --workdir /workspace --timeout 10m "${ENVARGS[@]}")
if [ -n "${NOTTE_API_KEY:-}" ]; then
  CMD+=(--secret-env NOTTE_API_KEY=NOTTE_API_KEY)
else
  CMD+=(-e "CHECK_ONLY=1")
fi
if [ -n "${TRACEROOT_API_KEY:-}" ]; then
  CMD+=(--secret-env TRACEROOT_API_KEY=TRACEROOT_API_KEY)
fi
CMD+=(-- python guest_demo.py)

"${CMD[@]}"

echo
echo "sandbox is $MACHINE — inspect with: smolvm machine shell --name $MACHINE"
echo "delete it with: smolvm machine delete --name $MACHINE --force"
