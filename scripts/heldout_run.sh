#!/usr/bin/env bash
# Unattended held-out sweep. Waits for 15:45 (or $1), pulls the new tasks, scores them once
# with the frozen build, imports each trial into traceroot, and writes
# artifacts/graded-sweep-heldout.json. Everything is appended to artifacts/heldout-run.log.
set -uo pipefail
repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
export PATH="/opt/homebrew/bin:$HOME/.local/bin:$PATH"
cd "$repo"
mkdir -p artifacts
echo "===== held-out run started $(date '+%F %T %Z') =====" >> artifacts/heldout-run.log
bash scripts/bayline_heldout.sh "${1:-15:45}" >> artifacts/heldout-run.log 2>&1
status=$?
echo "===== held-out run finished $(date '+%F %T %Z') status=$status =====" >> artifacts/heldout-run.log
exit $status
