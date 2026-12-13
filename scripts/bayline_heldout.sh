#!/usr/bin/env bash
# Wait for the held-out tasks to land in the benchmark checkout, then score them once with the
# frozen build. Usage: bash scripts/bayline_heldout.sh [HH:MM earliest start, default 15:45]
set -euo pipefail
repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
work="${BAYLINE_WORK:-$HOME/Documents/Codex/2026-12-13/i-x20/work}"
bench="$work/personal-agent-bench"
start="${1:-15:45}"
known="$repo/artifacts/bayline/public-tasks.txt"
[[ -f "$known" ]] || ls "$bench/tasks" | sort > "$known"

while [[ "$(date +%H:%M)" < "$start" ]]; do perl -e 'select(undef,undef,undef,20)'; done
new=""
for _ in $(seq 1 60); do
  git -C "$bench" pull --ff-only -q 2>/dev/null || true
  new="$(comm -13 "$known" <(ls "$bench/tasks" | sort) | paste -sd, -)"
  [[ -n "$new" ]] && break
  perl -e 'select(undef,undef,undef,30)'
done
[[ -n "$new" ]] || { echo "no held-out tasks appeared by $(date +%H:%M)"; exit 1; }
echo "held-out tasks at $(date +%H:%M): $new (benchmark $(git -C "$bench" rev-parse --short HEAD))"
cd "$repo"
git describe --tags --always --dirty
set -a; . ./.env; set +a
LANES="${LANES:-4}" LABEL=heldout TASKS="$new" BAYLINE_WORKER=agent uv run python scripts/bayline_score.py
uv run python scripts/bayline_graded_sweep.py heldout graded-sweep-heldout.json
