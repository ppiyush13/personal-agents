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


WORK = Path(os.environ.get("BAYLINE_WORK", Path.home() / "Documents/Codex/2026-12-13/i-x20/work"))
REPLAYS = REPO / "artifacts" / "notte-replays"


def import_trace(job: str | None) -> list[str]:
    """Import the job into TraceRoot and return its evaluation run ids (empty if it fails)."""
    if not job:
        return []
    done = subprocess.run(
        [str(WORK / "harbor-runtime/bin/traceroot-harbor"), "import", str(REPO / job), "--state-dir",
         str(REPO / "artifacts/bayline/traceroot-state"), "--wait", "30", "--json"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, check=False)
    try:
        return [e["run_id"] for e in json.loads(done.stdout)["evaluation"].values()]
    except (ValueError, KeyError, AttributeError):
        return []


def fetch_replay(session_id: str | None) -> bool:
    """Download the Notte session replay so the evidence panel can play it."""
    if not session_id:
        return False
    target = REPLAYS / f"{session_id}.mp4"
    if target.is_file() and target.stat().st_size > 0:
        return True
    import urllib.request

    from notte_sdk import NotteClient

    REPLAYS.mkdir(parents=True, exist_ok=True)
    client = NotteClient(api_key=os.environ["NOTTE_API_KEY"])
    for _ in range(6):  # the replay can take a few seconds to appear after the session stops
        try:
            replay = client.sessions.replay(session_id, wait=False)
            if getattr(replay, "mp4_url", None):
                partial = target.with_suffix(".part")
                with urllib.request.urlopen(replay.mp4_url, timeout=120) as response, partial.open("wb") as out:
                    out.write(response.read())
                partial.replace(target)
                return True
        except Exception:  # noqa: BLE001, S110  (not ready yet or a network blip: try again)
            pass
        time.sleep(5)
    return False


def add_evidence(result: dict) -> dict:
    """After grading: the trace link and the replay video. Failures here never fail the chore."""
    try:
        if not result.get("traceroot_run_ids"):
            result["traceroot_run_ids"] = import_trace(result.get("job"))
        result["replay_saved"] = fetch_replay(result.get("notte_session"))
        job = result.get("job")
        grade = next((REPO / job).glob("*/verifier/grade.json"), None) if job else None
        if grade:
            result["grade_json"] = str(grade.relative_to(REPO))
    except Exception as exc:  # noqa: BLE001
        result["evidence_error"] = type(exc).__name__
    return result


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


def backfill(run_id: str) -> int:
    """Add the trace link and replay to a run that finished before this step existed."""
    path = OUT / f"{run_id}.json"
    run = json.loads(path.read_text())
    if run.get("state") == "done" and run.get("job"):
        write(run_id, **add_evidence({k: run.get(k) for k in ("job", "notte_session", "traceroot_run_ids")}))
    return 0


def main() -> int:
    if sys.argv[1] == "--backfill":
        return backfill(sys.argv[2])
    run_id, task = sys.argv[1], sys.argv[2]
    write(run_id, task=task, state="running", started=time.strftime("%H:%M:%S"),
          started_epoch=time.time(), stage="Starting the world and the sandbox")
    try:
        result = specialist(run_id) if task == SPECIALIST_TASK else general(run_id, task)
    except Exception as exc:  # noqa: BLE001
        result = {"passed": False, "error": type(exc).__name__}
    if result.get("job"):
        write(run_id, stage="Saving the trace and the replay video")
        result = add_evidence(result)
    write(run_id, state="done", stage="Finished", seconds=round(time.time() - json.loads(
        (OUT / f"{run_id}.json").read_text())["started_epoch"]), **result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
