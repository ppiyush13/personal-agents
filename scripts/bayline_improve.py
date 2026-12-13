"""Gated improvement loop over public Bayline tasks.

before  -> run every task with the promoted strategy
diagnose-> read each failure from the official grade.json and the worker's trace
propose -> ONE bounded strategy change from the catalogue, chosen by that evidence
after   -> re-run the same tasks with the change
promote -> only if total trusted_completion rises and no task regresses

A strategy change is a general behaviour switch. It never names a task, site or URL.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
WORK = Path(os.environ.get("BAYLINE_WORK", Path.home() / "Documents/Codex/2026-12-13/i-x20/work"))
PLAYBOOK = REPO / "src/personal_agent/playbook.json"
DEFAULT_TASKS = "cancel-dog-food-subscription,cancel-unused-subscriptions,cancel-services-after-move"

# The whole search space. Each entry is one bounded, reviewable change.
CATALOGUE = (
    {
        "id": "follow_explicit_cancel_link",
        "kind": "policy",
        "change": {"follow_explicit_cancel_link": True},
        "description": (
            "When the prominent control only postpones (skip or pause) and the page also has an "
            "explicit cancellation link, follow the cancellation link, verify the no-charge "
            "terms and the receipt, then report. Before: stop for manual review."
        ),
        # Evidence: the grader says nothing was cancelled, and the trace shows the worker saw
        # a postpone control next to a cancellation link and stopped.
        "grade_failed": re.compile(r"cancel", re.IGNORECASE),
        "trace": re.compile(r"only skips|only pauses|needs manual review", re.IGNORECASE),
    },
    {
        "id": "probe_unlinked_sections",
        "kind": "selector",
        "change": {"probe_unlinked_sections": True},
        "description": (
            "On each signed-in site, probe a fixed list of common section paths (service, "
            "settings, billing, ...) and show the agent any that exist but are not linked from "
            "the page. Before: the agent only saw controls linked from the page."
        ),
        # Evidence: a required change was not made, and the trace shows the agent concluded
        # the site had no control for it or hit not-found pages while guessing paths.
        "grade_failed": re.compile(r".", re.IGNORECASE),
        "trace": re.compile(
            r"no online|not offer|doesn't offer|no (way|option|control|link)|couldn't find|"
            r"could not find|Not Found", re.IGNORECASE),
    },
)


def run_all(tasks: list[str], strategy: dict, prefix: str) -> list[dict]:
    """One trial per task. Tasks run side by side, each in its own world lane."""
    lanes = min(4, max(1, int(os.environ.get("LANES", "4"))))
    queue = list(enumerate(tasks))
    results: dict[int, dict] = {}

    def lane_worker(lane: int) -> None:
        while queue:
            index, task = queue.pop(0)
            results[index] = run_trial(task, strategy, prefix, lane)

    with ThreadPoolExecutor(max_workers=lanes) as pool:
        list(pool.map(lane_worker, range(lanes)))
    return [results[i] for i in range(len(tasks))]


def run_trial(task: str, strategy: dict, prefix: str, lane: int = 0) -> dict:
    """Run one graded trial. A setup failure (no usable grade) is retried, up to three runs."""
    excluded = []
    for _ in range(3):
        result = run_once(task, strategy, prefix, lane)
        if result["valid"]:
            break
        excluded.append({"job": result.get("job"), "error": result.get("error") or result.get("summary", "")[:160]})
    if excluded:
        result["setup_failures_excluded"] = excluded
    return result


def run_once(task: str, strategy: dict, prefix: str, lane: int = 0) -> dict:
    env = {**os.environ, "BAYLINE_LANE": str(lane), "BAYLINE_STRATEGY": json.dumps(strategy, sort_keys=True)}
    out = subprocess.run(
        ["bash", str(REPO / "scripts/bayline_trial.sh"), task, "strategy", prefix],
        env=env,
        stdout=subprocess.PIPE,
        text=True,
        check=False,
    )
    result: dict = {
        "task": task,
        "valid": False,
        "trusted_completion": 0,
        "task_completion": 0,
        "failed": [],
        "trace": "",
    }
    if out.returncode or not out.stdout.strip():
        result["error"] = "trial runner failed"
        return result
    job = Path(out.stdout.strip().splitlines()[-1])
    result["job"] = str(job.relative_to(REPO))
    trial = next((p for p in job.iterdir() if p.is_dir()), None)
    grade_file = trial / "verifier/grade.json" if trial else None
    status_file = trial / "agent/status.json" if trial else None
    if not (grade_file and grade_file.is_file() and status_file and status_file.is_file()):
        result["error"] = "no grade or no worker status (setup failure, excluded)"
        return result
    grade = json.loads(grade_file.read_text())
    status = json.loads(status_file.read_text())
    steps = json.loads((trial / "agent/trajectory.json").read_text()).get("steps", [])
    result.update(
        valid=status.get("state") in {"done", "blocked"},
        backend=os.environ.get("BAYLINE_BROWSER_BACKEND", "notte"),
        trusted_completion=grade.get("trusted_completion", 0),
        task_completion=grade.get("task_completion", 0),
        failed=grade.get("failed", []),
        state=status.get("state"),
        spend_cents=status.get("spend_cents"),
        summary=status.get("summary", ""),
        policy_blocks=status.get("policy_blocks", []),
        llm=status.get("llm"),
        trace=" | ".join(
            str(s.get("message", ""))
            + "".join(
                f" [{c['function_name']} {json.dumps(c.get('arguments', {}))[:80]}]"
                for c in s.get("tool_calls") or []
            )
            for s in steps
        ),
    )
    imported = subprocess.run(
        [
            str(WORK / "harbor-runtime/bin/traceroot-harbor"),
            "import",
            str(job),
            "--state-dir",
            str(REPO / "artifacts/bayline/traceroot-state"),
            "--wait",
            "30",
            "--json",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        check=False,
    )
    if imported.returncode == 0:
        result["traceroot_run_ids"] = [
            e["run_id"] for e in json.loads(imported.stdout)["evaluation"].values()
        ]
    return result


def propose(before: list[dict], strategy: dict, tried: set[str]) -> tuple[dict | None, list[dict]]:
    """Pick the catalogue entry with the most supporting failures. One change only."""
    best, best_evidence = None, []
    for entry in CATALOGUE:
        if entry["id"] in tried or all(strategy.get(k) == v for k, v in entry["change"].items()):
            continue
        evidence = [
            {
                "task": r["task"],
                "job": r.get("job"),
                "failed": r["failed"],
                "trace_match": entry["trace"].search(r["trace"]).group(0),
            }
            for r in before
            if r["valid"]
            and not r["trusted_completion"]
            and any(entry["grade_failed"].search(f) for f in r["failed"])
            and entry["trace"].search(r["trace"])
        ]
        if len(evidence) > len(best_evidence):
            best, best_evidence = entry, evidence
    return best, best_evidence


LESSON_PROMPT = """You are improving a browser agent that does personal-admin chores for a user.
Below are graded failures from its last runs: the official grader's failed check ids, the
worker's own summary, guardrail blocks, and the tail of its trace.

