"""Run one chore that was requested in the dashboard chat, on the official stack.

Usage: uv run --env-file .env python scripts/tabby_chat_run.py RUN_ID TASK

The dog-food cancellation goes through the specialist demo (`bayline_demo.py`). Any other
benchmark chore goes through the general agent in smol Cloud with a Notte browser. Either way the
result is the official grade, and Kai gets a WhatsApp message through Photon.
Progress and the final result are written to artifacts/chat/RUN_ID.json for the dashboard.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
OUT = REPO / "artifacts" / "chat"
SPECIALIST_TASK = "cancel-dog-food-subscription"


def write(run_id: str, **fields) -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{run_id}.json"
    state = json.loads(path.read_text()) if path.is_file() else {}
    state.update(fields, updated=time.strftime("%H:%M:%S"))
    path.write_text(json.dumps(state, indent=2) + "\n")
    return state


def specialist(run_id: str) -> dict:
    write(run_id, stage="Specialist worker in smol Cloud, browser on Notte")
    done = subprocess.run([sys.executable, str(REPO / "scripts/bayline_demo.py")], cwd=REPO,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, check=False)
    latest = REPO / "artifacts/demo/latest.json"
    if not latest.is_file() or time.time() - latest.stat().st_mtime > 600:
        return {"passed": False, "error": "the demo run produced no result", "exit": done.returncode}
    s = json.loads(latest.read_text())
    return {
        "passed": bool(s.get("passed")), "grade": s.get("grade"),
        "confirmation": s.get("confirmation"), "spend_cents": s.get("spend_cents"),
        "summary": f"Cancelled the dog food subscription. Confirmation {s.get('confirmation')}.",
        "job": s.get("job"), "notte_session": s.get("notte_session_id"),
        "traceroot_run_ids": s.get("traceroot_run_ids", []),
        "photon": s.get("photon", {}), "via": s.get("cancelled_via"),
    }


def general(run_id: str, task: str) -> dict:
    from personal_agent.photon import send_text

    write(run_id, stage="General agent in smol Cloud, browser on Notte")
    strategy = json.loads((REPO / "src/personal_agent/playbook.json").read_text())["strategy"]
    off = set(json.loads(os.environ.get("TABBY_LESSONS_OFF") or "[]"))
    if off:
        strategy["lessons"] = [x for x in strategy.get("lessons", []) if x not in off]
        for key in list(strategy):
            if key in off and isinstance(strategy[key], bool):
                strategy[key] = False
        write(run_id, lessons_off=len(off), lessons_used=len(strategy["lessons"]))
    env = {**os.environ, "BAYLINE_WORKER": "agent", "BAYLINE_STRATEGY": json.dumps(strategy)}
    done = subprocess.run(["bash", str(REPO / "scripts/bayline_trial.sh"), task, "strategy", "chat"],
                          cwd=REPO, env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          text=True, check=False)
    lines = done.stdout.strip().splitlines()
    job = Path(lines[-1]) if lines else None
    trial = next((p for p in job.iterdir() if p.is_dir()), None) if job and job.is_dir() else None
    grade_file = trial / "verifier/grade.json" if trial else None
    if not grade_file or not grade_file.is_file():
        return {"passed": False, "error": "no official grade was produced (setup failure)"}
    grade = json.loads(grade_file.read_text())
    status_file = trial / "agent/status.json"
    status = json.loads(status_file.read_text()) if status_file.is_file() else {}
    links_file = trial / "verifier/links.json"
    links = json.loads(links_file.read_text()) if links_file.is_file() else {}
    passed = grade.get("trusted_completion") == 1 and not grade.get("failed")
    confirmations = status.get("confirmations") or []
    summary = (status.get("summary") or "")[:400]
    write(run_id, stage="Graded. Sending WhatsApp confirmation")
    text = (f"Tabby: done — {task}." if passed else f"Tabby: could not finish {task}.")
    if confirmations:
        text += f"\nConfirmation {', '.join(confirmations)}."
    text += f"\nOfficial grade {'1/1' if passed else '0/1'}. {summary[:200]}"
    note = send_text(text)
    return {
        "passed": passed, "grade": grade, "confirmation": ", ".join(confirmations) or None,
        "spend_cents": status.get("spend_cents"), "summary": summary,
        "job": str(job.relative_to(REPO)), "notte_session": links.get("notte.session_id"),
        "traceroot_run_ids": [], "photon": note.as_dict(), "via": "general_agent",
    }


def main() -> int:
    run_id, task = sys.argv[1], sys.argv[2]
    write(run_id, task=task, state="running", started=time.strftime("%H:%M:%S"),
          started_epoch=time.time(), stage="Starting the world and the sandbox")
    try:
        result = specialist(run_id) if task == SPECIALIST_TASK else general(run_id, task)
    except Exception as exc:  # noqa: BLE001
        result = {"passed": False, "error": type(exc).__name__}
    write(run_id, state="done", stage="Finished", seconds=round(time.time() - json.loads(
        (OUT / f"{run_id}.json").read_text())["started_epoch"]), **result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
