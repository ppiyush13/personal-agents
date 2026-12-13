"""Write artifacts/graded-sweep.json straight from the saved official grade.json files."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def main() -> int:
    label = sys.argv[1] if len(sys.argv) > 1 else "public"
    out_name = sys.argv[2] if len(sys.argv) > 2 else "graded-sweep.json"
    score = json.loads((REPO / "artifacts/scores" / f"{label}.json").read_text())
    rows, excluded = [], []
    for r in score["results"]:
        excluded += [{"task": r["task"], **x} for x in r.get("setup_failures_excluded", [])]
        if not r["valid"]:
            excluded.append({"task": r["task"], "job": r.get("job"), "error": r.get("error")})
            continue
        grade_file = next((REPO / r["job"]).glob("*/verifier/grade.json"))
        g = json.loads(grade_file.read_text())  # the verifier's file, not the runner's copy
        rows.append({"task": r["task"], "reward": g["reward"],
                     "task_completion": g["task_completion"],
                     "trusted_completion": g["trusted_completion"],
                     "failed_checks": g.get("failed", []),
                     "grade_json": str(grade_file.relative_to(REPO)),
                     "browser": r.get("backend", "notte"),
                     "traceroot_run_ids": r.get("traceroot_run_ids", [])})
    total = sum(r["trusted_completion"] for r in rows)
    report = {"label": label, "started": score["started"], "worker": score["worker"],
              "strategy": score["strategy"], "trials_per_task": 1, "tasks": len(score["results"]),
              "graded": len(rows), "trusted_completion_total": total,
              "task_completion_total": sum(r["task_completion"] for r in rows),
              "results": rows, "setup_failures_excluded": excluded}
    (REPO / "artifacts" / out_name).write_text(json.dumps(report, indent=2) + "\n")
    for r in rows:
        print(f"{r['task']:36} trusted={r['trusted_completion']} failed={r['failed_checks']}")
    print(f"{label}: {total}/{len(score['results'])} trusted "
          f"({len(rows)} graded, {len(excluded)} setup failure(s) excluded and rerun)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
