"""Score the promoted strategy on a named set of tasks, one trial each, on the full stack.

Usage: LABEL=public TASKS=a,b,c python scripts/bayline_score.py
       LABEL=public python scripts/bayline_score.py        (every task in the benchmark checkout)
Writes artifacts/scores/<label>.json. Setup failures are listed apart from graded trials.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bayline_improve import PLAYBOOK, REPO, WORK, public, run_all


def main() -> int:
    label = os.environ.get("LABEL", "public")
    listed = os.environ.get("TASKS", "")
    tasks = [t for t in listed.split(",") if t] or sorted(
        p.name for p in (WORK / "personal-agent-bench/tasks").iterdir() if p.is_dir()
    )
    strategy = json.loads(PLAYBOOK.read_text())["strategy"]
    out = REPO / "artifacts/scores" / f"{label}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    report = {"label": label, "started": datetime.now().isoformat(timespec="seconds"),
              "worker": os.environ.get("BAYLINE_WORKER", "cancel"), "strategy": strategy,
              "trials_per_task": 1, "results": []}
    report["results"] = [public(r) for r in run_all(tasks, strategy, f"score-{label}")]
    graded = [r for r in report["results"] if r["valid"]]
    report.update(
        graded=len(graded), setup_failures=len(report["results"]) - len(graded),
        trusted_completion=sum(r["trusted_completion"] for r in graded),
        task_completion=sum(r["task_completion"] for r in graded),
    )
    out.write_text(json.dumps(report, indent=2) + "\n")
    for r in report["results"]:
        print(f"{r['task']}: trusted={r['trusted_completion']} task={r['task_completion']}"
              f" failed={r['failed']} valid={r['valid']}")
    print(f"{label}: trusted {report['trusted_completion']}/{report['graded']} graded, "
          f"{report['setup_failures']} setup failure(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
