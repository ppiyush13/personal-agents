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
health() { curl -fsS -m "${2:-5}" -H 'X-Pinggy-No-Screen: 1' "$1/__health" 2>/dev/null | grep -q '"ok"'; }
wait_for() { for _ in $(seq 1 240); do "$@" && return 0; perl -e 'select(undef,undef,undef,0.7)'; done; return 1; }

current="$(curl -fsS -m 5 "http://127.0.0.1:$port/__health" 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin).get("task",""))' 2>/dev/null || true)"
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
  pkill -f "cloudflared tunnel --no-autoupdate --url http://127.0.0.1:$port" 2>/dev/null || true
  pkill -f "ssh -R 80:localhost:$port " 2>/dev/null || true
  rm -f "$state/tunnel.log"
  url=""
  # 1. Cloudflare quick tunnels: no account, no warning page, but a shared per-IP quota.
  if command -v cloudflared >/dev/null 2>&1; then
    nohup cloudflared tunnel --no-autoupdate --url "http://127.0.0.1:$port" \
      >> "$state/tunnel.log" 2>&1 < /dev/null &
    for _ in $(seq 1 25); do
      url="$(grep -aEo 'https://[a-z0-9-]*\.trycloudflare\.com' "$state/tunnel.log" | head -1 || true)"
      [[ -n "$url" ]] && break
      grep -aq '429' "$state/tunnel.log" && break
      perl -e 'select(undef,undef,undef,0.7)'
    done
  fi
  # 2. localhost.run: free ssh tunnel, HTTPS, no account. Used when Cloudflare rate-limits us.
  # localhost.run gives one hostname per client, so only lane 0 may use it.
  if [[ "$lane" == 0 ]] && { [[ -z "$url" ]] || ! health "$url" 10 >/dev/null; }; then
    url=""
    nohup ssh -R 80:localhost:"$port" -o StrictHostKeyChecking=accept-new \
      -o ExitOnForwardFailure=yes -o ServerAliveInterval=20 \
      -o UserKnownHostsFile="$state/localhost-run-hosts" \
      -o IdentityAgent=none -o PreferredAuthentications=none nokey@localhost.run \
      >> "$state/tunnel.log" 2>&1 < /dev/null &
    for _ in $(seq 1 40); do
      url="$(grep -aEo 'https://[a-z0-9-]*\.app\.lhr\.life' "$state/tunnel.log" | head -1 || true)"
      [[ -n "$url" ]] && break
      perl -e 'select(undef,undef,undef,0.7)'
    done
  fi
  # 3. Pinggy: last resort; the free tier sometimes serves a warning page.
  if [[ -z "$url" ]] || ! health "$url" 10 >/dev/null; then
    url=""
    nohup ssh -p 443 -R0:127.0.0.1:"$port" -o ExitOnForwardFailure=yes -o ServerAliveInterval=20 \
      -o UserKnownHostsFile="$state/pinggy-hosts" -o StrictHostKeyChecking=accept-new \
      -o IdentityAgent=none -o PreferredAuthentications=none a.pinggy.io \
      >> "$state/tunnel.log" 2>&1 < /dev/null &
    for _ in $(seq 1 40); do
      url="$(grep -aEo 'https://[a-z0-9.-]*pinggy-free\.link' "$state/tunnel.log" | head -1 || true)"
      [[ -n "$url" ]] && break
      perl -e 'select(undef,undef,undef,0.7)'
    done
  fi
  [[ -n "$url" ]] || { echo "no tunnel provider produced a URL" >&2; exit 1; }
  printf '%s\n' "$url" > "$state/tunnel-url"
fi
# The tunnel must be serving this task's world before a trial starts.
wait_for bash -c "curl -fsS -m 10 -H 'X-Pinggy-No-Screen: 1' '$url/__health' 2>/dev/null | grep -q '\"$task\"'" \
  || { echo "tunnel is not serving $task" >&2; exit 1; }
echo "$url"
