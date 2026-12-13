#!/usr/bin/env bash
# One hosted Bayline trial: worker in smol Cloud, browser on Notte, official grader.
# Usage: bash scripts/bayline_trial.sh TASK {baseline|candidate|strategy} [job-prefix]
# Last line of stdout is the job directory.
set -euo pipefail
umask 077
task="${1:?task id}"; flow="${2:?baseline or candidate}"; prefix="${3:-trial}"
repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
work="${BAYLINE_WORK:-$HOME/Documents/Codex/2026-12-13/i-x20/work}"
state="$repo/artifacts/bayline"
export BAYLINE_CONTROL_PORT=$((8789 + 10 * ${BAYLINE_LANE:-0}))
py="$work/harbor-runtime/bin/python"
set -a; source "$repo/.env"; set +a

base_url="$(bash "$repo/scripts/bayline_world.sh" "$task" | tail -1)" || base_url=""
[[ "$base_url" == https://* ]] || { echo "no public world URL for $task; not starting a trial" >&2; exit 1; }
export BAYLINE_BASE_URL="$base_url"
# Cold start: wait until the public URL answers /__health before the agent's first page load.
for _ in $(seq 1 30); do
  curl -fsS -m 5 -H 'X-Pinggy-No-Screen: 1' "$BAYLINE_BASE_URL/__health" >/dev/null 2>&1 && break
  perl -e 'select(undef,undef,undef,1)'
done
# flow "strategy" lets BAYLINE_STRATEGY (JSON) decide, as the improvement loop does.
if [[ "$flow" == strategy ]]; then unset BAYLINE_CANCEL_FLOW; else export BAYLINE_CANCEL_FLOW="$flow"; fi
export BAYLINE_PROJECT_ROOT="$repo" BAYLINE_WORKER_ROOT="$repo"
export PYTHONPATH="$repo/evals/bayline"
# Prefer the deployed Notte Function. Set BAYLINE_NOTTE_FUNCTION_ID= (empty) to force the browser.
if [[ -z "${BAYLINE_NOTTE_FUNCTION_ID+x}" && -f "$repo/notte_functions/function.json" ]]; then
  export BAYLINE_NOTTE_FUNCTION_ID="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["function_id"])' "$repo/notte_functions/function.json")"
fi
curl -fsS -m 10 -X POST -o /dev/null http://127.0.0.1:$BAYLINE_CONTROL_PORT/__reset

hosted="$state/hosted/$task"
[[ -d "$hosted" ]] || "$py" "$repo/evals/bayline/hosted_task.py" \
  --bench-dir "$work/personal-agent-bench" --out "$hosted" --task "$task"

# BAYLINE_BROWSER_BACKEND=local puts Chromium inside the sandbox. Fast-feedback only:
# submission evidence always comes from Notte runs. Local jobs are named "...-local-...".
backend="${BAYLINE_BROWSER_BACKEND:-notte}"
if [[ "$backend" == local ]]; then
  export HEADLESS=true
  unset NOTTE_CDP_URL NOTTE_SESSION_ID NOTTE_VIEWER_URL BAYLINE_NOTTE_FUNCTION_ID
else
session_file="$(mktemp -t notte-session)"
  notte() { (cd "$repo" && uv run -q python - "$session_file" "$@" >&2); }
  stop_session() {
    [[ -s "$session_file" ]] && notte <<'PY' || true
import json, os, sys
from notte_sdk import NotteClient
NotteClient(api_key=os.environ["NOTTE_API_KEY"]).sessions.stop(session_id=json.load(open(sys.argv[1]))["session_id"])
PY
    rm -f "$session_file"
  }
  trap stop_session EXIT
  notte <<'PY'
import json, os, sys
from notte_sdk import NotteClient
client = NotteClient(api_key=os.environ["NOTTE_API_KEY"])
sess = client.sessions.start(headless=True)
dbg = client.sessions.debug_info(session_id=sess.session_id)
json.dump({"session_id": sess.session_id, "cdp_url": dbg.ws.cdp, "viewer_url": dbg.debug_url},
          open(sys.argv[1], "w"))
PY
  field() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])' "$session_file" "$1"; }
  export NOTTE_SESSION_ID="$(field session_id)" NOTTE_VIEWER_URL="$(field viewer_url)" NOTTE_CDP_URL="$(field cdp_url)"

fi

job="$prefix-$task-$flow-$backend-$(date +%H%M%S)"
"$py" "$work/harbor-preflight/harbor_cli.py" run -p "$hosted" -e smol --ek target=cloud \
  -a harbor_agent:BaylineCancellationAgent --verifier harbor_verifier:HostedBaylineVerifier \
  -k 1 -n 1 -o "$state/jobs" --job-name "$job" -y 2>&1 \
  | sed -E 's#wss?://[^[:space:]"]+#<cdp-url>#g' | grep -E 'Reward|Exception|Error|runtime' >&2 || true
echo "$state/jobs/$job"
