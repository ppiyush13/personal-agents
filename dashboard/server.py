#!/usr/bin/env python3
"""Kai's agent dashboard — disk indexer and one-screen API.

A background thread rescans the real artifacts every 10 seconds. There is no
watcher library and no manual feed. The HTTP layer only serves the latest
snapshot plus whitelisted screenshots.

    python3 dashboard/server.py          # http://127.0.0.1:13130

Stdlib only.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote

ROOT = Path(__file__).resolve().parents[1]
HOME = Path.home()
ARTIFACTS = ROOT / "artifacts"
SCORES = ARTIFACTS / "scores"
LOCAL_JOBS = ARTIFACTS / "bayline" / "jobs"
LOCAL_TEST = ARTIFACTS / "bayline" / "local-test"
HOSTED = ARTIFACTS / "bayline" / "hosted"
DEMO = ARTIFACTS / "demo"
CODEX = HOME / "Documents" / "Codex"

ENV_FILE = HOME / ".hackathon-env"
TRACE_CONTEXT = {"project": None, "base": None, "at": 0.0, "retry_after": 0.0, "error": None}


def load_env() -> dict:
    env = dict(os.environ)
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(errors="ignore").splitlines():
            match = re.match(r"^export ([A-Z0-9_]+)=(.*)$", line.strip())
            if not match:
                continue
            try:
                env[match.group(1)] = shlex.split(match.group(2))[0]
            except Exception:
                pass
    return env


ENV = load_env()


def traceroot_context() -> dict:
    """Resolve the project id once so run ids can become trace links."""
    now = time.time()
    if TRACE_CONTEXT["project"] and now - TRACE_CONTEXT["at"] < 600:
        return TRACE_CONTEXT
    if now < TRACE_CONTEXT["retry_after"]:
        return TRACE_CONTEXT
    try:
        proc = subprocess.run(
            ["zsh", "-ic", "traceroot status --json"],
            capture_output=True, text=True, env=ENV, timeout=25,
        )
        payload = json.loads((proc.stdout or "").strip())
        TRACE_CONTEXT.update({
            "project": payload.get("project_id"),
            "base": payload.get("ui_base_url") or payload.get("host") or "https://app.traceroot.ai",
            "at": now, "error": None,
        })
    except Exception as exc:
        TRACE_CONTEXT.update({"at": now, "retry_after": now + 60, "error": f"{type(exc).__name__}: {exc}"})
    return TRACE_CONTEXT


PORT = int(os.environ.get("DASHBOARD_PORT", "13130"))
SCAN_SECONDS = 10
CELL_STALE_SECONDS = 30 * 60

ARM_COLUMNS = ("baseline", "playbook-on", "playbook-off", "candidate")
PUBLIC_SWEEP_ARM = "public-sweep"
GRID_ARMS = ARM_COLUMNS + (PUBLIC_SWEEP_ARM,)
SHOT_ROOTS = {"artifacts": ARTIFACTS, "codex": CODEX}
SHOT_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".mp4": "video/mp4",
    ".webm": "video/webm",
    ".mov": "video/quicktime",
}
VIDEO_TYPES = {".mp4", ".webm", ".mov"}

# Build/runtime trees in the Codex work area that never contain a Harbor job.
PRUNE = {
    ".git", ".hg", ".svn", "node_modules", "__pycache__", ".mypy_cache",
    ".pytest_cache", ".ruff_cache", ".venv", "venv", "site-packages",
    "harbor-runtime", "harbor-uv-cache", "dist", "build", ".cache",
}


# ---------------------------------------------------------------------------
# small parsers


def load_json(path: Path):
    try:
        return json.loads(path.read_text(errors="ignore"))
    except Exception:
        return None


def as_int(value):
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, str):
        try:
            return int(float(value))
        except ValueError:
            return None
    return None


def as_dict(value) -> dict:
    return value if isinstance(value, dict) else {}


def parse_time(value) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.astimezone().astimezone(timezone.utc)
    if not value or not isinstance(value, str):
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(text)
    except Exception:
        return None
    if dt.tzinfo is None:
        dt = dt.astimezone()  # report timestamps are local wall-clock
    return dt.astimezone(timezone.utc)


def iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def file_time(path: Path) -> datetime:
    return datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)


def clean_error(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        text = value
    else:
        try:
            text = json.dumps(value)
        except Exception:
            text = str(value)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:400] or None


# ---------------------------------------------------------------------------
# jobs and official grades


def discover_jobs() -> list[Path]:
    found: dict[str, Path] = {}
    if LOCAL_JOBS.exists():
        for child in LOCAL_JOBS.iterdir():
            if child.is_dir():
                found[str(child.resolve())] = child
    if CODEX.exists():
        for dirpath, dirnames, _files in os.walk(CODEX):
            dirnames[:] = [d for d in dirnames if d not in PRUNE]
            if os.path.basename(dirpath) != "jobs":
                continue
            for child in Path(dirpath).iterdir():
                if not child.is_dir():
                    continue
                if not any((child / name).exists() for name in ("result.json", "config.json", "verifier")):
                    continue
                found[str(child.resolve())] = child
            dirnames[:] = []
    return list(found.values())


def arm_for_job(name: str, path: Path) -> str:
    text = (name or "").lower()
    if text.startswith("demo-") or text.startswith("dogbox-candidate"):
        return "candidate-demo"
    for token in ARM_COLUMNS:
        if re.search(r"(^|[-_])" + re.escape(token) + r"($|[-_])", text):
            return token
    match = re.search(r"(?:^|[-_])score-([a-z0-9]+)", text)
    if match:
        return "score-" + match.group(1)
    if text.startswith("improve-") or "-improve-" in text:
        return "improve"
    if text.startswith("dbg-"):
        return "debug"
    if text.startswith("spot-"):
        return "spot"
    for part in path.parts:
        if part.lower() in ARM_COLUMNS:
            return part.lower()
    return "other"


def trial_task(trial: Path, config: dict, result: dict) -> str:
    task = ((config.get("task") or {}).get("path") or "").rstrip("/").split("/")[-1]
    if not task:
        task = (result.get("task_name") or "").split("/")[-1]
    return task or trial.name.split("__")[0]


def trial_times(trial: Path, result: dict, job_result: dict):
    started = parse_time(result.get("started_at")) or parse_time(job_result.get("started_at"))
    finished = parse_time(result.get("finished_at")) or parse_time(job_result.get("finished_at"))
    if started is None and finished is None:
        mtime = file_time(trial)
        started = finished = mtime
    if started is None:
        started = finished
    if finished is None:
        finished = started
    duration = None
    if started and finished:
        duration = round(max(0.0, (finished - started).total_seconds()), 1)
    return started, finished, duration


def scan_jobs(score_arm_by_job: dict[str, str]):
    runs: list[dict] = []
    pending = 0
    for job in discover_jobs():
        job_config = as_dict(load_json(job / "config.json"))
        job_result = as_dict(load_json(job / "result.json"))
        job_name = job_config.get("job_name") or job.name
        arm = score_arm_by_job.get(str(job.resolve())) or arm_for_job(job_name, job)

        try:
            children = sorted(job.iterdir())
        except OSError:
            continue

        for trial in children:
            if not trial.is_dir():
                continue
            config = as_dict(load_json(trial / "config.json"))
            result = as_dict(load_json(trial / "result.json"))
            grade = load_json(trial / "verifier" / "grade.json")
            if not isinstance(grade, dict):
                grade = None
            exception_file = trial / "exception.txt"
            has_exception = exception_file.exists() or bool(result.get("exception_info"))
            if grade is None and not has_exception and not result:
                continue

            task = trial_task(trial, config, result)
            started, finished, duration = trial_times(trial, result, job_result)
            job_id = job_name

            if grade is None:
                if not has_exception and not result.get("finished_at"):
                    pending += 1
                    continue
                error = None
                if exception_file.exists():
                    try:
                        error = clean_error(exception_file.read_text(errors="ignore"))
                    except Exception:
                        error = "worker exception"
                if not error:
                    error = clean_error(result.get("exception_info")) or "no grade produced"
                runs.append({
                    "task": task, "arm": arm, "reward": None,
                    "task_completion": None, "trusted_completion": None,
                    "attempts": 1, "started": iso(started), "duration_s": duration,
                    "source": "official", "job_id": job_id, "trace_url": None,
                    "error": error,
                    "_graded": False, "_finished": finished,
                    "_job_path": str(job.resolve()), "_trial_path": str(trial.resolve()),
                })
                continue

            has_metric = isinstance(grade, dict) and (
                "trusted_completion" in grade or "task_completion" in grade
            )
            trusted = as_int((grade or {}).get("trusted_completion"))
            completed = as_int((grade or {}).get("task_completion"))
            reward = as_int((grade or {}).get("reward"))
            errored = has_exception and trusted is None
            if errored:
                error = None
                if exception_file.exists():
                    try:
                        error = clean_error(exception_file.read_text(errors="ignore"))
                    except Exception:
                        error = "worker exception"
                error = error or clean_error(result.get("exception_info")) or "no trusted grade"
            else:
                error = None

            runs.append({
                "task": task, "arm": arm, "reward": reward,
                "task_completion": completed, "trusted_completion": trusted,
                "attempts": 1, "started": iso(started), "duration_s": duration,
                "source": "official", "job_id": job_id, "trace_url": None,
                "error": error,
                "_graded": has_metric and trusted is not None,
                "_finished": finished, "_job_path": str(job.resolve()),
                "_trial_path": str(trial.resolve()),
            })
    return runs, pending


# ---------------------------------------------------------------------------
# score reports


def normalize_score_arm(label: str) -> str:
    low = (label or "").strip().lower()
    if low == "public":
        return PUBLIC_SWEEP_ARM
    if low == "public-final":
        return "candidate"
    if low in ARM_COLUMNS:
        return low
    if low.startswith("score-"):
        return low
    return "score-" + (low or "unknown")


def scan_scores():
    reports: list[dict] = []
    if not SCORES.exists():
        return reports
    for path in sorted(SCORES.glob("*.json")):
        if "invalid" in path.stem.lower():
            continue
        data = load_json(path)
        if not isinstance(data, dict):
            continue
        label = str(data.get("label") or path.stem)
        arm = normalize_score_arm(label)
        started = parse_time(data.get("started")) or file_time(path)
        results = [r for r in (data.get("results") or []) if isinstance(r, dict)]
        valid = [r for r in results if r.get("valid", True)]
        graded = as_int(data.get("graded"))
        if graded is None:
            graded = len(valid)
        setup = as_int(data.get("setup_failures"))
        if setup is None:
            setup = len(results) - len(valid)
        trusted = as_int(data.get("trusted_completion"))
        if trusted is None:
            trusted = sum(as_int(r.get("trusted_completion")) or 0 for r in valid)
        reports.append({
            "label": label,
            "arm": arm,
            "started": started,
            "graded": graded,
            "trusted": trusted,
            "setup_failures": setup,
            "results": results,
            "_file": str(path),
        })
    reports.sort(key=lambda r: r["started"] or datetime.min.replace(tzinfo=timezone.utc))
    return reports


def score_job_arms(reports: list[dict]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for report in reports:
        for result in report["results"]:
            job = result.get("job")
            if job:
                mapping[str((ROOT / job).resolve())] = report["arm"]
            for excluded in result.get("setup_failures_excluded") or []:
                if not isinstance(excluded, dict):
                    continue
                excluded_job = excluded.get("job")
                if excluded_job:
                    mapping[str((ROOT / excluded_job).resolve())] = report["arm"]
    return mapping


def merge_scores(runs: list[dict], reports: list[dict]) -> list[dict]:
    by_job: dict[str, list[dict]] = {}
    for run in runs:
        by_job.setdefault(run["_job_path"], []).append(run)

    for report in reports:  # oldest -> newest; the newest label wins
        arm = report["arm"]
        for result in report["results"]:
            job = result.get("job")
            task = result.get("task")
            resolved = str((ROOT / job).resolve()) if job else None
            matched = None
            if resolved and resolved in by_job:
                candidates = by_job[resolved]
                matched = next((r for r in candidates if r["task"] == task), candidates[0])
                matched["arm"] = arm
                matched["_trace_ids"] = result.get("traceroot_run_ids") or matched.get("_trace_ids") or []
            if matched is None:
                valid = bool(result.get("valid", True))
                trusted = as_int(result.get("trusted_completion"))
                matched = {
                    "task": task or "unknown", "arm": arm,
                    "reward": as_int(result.get("reward")),
                    "task_completion": as_int(result.get("task_completion")),
                    "trusted_completion": trusted, "attempts": 1,
                    "started": iso(report["started"]), "duration_s": None,
                    "source": "official",
                    "job_id": Path(job).name if job else report["label"],
                    "trace_url": None,
                    "error": clean_error(result.get("error")) if not valid else None,
                    "_graded": valid and trusted is not None,
                    "_finished": report["started"],
                    "_job_path": resolved or report["_file"],
                    "_trace_ids": result.get("traceroot_run_ids") or [],
                }
                runs.append(matched)
                if resolved:
                    by_job.setdefault(resolved, []).append(matched)
            elif not result.get("valid", True):
                matched["_graded"] = False
                matched["error"] = clean_error(result.get("error")) or "setup failure"

            for excluded in result.get("setup_failures_excluded") or []:
                if not isinstance(excluded, dict):
                    continue
                excluded_job = excluded.get("job")
                excluded_path = str((ROOT / excluded_job).resolve()) if excluded_job else None
                if excluded_path and excluded_path in by_job:
                    for run in by_job[excluded_path]:
                        run["_graded"] = False
                        run["error"] = clean_error(excluded.get("error")) or run["error"] or "setup failure"
    return runs


# ---------------------------------------------------------------------------
# local self-reports


def scan_local() -> list[dict]:
    runs: list[dict] = []
    if not LOCAL_TEST.exists():
        return runs
    for directory in sorted(LOCAL_TEST.iterdir()):
        if not directory.is_dir():
            continue
        status_path = directory / "status.json"
        status = load_json(status_path)
        if not isinstance(status, dict):
            continue
        name = directory.name
        task = name[6:] if name.startswith("sweep-") else name
        state = str(status.get("state") or "").strip().lower()
        done = state == "done"
        finished = file_time(status_path)
        runs.append({
            "task": task, "arm": "candidate", "reward": None,
            "task_completion": 1 if done else 0, "trusted_completion": None,
            "attempts": 1, "started": iso(finished), "duration_s": None,
            "source": "local", "job_id": name, "trace_url": None,
            "error": None if done else clean_error(status.get("summary")) or state or "not done",
            "_graded": False, "_finished": finished, "_job_path": str(directory.resolve()),
        })
    return runs


# ---------------------------------------------------------------------------
# tasks, cells, grader


def ordered_tasks(reports: list[dict]) -> list[str]:
    order: list[str] = []
    if reports:
        for result in reports[-1]["results"]:
            task = result.get("task")
            if task and task not in order:
                order.append(task)
    if HOSTED.exists():
        for directory in sorted(HOSTED.iterdir()):
            if directory.is_dir() and directory.name not in order:
                order.append(directory.name)
    return order


def build_tasks(order: list[str], runs: list[dict], now: datetime) -> list[dict]:
    tasks = []
    for task in order:
        task_runs = [r for r in runs if r["task"] == task]
        cells: dict[str, dict | None] = {}
        for arm in GRID_ARMS:
            official = [
                r for r in task_runs
                if r["arm"] == arm and r["source"] == "official"
            ]
            graded = [r for r in official if r.get("_graded") and r.get("trusted_completion") is not None]
            if graded:
                finished = max((r["_finished"] for r in graded if r.get("_finished")), default=None)
                cells[arm] = {
                    "pass": sum(1 for r in graded if r["trusted_completion"] == 1),
                    "total": len(graded),
                    "source": "official",
                    "stale": bool(finished and (now - finished).total_seconds() > CELL_STALE_SECONDS),
                }
                continue
            if official:
                cells[arm] = None  # official attempts exist, but none produced a grade
                continue
            local = [r for r in task_runs if r["arm"] == arm and r["source"] == "local"]
            if local:
                finished = max((r["_finished"] for r in local if r.get("_finished")), default=None)
                cells[arm] = {
                    "pass": sum(1 for r in local if r["task_completion"] == 1),
                    "total": len(local),
                    "source": "local",
                    "stale": bool(finished and (now - finished).total_seconds() > CELL_STALE_SECONDS),
                }
            else:
                cells[arm] = None
        tasks.append({"id": task, "cells": cells})
    return tasks


def build_grader(reports: list[dict], runs: list[dict], pending: int) -> dict:
    official = [r for r in runs if r["source"] == "official"]
    local = [r for r in runs if r["source"] == "local"]
    # The headline is the public sweep (scores/public.json), not whichever
    # ad-hoc score happened to run last. This is the report the grid column
    # totals, so the strip and the matrix cannot disagree.
    sweep_reports = [r for r in reports if r["arm"] == PUBLIC_SWEEP_ARM]
    headline = sweep_reports[-1] if sweep_reports else (reports[-1] if reports else None)

    last_at = None
    if headline:
        report_jobs = {
            str((ROOT / result["job"]).resolve())
            for result in headline["results"] if result.get("job")
        }
        report_runs = [
            r for r in official
            if r.get("_graded") and r.get("_job_path") in report_jobs and r.get("_finished")
        ]
        if report_runs:
            last_at = max(r["_finished"] for r in report_runs)
        else:
            last_at = headline["started"]
    if last_at is None:
        finished = [r["_finished"] for r in official if r.get("_graded") and r.get("_finished")]
        last_at = max(finished) if finished else None

    setup = headline["setup_failures"] if headline else None
    if setup is None:
        setup = sum(1 for r in official if not r.get("_graded"))
    return {
        "official_runs": len(official),
        "local_runs": len(local),
        "last_grade_at": iso(last_at),
        "pending": pending,
        "trusted": headline["trusted"] if headline else None,
        "graded": headline["graded"] if headline else None,
        "setup_failures": setup,
        "label": "public sweep" if headline and headline["arm"] == PUBLIC_SWEEP_ARM else (headline["label"] if headline else None),
    }


# ---------------------------------------------------------------------------
# proposals


def build_proposals() -> list[dict]:
    proposals: list[dict] = []
    improve = load_json(ARTIFACTS / "improve.json")
    if isinstance(improve, dict):
        for iteration in improve.get("iterations") or []:
            if not isinstance(iteration, dict):
                continue
            at = iteration.get("started")
            attempts = [a for a in (iteration.get("attempts") or []) if isinstance(a, dict)]
            if not attempts and isinstance(iteration.get("proposal"), dict):
                attempts = [{
                    "change_id": iteration["proposal"].get("id"),
                    "promoted": iteration.get("promoted"),
                    "trusted_before": iteration.get("trusted_before"),
                    "trusted_after": iteration.get("trusted_after"),
                    "per_task": iteration.get("per_task") or [],
                }]
            for attempt in attempts:
                before = as_int(attempt.get("trusted_before"))
                after = as_int(attempt.get("trusted_after"))
                per_task = [x for x in (attempt.get("per_task") or []) if isinstance(x, dict)]
                tasks = [x.get("task") for x in per_task if x.get("task")]
                if not tasks:
                    tasks = list(iteration.get("tasks") or [])
                proposals.append({
                    "id": attempt.get("change_id") or attempt.get("id") or "unknown",
                    "ok": bool(attempt.get("promoted")),
                    "delta": (after - before) if before is not None and after is not None else None,
                    "tasks": tasks,
                    "commit": attempt.get("commit") or iteration.get("commit"),
                    "at": at,
                })

    if not proposals:
        for path in sorted(ARTIFACTS.glob("improve-*.json")):
            data = load_json(path)
            if not isinstance(data, dict):
                continue
            at = data.get("started")
            attempts = [a for a in (data.get("attempts") or []) if isinstance(a, dict)]
            if not attempts and isinstance(data.get("proposal"), dict):
                attempts = [{
                    "change_id": data["proposal"].get("id"),
                    "promoted": data.get("promoted"),
                    "trusted_before": data.get("trusted_before"),
                    "trusted_after": data.get("trusted_after"),
                    "per_task": data.get("per_task") or [],
                }]
            for attempt in attempts:
                before = as_int(attempt.get("trusted_before"))
                after = as_int(attempt.get("trusted_after"))
                per_task = [x for x in (attempt.get("per_task") or []) if isinstance(x, dict)]
                proposals.append({
                    "id": attempt.get("change_id") or "unknown",
                    "ok": bool(attempt.get("promoted")),
                    "delta": (after - before) if before is not None and after is not None else None,
                    "tasks": [x.get("task") for x in per_task if x.get("task")] or list(data.get("tasks") or []),
                    "commit": attempt.get("commit") or data.get("commit"),
                    "at": at,
                })

    seen = set()
    unique = []
    for proposal in proposals:
        key = (proposal["id"], proposal.get("at"))
        if key in seen:
            continue
        seen.add(key)
        unique.append(proposal)
    unique.sort(key=lambda p: p.get("at") or "")
    return unique


# ---------------------------------------------------------------------------
# live demo evidence


def shot_url(path: Path) -> str | None:
    try:
        resolved = path.resolve()
    except OSError:
        return None
    for key, root in SHOT_ROOTS.items():
        try:
            relative = resolved.relative_to(root.resolve())
        except ValueError:
            continue
        return "/shot/" + key + "/" + quote(relative.as_posix(), safe="/")
    return None


def build_live() -> dict:
    empty = {
        "run_id": None, "task": None, "state": None, "summary": None,
        "screenshots": [], "notte_viewer": None, "confirmation": None,
        "spend_cents": None, "video": None, "last_success": None,
    }
    if not DEMO.exists():
        return empty
    dirs = [
        d for d in DEMO.iterdir()
        if d.is_dir() and any((d / name).exists() for name in ("status.json", "summary.json", "grade.json"))
    ]
    if not dirs:
        return empty
    dirs.sort(key=lambda d: d.stat().st_mtime)
    latest = dirs[-1]
    status = as_dict(load_json(latest / "status.json"))
    summary = as_dict(load_json(latest / "summary.json"))
    meta = as_dict(load_json(DEMO / "latest.json"))

    roles = (
        ("cancellation-receipt", "Receipt"),
        ("account-after", "Account after"),
        ("kai-report", "Kai report"),
    )
    latest_shot: dict[str, tuple[Path, str, str]] = {}
    for directory in dirs:  # oldest -> newest, newest wins per role
        for image in directory.glob("*.png"):
            for stem, label in roles:
                if image.stem == stem:
                    latest_shot[stem] = (image, directory.name, label)
    screenshots = []
    for stem, _label in roles:
        if stem not in latest_shot:
            continue
        image, run_id, label = latest_shot[stem]
        url = shot_url(image)
        if url:
            screenshots.append({"name": label, "url": url, "run": run_id})

    video = None
    for directory in reversed(dirs):
        for candidate in directory.iterdir():
            if candidate.suffix.lower() in VIDEO_TYPES:
                video = shot_url(candidate)
                if video:
                    break
        if video:
            break

    confirmations = status.get("confirmations") or []
    confirmation = (
        meta.get("confirmation") or summary.get("confirmation")
        or (confirmations[0] if confirmations else None)
    )
    spend = meta.get("spend_cents")
    if spend is None:
        spend = summary.get("spend_cents")
    if spend is None:
        spend = status.get("spend_cents")
    viewer = meta.get("notte_viewer_url") or summary.get("notte_viewer_url")
    state = status.get("state") or summary.get("state") or ("done" if summary.get("passed") else None)
    task = meta.get("task") or summary.get("task") or status.get("task")

    last_success = None
    for directory in reversed(dirs):
        previous = as_dict(load_json(directory / "status.json"))
        previous_summary = as_dict(load_json(directory / "summary.json"))
        if str(previous.get("state") or "").lower() != "done" and not previous_summary.get("passed"):
            continue
        previous_confirmations = previous.get("confirmations") or []
        last_success = {
            "run_id": directory.name,
            "confirmation": (
                previous_summary.get("confirmation")
                or previous.get("confirmation")
                or (previous_confirmations[0] if previous_confirmations else None)
            ),
            "at": iso(file_time(directory / "status.json")),
        }
        break

    return {
        "run_id": latest.name,
        "task": task,
        "state": state,
        "summary": status.get("summary") or summary.get("summary"),
        "screenshots": screenshots,
        "notte_viewer": viewer,
        "confirmation": confirmation,
        "spend_cents": as_int(spend),
        "video": video,
        "last_success": last_success,
    }


# ---------------------------------------------------------------------------
# per-chore evidence: latest official trace + Notte session


def _trial_links(run: dict) -> dict:
    trial_path = run.get("_trial_path")
    if not trial_path:
        return {}
    return as_dict(load_json(Path(trial_path) / "verifier" / "links.json"))


def build_evidence(runs: list[dict], order: list[str]) -> list[dict]:
    context = traceroot_context()
    base = (context.get("base") or "https://app.traceroot.ai").rstrip("/")
    project = context.get("project")
    evidence = []
    oldest = datetime.min.replace(tzinfo=timezone.utc)
    for task in order:
        candidates = [
            r for r in runs
            if r["task"] == task and r["source"] == "official"
            and r.get("_graded") and r.get("trusted_completion") is not None
        ]
        if not candidates:
            evidence.append({
                "task": task, "arm": None, "ok": None, "at": None,
                "job_id": None, "trace_url": None,
                "notte_session": None, "notte_viewer": None,
            })
            continue

        # Match the headline: use the public-sweep run for each chore when it
        # exists, then fall back to any official run with trace evidence.
        sweep_runs = [r for r in candidates if r.get("arm") == PUBLIC_SWEEP_ARM]
        if sweep_runs:
            candidates = sweep_runs

        ordered = sorted(candidates, key=lambda r: r.get("_finished") or oldest, reverse=True)
        chosen = None
        chosen_links = None
        # Prefer the newest run that has both a trace id and a Notte session.
        for run in ordered:
            links = _trial_links(run)
            if run.get("_trace_ids") and links.get("notte.viewer_url"):
                chosen, chosen_links = run, links
                break
        if chosen is None:
            for run in ordered:
                if run.get("_trace_ids"):
                    chosen, chosen_links = run, _trial_links(run)
                    break
        if chosen is None:
            for run in ordered:
                links = _trial_links(run)
                if links.get("notte.viewer_url"):
                    chosen, chosen_links = run, links
                    break
        if chosen is None:
            chosen = ordered[0]
            chosen_links = _trial_links(chosen)

        trace_ids = chosen.get("_trace_ids") or []
        trace_url = None
        if project and base and trace_ids:
            trace_url = f"{base}/projects/{project}/evaluations/{trace_ids[0]}"
        evidence.append({
            "task": task,
            "arm": chosen.get("arm"),
            "ok": chosen.get("trusted_completion") == 1,
            "at": iso(chosen.get("_finished")),
            "job_id": chosen.get("job_id"),
            "trace_url": trace_url,
            "notte_session": chosen_links.get("notte.session_id"),
            "notte_viewer": chosen_links.get("notte.viewer_url"),
        })
    return evidence


# ---------------------------------------------------------------------------
# snapshot


def build_snapshot() -> dict:
    reports = scan_scores()
    runs, pending = scan_jobs(score_job_arms(reports))
    runs = merge_scores(runs, reports)
    runs.extend(scan_local())

    order = ordered_tasks(reports)
    wanted = set(order)
    runs = [r for r in runs if r["task"] in wanted]

    now = datetime.now(timezone.utc)
    present = {r["arm"] for r in runs if r.get("arm")}
    arms = [arm for arm in GRID_ARMS if arm in present]
    arms += sorted(present - set(arms))

    return {
        "generated_at": iso(now),
        "arms": arms,
        "tasks": build_tasks(order, runs, now),
        "grader": build_grader(reports, runs, pending),
        "proposals": build_proposals(),
        "live": build_live(),
        "evidence": build_evidence(runs, order),
    }


class Indexer(threading.Thread):
    def __init__(self):
        super().__init__(name="artifact-indexer", daemon=True)
        self.lock = threading.Lock()
        self.snapshot: dict | None = None
        self.error: str | None = None
        self.stop_event = threading.Event()

    def refresh(self):
        try:
            snapshot = build_snapshot()
        except Exception as exc:  # keep serving the previous good snapshot
            with self.lock:
                self.error = f"{type(exc).__name__}: {exc}"
            return
        with self.lock:
            self.snapshot = snapshot
            self.error = None

    def run(self):
        while not self.stop_event.is_set():
            self.refresh()
            self.stop_event.wait(SCAN_SECONDS)

    def get(self):
        with self.lock:
            return self.snapshot, self.error


INDEXER = Indexer()


# ---------------------------------------------------------------------------
# HTTP


HTML_PATH = Path(__file__).parent / "index.html"


class Handler(BaseHTTPRequestHandler):
    server_version = "KaiDashboard/2"

    def log_message(self, *_args):
        pass

    def _send(self, code: int, body: bytes, content_type="application/json; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _send_file(self, path: Path, content_type: str):
        try:
            size = path.stat().st_size
            handle = path.open("rb")
        except OSError:
            self._send(404, b'{"error":"not found"}')
            return
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(size))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        try:
            with handle:
                shutil.copyfileobj(handle, self.wfile)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _serve_shot(self, remainder: str):
        relative = unquote(remainder)
        if not relative or relative.startswith("/"):
            self._send(404, b'{"error":"not found"}')
            return
        key, _, rest = relative.partition("/")
        root = SHOT_ROOTS.get(key)
        if root is None or not rest:
            self._send(404, b'{"error":"not found"}')
            return
        try:
            root_resolved = root.resolve()
            target = (root / rest).resolve()
        except OSError:
            self._send(404, b'{"error":"not found"}')
            return
        if target != root_resolved and root_resolved not in target.parents:
            self._send(404, b'{"error":"not found"}')
            return
        content_type = SHOT_TYPES.get(target.suffix.lower())
        if content_type is None or not target.is_file():
            self._send(404, b'{"error":"not found"}')
            return
        self._send_file(target, content_type)

    def do_GET(self):
        raw_path = self.path.split("?", 1)[0]
        if raw_path.startswith("/api/model"):
            snapshot, error = INDEXER.get()
            if snapshot is None:
                self._send(503, json.dumps({"error": error or "index not ready"}).encode())
                return
            self._send(200, json.dumps(snapshot, indent=2).encode())
            return
        if raw_path.startswith("/api/refresh"):
            INDEXER.refresh()
            snapshot, error = INDEXER.get()
            if snapshot is None:
                self._send(503, json.dumps({"error": error or "index not ready"}).encode())
                return
            self._send(200, json.dumps(snapshot, indent=2).encode())
            return
        if raw_path.startswith("/shot/"):
            self._serve_shot(raw_path[len("/shot/"):])
            return
        if raw_path in ("/", "/index.html"):
            try:
                html = HTML_PATH.read_text()
            except OSError:
                self._send(500, b'{"error":"index.html missing"}')
                return
            self._send(200, html.encode(), "text/html; charset=utf-8")
            return
        if raw_path == "/favicon.ico":
            self._send(204, b"")
            return
        self._send(404, b'{"error":"not found"}')


def main():
    INDEXER.refresh()
    INDEXER.start()
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    server.daemon_threads = True
    print(f"dashboard → http://127.0.0.1:{PORT}  (rescans every {SCAN_SECONDS}s)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        INDEXER.stop_event.set()


if __name__ == "__main__":
    main()
