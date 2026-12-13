"""Fold every improvement-loop run into artifacts/improve.json, oldest first."""

from __future__ import annotations

import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def main() -> None:
    art = REPO / "artifacts"
    files = sorted(art.glob("improve-*.json"), key=lambda p: json.loads(p.read_text())["started"])
    iterations = []
    for f in files:
        d = json.loads(f.read_text())
        attempts = d.get("attempts") or (
            [{"round": 1, "proposal": d["proposal"], "per_task": d["per_task"],
              "trusted_before": d["trusted_before"], "trusted_after": d["trusted_after"],
              "promoted": d["promoted"]}] if d.get("proposal") else []
        )
        iterations.append({
            "source": str(f.relative_to(REPO)), "started": d["started"],
            "worker": d.get("worker", "cancel"), "tasks": d["tasks"],
            "strategy_before": d["strategy_before"],
            "before": [{k: r.get(k) for k in ("task", "job", "valid", "trusted_completion",
                                              "task_completion", "failed", "traceroot_run_ids")}
                       for r in d["before"]],
            "attempts": [{
                "round": a["round"], "change_id": a["proposal"]["id"],
                "kind": a["proposal"]["kind"], "description": a["proposal"]["description"],
                "evidence": a["proposal"].get("evidence", []),
                "per_task": [{k: x.get(k) for k in ("task", "before", "after", "regressed",
                                                    "failed_before", "failed_after")}
                             for x in a["per_task"]],
                "after_jobs": [r.get("job") for r in a.get("after", [])],
                "trusted_before": a["trusted_before"], "trusted_after": a["trusted_after"],
                "promoted": a["promoted"],
            } for a in attempts],
            "promoted": d["promoted"], "decision": d["decision"],
        })
    playbook = json.loads((REPO / "src/personal_agent/playbook.json").read_text())
    checks = [json.loads(f.read_text()) for f in sorted(art.glob("regression-check-*.json"))]
    reverted = {c["change_id"] for c in checks if not c["kept"]}
    summary = {
        "gate": "promote only if total trusted_completion rises on the same tasks, no task "
                "regresses, every trial is comparable, and nothing was spent",
        "promoted_changes": [a["change_id"] for it in iterations for a in it["attempts"]
                             if a["promoted"] and a["change_id"] not in reverted],
        "reverted_after_full_sweep": sorted(reverted),
        "kept_after_full_sweep": [m for c in checks if c["kept"] for m in c.get("members", [c["change_id"]])],
        "regression_checks": checks,
        "rejected_changes": [a["change_id"] for it in iterations for a in it["attempts"]
                             if not a["promoted"]],
        "current_strategy": playbook["strategy"],
        "iterations": iterations,
    }
    (art / "improve.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({k: summary[k] for k in ("promoted_changes", "rejected_changes")}))


if __name__ == "__main__":
    main()
