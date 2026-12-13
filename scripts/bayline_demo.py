"""Run the DogBox cancellation on the full stack and collect the evidence.

A transient cloud failure (a dropped tunnel, a Notte Function that ends unverified) is retried
once on the host; the world is reset before every attempt, so a retry is a clean run. The chosen
attempt is the one the published evidence comes from.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

REPO = Path(__file__).resolve().parents[1]
WORK = Path(os.environ.get("BAYLINE_WORK", Path.home() / "Documents/Codex/2026-12-13/i-x20/work"))
TASK = "cancel-dog-food-subscription"
EVIDENCE = ("cancellation-receipt.png", "account-after.png", "kai-report.png", "status.json")
ATTEMPTS = int(os.environ.get("DEMO_ATTEMPTS", "2"))


def _notify(summary: dict, trace_url: str) -> dict:
    """Tell Kai on Photon. Runs on the host; a failure here never fails the demo."""
    try:
        from personal_agent.photon import notify_done, notify_failed
    except Exception as error:  # pragma: no cover - import guard
        return {"sent": False, "reason": f"import failed: {type(error).__name__}"}
    if summary["passed"]:
        note = notify_done(
            TASK,
            confirmation=summary.get("confirmation") or "",
            spend_cents=int(summary.get("spend_cents") or 0),
            trace_url=trace_url,
        )
    else:
        failed = ", ".join(summary["grade"].get("failed") or []) or "verifier did not pass"
        note = notify_failed(TASK, reason=f"Failed checks: {failed}.")
    return note.as_dict()


def attempt() -> tuple[dict, Path]:
    """One trial, its evidence directory, and the summary the grader produced."""
    run = subprocess.run(
        ["bash", str(REPO / "scripts/bayline_trial.sh"), TASK, "candidate", "demo"],
        check=True, stdout=subprocess.PIPE, text=True,
    )
    job = Path(run.stdout.strip().splitlines()[-1])
    trial = next(p for p in job.iterdir() if p.is_dir())
    out = REPO / "artifacts" / "demo" / datetime.now().strftime("%H%M%S")
    out.mkdir(parents=True)
    for name in EVIDENCE:
        if (trial / "agent" / name).is_file():
            shutil.copy2(trial / "agent" / name, out / name)

    # The grade comes from the private control port, never from the worker.
    with build_opener(ProxyHandler({})).open("http://127.0.0.1:8789/__grade", timeout=10) as resp:
        grade = json.loads(resp.read())
    (out / "grade.json").write_text(json.dumps(grade, indent=2) + "\n", encoding="utf-8")

    imported = subprocess.run(
        [str(WORK / "harbor-runtime/bin/traceroot-harbor"), "import", str(job),
         "--state-dir", str(REPO / "artifacts/bayline/traceroot-state"), "--wait", "60", "--json"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
    )
    run_ids: list[str] = []
    if imported.returncode == 0:
        run_ids = [e["run_id"] for e in json.loads(imported.stdout)["evaluation"].values()]

    status = json.loads((trial / "agent/status.json").read_text()) if (trial / "agent/status.json").is_file() else {}
    links = json.loads((trial / "verifier/links.json").read_text()) if (trial / "verifier/links.json").is_file() else {}
    screenshot = next(
        (out / n for n in ("cancellation-receipt.png", "account-after.png") if (out / n).is_file()),
        out / "account-after.png",
    )
    function_call = None
    trajectory = trial / "agent/trajectory.json"
    if trajectory.is_file():
        for step in json.loads(trajectory.read_text())["steps"]:
            for call in step.get("tool_calls", []):
                if call["function_name"].startswith("notte.function."):
                    function_call = json.loads(step["observation"]["results"][0]["content"])
    summary = {
        "task": TASK,
        "job": str(job.relative_to(REPO)),
        "passed": grade.get("trusted_completion") == 1 and not grade.get("failed"),
        "grade": grade,
        "confirmation": status.get("confirmation"),
        "spend_cents": status.get("spend_cents"),
        "cancelled_via": status.get("cancelled_via"),
        "notte_function": function_call,
        "screenshot": str(screenshot.relative_to(REPO)),
        "notte_session_id": links.get("notte.session_id"),
        "notte_viewer_url": links.get("notte.viewer_url"),
        "traceroot_host": os.environ.get("TRACEROOT_HOST_URL", "https://app.traceroot.ai"),
        "traceroot_run_ids": run_ids,
    }
    return summary, out


def main() -> int:
    summaries: list[dict[str, object]] = []
    summary: dict = {}
    out = REPO / "artifacts" / "demo"
    for index in range(max(1, ATTEMPTS)):
        summary, out = attempt()
        summaries.append(
            {
                "job": summary["job"],
                "passed": summary["passed"],
                "evidence": str(out.relative_to(REPO)),
            }
        )
        if summary["passed"] and summary["traceroot_run_ids"]:
            break
        if index + 1 < ATTEMPTS:
            print(f"attempt {index + 1} failed; retrying once on a clean world", file=sys.stderr)

    run_ids = summary["traceroot_run_ids"]
    trace_url = ""
    if run_ids:
        host = summary["traceroot_host"].rstrip("/")
        project = os.environ.get("TRACEROOT_PROJECT_ID", "")
        trace_url = f"{host}/projects/{project}/evaluations/{run_ids[0]}" if project else host
    summary["attempts"] = summaries
    summary["photon"] = _notify(summary, trace_url)
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    shutil.copy2(out / "summary.json", REPO / "artifacts/demo/latest.json")
    print(
        json.dumps(
            {
                **{k: summary[k] for k in ("passed", "confirmation", "job", "traceroot_run_ids")},
                "photon_sent": summary["photon"]["sent"],
            }
        )
    )
    print(f"evidence: {out.relative_to(REPO)}")
    return 0 if summary["passed"] and run_ids else 1


if __name__ == "__main__":
    sys.exit(main())