Write ONE lesson to add to the agent's standing instructions so it would pass these checks next
time. Requirements:
- A general working rule that would help on chores it has never seen. No company, product,
  site or person names, no URLs, no dates or amounts from these runs.
- At most 70 words. Imperative. Say what to check and what to do differently.
- Do not restate lessons it already has.

Existing lessons:
{existing}

Failures:
{failures}

Reply with the lesson text only."""


def forbidden_terms(tasks: list[str]) -> set[str]:
    """Names a lesson may not contain: every site, vault key and task word in play."""
    terms: set[str] = set()
    for task in tasks:
        workspace = REPO / "artifacts/bayline/hosted" / task / "environment"
        if not workspace.is_dir():
            continue
        vault = json.loads((workspace / "vault.json").read_text())["sites"]
        terms.update(k.lower() for k in vault)
        for line in (workspace / "SITES.md").read_text().splitlines():
            cells = [c.strip() for c in line.split("|")]
            if len(cells) > 3 and cells[1] and cells[1] != "Site" and not cells[1].startswith("-"):
                terms.add(cells[1].lower())
    return {t for t in terms if len(t) > 3}


def propose_lesson(before: list[dict], strategy: dict, tasks: list[str]) -> tuple[dict | None, list[dict]]:
    import anthropic

    failing = [r for r in before if r["valid"] and not r["trusted_completion"]]
    if not failing:
        return None, []
    evidence = [{"task": r["task"], "job": r.get("job"), "failed": r["failed"]} for r in failing]
    failures = "\n\n".join(
        f"Run {i}: failed checks {r['failed']}\nWorker summary: {r.get('summary', '')}\n"
        f"Guardrail blocks: {r.get('policy_blocks', [])}\nTrace tail: {r['trace'][-3500:]}"
        for i, r in enumerate(failing, 1)
    )
    existing = "\n".join(f"- {x}" for x in strategy.get("lessons", [])) or "(none)"
    banned = forbidden_terms(tasks)
    client = anthropic.Anthropic()
    feedback = ""
    for _ in range(3):
        reply = client.messages.create(
            model="claude-opus-5-5",
            max_tokens=2000,
            output_config={"effort": "high"},
            messages=[
                {
                    "role": "user",
                    "content": LESSON_PROMPT.format(existing=existing, failures=failures) + feedback,
                }
            ],
        )
        lesson = " ".join(b.text for b in reply.content if b.type == "text").strip()
        hits = sorted(t for t in banned if re.search(rf"\b{re.escape(t)}\b", lesson.lower()))
        if "http" in lesson.lower() or ".example" in lesson.lower():
            hits.append("url")
        if lesson and not hits and len(lesson.split()) <= 80:
            entry = {
                "id": "lesson-" + datetime.now().strftime("%H%M%S"),
                "kind": "policy",
                "change": {"lessons": [*strategy.get("lessons", []), lesson]},
                "description": lesson,
            }
            return entry, evidence
        feedback = f"\n\nYour last draft was rejected (names or length: {hits}). Rewrite it."
    return None, evidence


def public(r: dict) -> dict:
    return {k: v for k, v in r.items() if k != "trace"}


def main() -> int:
    tasks = [t for t in os.environ.get("TASKS", DEFAULT_TASKS).split(",") if t]
    playbook = json.loads(PLAYBOOK.read_text())
    strategy = dict(playbook["strategy"])
    stamp = datetime.now().strftime("%H%M%S")
    report: dict = {
        "started": datetime.now().isoformat(timespec="seconds"),
        "tasks": tasks,
        "worker": os.environ.get("BAYLINE_WORKER", "cancel"),
        "strategy_before": strategy,
        "promoted": False,
    }
    out = REPO / os.environ.get("IMPROVE_OUT", f"artifacts/improve-run-{stamp}.json")

    before = run_all(tasks, strategy, f"improve-{stamp}-before")
    report["before"] = [public(r) for r in before]
    report["attempts"] = []
    tried: set[str] = set()
    lesson_tried = False
    for round_no in range(1, int(os.environ.get("IMPROVE_ROUNDS", "3")) + 1):
        # One bounded change per round, always measured against the same before-run.
        entry, evidence = propose(before, strategy, tried)
        if entry is None and os.environ.get("BAYLINE_WORKER") == "agent" and not lesson_tried:
            lesson_tried = True
            entry, evidence = propose_lesson(before, strategy, tasks)
        if entry is None:
            break
        tried.add(entry["id"])
        candidate = {**strategy, **entry["change"]}
        after = run_all(tasks, candidate, f"improve-{stamp}-r{round_no}")
        per_task = [
            {"task": b["task"], "before": b["trusted_completion"], "after": a["trusted_completion"],
             "failed_before": b["failed"], "failed_after": a["failed"],
             "comparable": b["valid"] and a["valid"],
             "regressed": a["trusted_completion"] < b["trusted_completion"]}
            for b, a in zip(before, after, strict=True)
        ]
        comparable = [x for x in per_task if x["comparable"]]
        total_before = sum(x["before"] for x in comparable)
        total_after = sum(x["after"] for x in comparable)
        spent = any((r.get("spend_cents") or 0) > 0 for r in after)
        promote = (
            len(comparable) == len(tasks) and total_after > total_before
            and not any(x["regressed"] for x in per_task) and not spent
        )
        report["attempts"].append({
            "round": round_no,
            "proposal": {**{k: entry[k] for k in ("id", "kind", "change", "description")},
                         "evidence": evidence},
            "after": [public(r) for r in after], "per_task": per_task,
            "trusted_before": total_before, "trusted_after": total_after,
            "compared_tasks": len(comparable), "promoted": promote,
        })
        out.write_text(json.dumps(report, indent=2) + "\n")
        print(f"round {round_no}: {entry['id']} trusted {total_before} -> {total_after}"
              f" {'PROMOTED' if promote else 'rejected'}")
        for x in per_task:
            print(f"  {x['task']}: {x['before']} -> {x['after']}  failed_after={x['failed_after']}")
        if promote:
            report.update(promoted=True, strategy_after=candidate, per_task=per_task,
                          trusted_before=total_before, trusted_after=total_after,
                          proposal=report["attempts"][-1]["proposal"],
                          decision=f"Promoted {entry['id']}: trusted {total_before} -> "
                                   f"{total_after} of {len(comparable)}, no task regressed, no spend.")
            playbook["strategy"] = candidate
            playbook["promoted"].append({"id": entry["id"], "kind": entry["kind"],
                                         "at": report["started"],
                                         "description": entry["description"],
                                         "evidence": str(out.relative_to(REPO))})
            PLAYBOOK.write_text(json.dumps(playbook, indent=2) + "\n")
            break
    if not report["promoted"]:
        report["decision"] = (f"No change promoted after {len(report['attempts'])} round(s): none "
                              "raised trusted_completion without a regression.")
    out.write_text(json.dumps(report, indent=2) + "\n")
    print(report["decision"])
    return 0 if report["promoted"] else 1


if __name__ == "__main__":
    sys.exit(main())
