"""Fast local sweep for iteration. NOT submission evidence.

Every task gets its own private world on a local port and its own headless Chromium, all at
once. No tunnel, no smol, no Notte. Grades come from the same benchmark grader the hosted
proxy serves on /__grade. Usage:

    python scripts/bayline_fast.py                 # all tasks, 1 trial, promoted playbook
    TRIALS=3 TASKS=a,b python scripts/bayline_fast.py
    LESSON="try this rule" python scripts/bayline_fast.py   # playbook plus one candidate lesson
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

REPO = Path(__file__).resolve().parents[1]
WORK = Path(os.environ.get("BAYLINE_WORK", Path.home() / "Documents/Codex/2026-12-13/i-x20/work"))
BENCH = WORK / "personal-agent-bench"
OUT = REPO / "artifacts/fast"
HTTP = build_opener(ProxyHandler({}))


def get(url: str, method: str = "GET") -> dict:
    from urllib.request import Request

    with HTTP.open(Request(url, method=method), timeout=10) as response:
        return json.loads(response.read())


def run(slot: int, task: str, trial: int, strategy: dict, stamp: str) -> dict:
    port, control = 9100 + 2 * slot, 9101 + 2 * slot
    out = OUT / stamp / f"{task}-{trial}"
    out.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    with (out / "world.log").open("w") as log:
        world = subprocess.Popen(
            [str(WORK / "harbor-runtime/bin/python"), "-B",
             str(REPO / "evals/bayline/serve_hosted_world.py"), "--bench-dir", str(BENCH),
             "--traceroot-harbor-dir", str(WORK / "traceroot-harbor"), "--task", task,
             "--port", str(port), "--control-port", str(control)],
            cwd=WORK.parent, stdout=log, stderr=subprocess.STDOUT,
        )
    result: dict = {"task": task, "trial": trial, "trusted_completion": 0, "failed": ["no_grade"]}
    try:
        for _ in range(100):
            try:
                get(f"http://127.0.0.1:{port}/__health")
                break
            except OSError:
                time.sleep(0.2)
        env = {k: v for k, v in os.environ.items() if k != "NOTTE_CDP_URL"}
        env.update(BAYLINE_BROWSER_BACKEND="local", HEADLESS="true",
                   BAYLINE_BASE_URL=f"http://127.0.0.1:{port}",
                   BAYLINE_WORKSPACE=str(BENCH / "tasks" / task / "environment/workspace"),
                   BAYLINE_STRATEGY=json.dumps(strategy))
        subprocess.run(
            [sys.executable, "-m", "personal_agent.bayline_agent", "--instruction-file",
             str(BENCH / "tasks" / task / "instruction.md"), "--artifact-dir", str(out)],
            cwd=REPO, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=600, check=False,
        )
        grade = get(f"http://127.0.0.1:{control}/__grade")
        (out / "grade.json").write_text(json.dumps(grade, indent=2) + "\n")
        status = json.loads((out / "status.json").read_text()) if (out / "status.json").is_file() else {}
        result.update(trusted_completion=grade["trusted_completion"],
                      task_completion=grade["task_completion"], failed=grade.get("failed", []),
                      llm_calls=(status.get("llm") or {}).get("calls"), state=status.get("state"))
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
        result["error"] = type(exc).__name__
    finally:
        world.terminate()
        result["seconds"] = round(time.monotonic() - started)
    return result


def main() -> int:
    listed = os.environ.get("TASKS", "")
    tasks = [t for t in listed.split(",") if t] or sorted(
        p.name for p in (BENCH / "tasks").iterdir() if p.is_dir())
    trials = int(os.environ.get("TRIALS", "1"))
    strategy = json.loads((REPO / "src/personal_agent/playbook.json").read_text())["strategy"]
    if os.environ.get("STRATEGY_EXTRA"):  # JSON object of extra strategy switches
        strategy = {**strategy, **json.loads(os.environ["STRATEGY_EXTRA"])}
    if os.environ.get("LESSONS"):  # JSON list of candidate lessons
        strategy = {**strategy, "lessons": [*strategy.get("lessons", []),
                                            *json.loads(os.environ["LESSONS"])]}
    if os.environ.get("LESSON"):
        strategy = {**strategy, "lessons": [*strategy.get("lessons", []), os.environ["LESSON"]]}
    stamp = time.strftime("%H%M%S")
    jobs = [(t, k) for t in tasks for k in range(1, trials + 1)]
    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=int(os.environ.get("PARALLEL", str(len(jobs))))) as pool:
        results = list(pool.map(lambda a: run(a[0], a[1][0], a[1][1], strategy, stamp),
                                enumerate(jobs)))
    wall = round(time.monotonic() - started)
    by_task = {t: [r for r in results if r["task"] == t] for t in tasks}
    for t, rs in by_task.items():
        fails = sorted({f for r in rs for f in r["failed"]})
        print(f"{t:36} {sum(r['trusted_completion'] for r in rs)}/{len(rs)}"
              f"  {max(r['seconds'] for r in rs):3d}s  {fails or ''}")
    passed = sum(r["trusted_completion"] for r in results)
    print(f"LOCAL (not evidence): {passed}/{len(results)} trusted in {wall}s wall, "
          f"{len(strategy.get('lessons', []))} lesson(s)")
    (OUT / stamp / "summary.json").write_text(json.dumps(
        {"evidence": False, "note": "local browser, local world; iteration only",
         "wall_seconds": wall, "trials": trials, "strategy": strategy, "results": results},
        indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
