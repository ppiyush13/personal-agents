#!/usr/bin/env bash
# Ensure the official hosted Bayline world serves TASK on :8788 (private control :8789)
# behind a public tunnel. Prints the public base URL on the last line.
# BAYLINE_LANE=n (default 0) gives an independent world on ports +10n with its own tunnel,
# so trials for different tasks can run side by side.
set -euo pipefail
task="${1:-cancel-dog-food-subscription}"
repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
work="${BAYLINE_WORK:-$HOME/Documents/Codex/2026-12-13/i-x20/work}"
lane="${BAYLINE_LANE:-0}"
port=$((8788 + 10 * lane)); control=$((8789 + 10 * lane))
state="$repo/artifacts/bayline"
[[ "$lane" == 0 ]] || state="$state/lane-$lane"
mkdir -p "$state"
[[ -f "$state/pinggy-hosts" ]] || cp "$repo/artifacts/bayline/pinggy-hosts" "$state/pinggy-hosts" 2>/dev/null || true
health() { curl -fsS -m "${2:-5}" -H 'X-Pinggy-No-Screen: 1' "$1/__health" 2>/dev/null; }
wait_for() { for _ in $(seq 1 240); do "$@" && return 0; perl -e 'select(undef,undef,undef,0.7)'; done; return 1; }

current="$(health http://127.0.0.1:$port | python3 -c 'import json,sys; print(json.load(sys.stdin).get("task",""))' 2>/dev/null || true)"
if [[ "$current" != "$task" ]]; then
  lsof -nP -tiTCP:$port -sTCP:LISTEN | xargs -r kill 2>/dev/null || true
  wait_for bash -c "! lsof -nP -tiTCP:$port -sTCP:LISTEN >/dev/null"
  # Redirect the wrapper too, or a caller reading our stdout waits on it forever.
  (cd "$work/.." && exec nohup "$work/harbor-runtime/bin/python" -B "$repo/evals/bayline/serve_hosted_world.py" \
     --bench-dir "$work/personal-agent-bench" --traceroot-harbor-dir "$work/traceroot-harbor" \
     --task "$task" --port "$port" --control-port "$control") > "$state/world.log" 2>&1 < /dev/null &
  wait_for bash -c "curl -fsS -m 2 http://127.0.0.1:$port/__health 2>/dev/null | grep -q '\"$task\"'" \
    || { echo "world did not start for $task; see $state/world.log" >&2; exit 1; }
fi

url="$(cat "$state/tunnel-url" 2>/dev/null || true)"
if [[ -z "$url" ]] || ! health "$url" 15 >/dev/null; then
  pkill -f "ssh -p 443 -R0:127.0.0.1:$port " 2>/dev/null || true
  pkill -f "cloudflared tunnel --no-autoupdate --url http://127.0.0.1:$port\$" 2>/dev/null || true
  rm -f "$state/tunnel.log"
  if command -v cloudflared >/dev/null 2>&1; then
    # Cloudflare quick tunnel: no hourly expiry, no browser warning page.
    nohup cloudflared tunnel --no-autoupdate --url "http://127.0.0.1:$port" \
      > "$state/tunnel.log" 2>&1 < /dev/null &
    pattern='https://[a-z0-9-]*\.trycloudflare\.com'
  else
    nohup ssh -p 443 -R0:127.0.0.1:$port -o ExitOnForwardFailure=yes -o ServerAliveInterval=20 \
       -o UserKnownHostsFile="$state/pinggy-hosts" -o StrictHostKeyChecking=accept-new \
       -o IdentityAgent=none -o PreferredAuthentications=none a.pinggy.io \
       > "$state/tunnel.log" 2>&1 < /dev/null &
    pattern='https://[a-z0-9.-]*pinggy-free\.link'
  fi
  wait_for grep -aEq "$pattern" "$state/tunnel.log" || { echo "tunnel did not start" >&2; exit 1; }
  url="$(grep -aEo "$pattern" "$state/tunnel.log" | head -1)"
  printf '%s\n' "$url" > "$state/tunnel-url"
fi
# The tunnel must be serving this task's world before a trial starts.
wait_for bash -c "curl -fsS -m 10 -H 'X-Pinggy-No-Screen: 1' '$url/__health' 2>/dev/null | grep -q '\"$task\"'" \
  || { echo "tunnel is not serving $task" >&2; exit 1; }
echo "$url"
