#!/usr/bin/env bash
# Dev only: run the general agent with a local browser against a private local world
# on :8790/:8791. Never used for reported scores. Usage: bayline_local.sh TASK
set -euo pipefail
task="${1:?task}"
repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
work="${BAYLINE_WORK:-$HOME/Documents/Codex/2026-12-13/i-x20/work}"
out="$repo/artifacts/bayline/local-test"; mkdir -p "$out"
lsof -nP -tiTCP:8790 -sTCP:LISTEN | xargs -r kill 2>/dev/null || true
for _ in $(seq 1 20); do lsof -nP -tiTCP:8790 -sTCP:LISTEN >/dev/null || break; perl -e 'select(undef,undef,undef,0.3)'; done
(cd "$work/.." && exec nohup "$work/harbor-runtime/bin/python" -B "$repo/evals/bayline/serve_hosted_world.py" \
  --bench-dir "$work/personal-agent-bench" --traceroot-harbor-dir "$work/traceroot-harbor" \
  --task "$task" --port 8790 --control-port 8791) > "$out/world.log" 2>&1 < /dev/null &
for _ in $(seq 1 30); do curl -fsS -m 2 http://127.0.0.1:8790/__health >/dev/null 2>&1 && break; perl -e 'select(undef,undef,undef,0.5)'; done
set -a; source "$repo/.env"; set +a
unset NOTTE_CDP_URL
export BAYLINE_BROWSER_BACKEND=local HEADLESS=true BAYLINE_BASE_URL=http://127.0.0.1:8790
export BAYLINE_WORKSPACE="$work/personal-agent-bench/tasks/$task/environment/workspace"
rm -rf "$out/$task"
(cd "$repo" && uv run -q python -m personal_agent.bayline_agent \
  --instruction-file "$work/personal-agent-bench/tasks/$task/instruction.md" \
  --artifact-dir "$out/$task" 2>&1 | grep -v 'takes precedence' | tail -3 | cut -c1-500)
echo "GRADE $(curl -s http://127.0.0.1:8791/__grade | tr -d '\n ')"
