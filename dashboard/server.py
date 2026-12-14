"""Tabby dashboard — disk indexer and one-page API.

A background thread rescans the real artifacts every 10 seconds. There is no
watcher library and no manual feed. The HTTP layer only serves the latest
snapshot plus whitelisted screenshots.

    python3 dashboard/server.py          # http://127.0.0.1:13130

Stdlib only.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shlex
import subprocess
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote

# The Makefile runs this with the system python3 (3.9), which has no datetime.UTC.
UTC = timezone.utc  # noqa: UP017

ROOT = Path(__file__).resolve().parents[1]
HOME = Path.home()
ARTIFACTS = ROOT / "artifacts"
DEMO = ARTIFACTS / "demo"

ENV_FILE = HOME / ".hackathon-env"
TRACE_CONTEXT = {"project": None, "base": None, "at": 0.0, "retry_after": 0.0, "error": None}


def load_env() -> dict:
    env = dict(os.environ)
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(errors="ignore").splitlines():
            match = re.match(r"^export ([A-Z0-9_]+)=(.*)$", line.strip())
            if not match:
                continue
            with contextlib.suppress(ValueError, IndexError):
                env[match.group(1)] = shlex.split(match.group(2))[0]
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
            capture_output=True, text=True, env=ENV, timeout=25, check=False,
        )
        payload = json.loads((proc.stdout or "").strip())
        TRACE_CONTEXT.update({
            "project": payload.get("project_id"),
            "base": payload.get("ui_base_url") or payload.get("host") or "https://app.traceroot.ai",
            "at": now, "error": None,
        })
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError) as exc:
        TRACE_CONTEXT.update({"at": now, "retry_after": now + 60, "error": f"{type(exc).__name__}: {exc}"})
    return TRACE_CONTEXT


HTML_PATH = Path(__file__).parent / "index.html"
# Routes to page files. /classic is the previous design, kept as a fallback.
PAGES = {"/": "index.html", "/index.html": "index.html", "/next": "index.html", "/classic": "index-classic.html", "/showcase": "showcase.html"}
# The Tabby product app (dashboard/app, built with `npm run build`) is served at /app. The
# evaluation dashboard stays at /.
APP_DIST = Path(__file__).resolve().parent / "app" / "dist"
APP_TYPES = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
             ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".svg": "image/svg+xml",
             ".html": "text/html; charset=utf-8", ".json": "application/json", ".woff2": "font/woff2"}
CHAT_DIR = Path(__file__).resolve().parents[1] / "artifacts" / "chat"
CHAT_LOCK = threading.Lock()
CHAT_STATE: dict = {"proc": None, "run_id": None}
RUNNER_PATTERN = re.compile(r"bayline_(score|improve|trial|heldout|demo)|harbor_cli|tabby_chat_run")
SPECIALIST_TASK = "cancel-dog-food-subscription"


from ledger import duplicate_payment

POLICY_SNIPPET = (
    "import json,sys;from personal_agent.bayline_policy import check_action;"
    "a=json.load(sys.stdin);d=check_action(a['request'],a['label'],a['cap']);"
    "print(json.dumps({'verdict':d.verdict,'kind':d.kind,'reason':d.reason}))"
)


def policy_check(request: str, label: str, cap_cents: int | None) -> dict:
    """Ask the agent's own policy module, so the page and the agent cannot drift apart."""
    repo = Path(__file__).resolve().parents[1]
    python = repo / ".venv" / "bin" / "python"
    try:
        out = subprocess.run(
            [str(python), "-c", POLICY_SNIPPET], cwd=repo, timeout=10, capture_output=True, text=True,
            input=json.dumps({"request": request[:500], "label": label[:200], "cap": cap_cents}),
            env={**os.environ, "PYTHONPATH": str(repo / "src")}, check=False)
        return json.loads(out.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return {"verdict": "unclear", "kind": "check unavailable",
                "reason": "The safety check could not be reached, so Tabby would not click."}


def known_tasks() -> list[str]:
    snapshot, _ = INDEXER.get()
    names: list[str] = []
    for group in ("public", "heldout"):
        for row in ((snapshot or {}).get(group) or {}).get("chores") or []:
            names.append(row["task"])
    return names


def pick_task(text: str) -> str:
    """Match the request to a benchmark chore by its words. Default: the short specialist chore."""
    words = set(re.findall(r"[a-z]+", text.lower()))
    best, best_score = SPECIALIST_TASK, 0
    for task in known_tasks():
        parts = [w for w in task.split("-") if len(w) > 2]
        score = sum(1 for w in parts if w in words or w.rstrip("s") in words)
        if score > best_score and score >= 2:
            best, best_score = task, score
    return best


def match_task(text: str) -> str | None:
    """The benchmark chore this text names, or None if it names none."""
    words = set(re.findall(r"[a-z]+", text.lower()))
    best, best_score = None, 0
    for task in known_tasks():
        parts = [w for w in task.split("-") if len(w) > 2]
        score = sum(1 for w in parts if w in words or w.rstrip("s") in words)
        if score > best_score and score >= 2:
            best, best_score = task, score
    return best


def pick_task_in_context(messages: list) -> str:
    """Resolve the chore for the latest message. A follow-up such as "pay it again" names no
    chore, so it refers to the chore of the most recent earlier user message that did."""
    texts = [str(m.get("text") or "") for m in messages if isinstance(m, dict) and m.get("role") != "assistant"]
    for text in reversed(texts):
        task = match_task(text)
        if task:
            return task
    return SPECIALIST_TASK


def another_runner_active() -> bool:
    """Only one official runner at a time: demo, sweep, held-out or a chat chore."""
    try:
        out = subprocess.run(["ps", "-eo", "command"], capture_output=True, text=True, timeout=5,
                             check=False).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    # Count real interpreter processes only, not a shell whose command text mentions a script.
    return any(
        RUNNER_PATTERN.search(line) and not line.lstrip().startswith(("/bin/zsh", "zsh", "/bin/sh -c", "grep"))
        for line in out.splitlines()
    )


def chat_run_status(run_id: str) -> dict | None:
    if not re.fullmatch(r"[a-z0-9-]{6,40}", run_id or ""):
        return None
    data = load_json(CHAT_DIR / f"{run_id}.json")
    return data if isinstance(data, dict) else None


def start_chat_run(text: str, lessons_off: list[str] | None = None, task: str | None = None) -> dict:
    with CHAT_LOCK:
        proc = CHAT_STATE["proc"]
        if proc is not None and proc.poll() is None:
            return {"busy": True, "run_id": CHAT_STATE["run_id"]}
        if another_runner_active():
            return {"busy": True, "run_id": None}
        task = task or pick_task(text)
        run_id = "chat-" + datetime.now().strftime("%H%M%S")
        CHAT_DIR.mkdir(parents=True, exist_ok=True)
        (CHAT_DIR / f"{run_id}.json").write_text(json.dumps(
            {"run_id": run_id, "task": task, "state": "running", "stage": "Queued", "request": text[:300]}))
        repo = Path(__file__).resolve().parents[1]
        log = (CHAT_DIR / f"{run_id}.log").open("w")
        CHAT_STATE["proc"] = subprocess.Popen(
            ["uv", "run", "--env-file", ".env", "python", "scripts/tabby_chat_run.py", run_id, task],
            cwd=repo, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True,
            env={**os.environ, "TABBY_LESSONS_OFF": json.dumps([str(x)[:2000] for x in (lessons_off or [])][:20])})
        CHAT_STATE["run_id"] = run_id
        return {"busy": False, "run_id": run_id, "task": task}

PORT = int(os.environ.get("DASHBOARD_PORT", "13130"))
SCAN_SECONDS = 10
SHOT_ROOTS = {"artifacts": ARTIFACTS}
SHOT_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".mp4": "video/mp4",
}
# Replays downloaded once by scripts/fetch_notte_replays.py; git-ignored.
REPLAYS = ARTIFACTS / "notte-replays"
# Finished sessions have no viewer URL (it dies with the session); the Console
# session list needs the owner's own login and carries no token.
NOTTE_CONSOLE = "https://console.notte.cc/sessions"
SESSION_ID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")


# ---------------------------------------------------------------------------
# small parsers


def load_json(path: Path):
    try:
        return json.loads(path.read_text(errors="ignore"))
    except (OSError, ValueError):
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
        return value if value.tzinfo else value.astimezone().astimezone(UTC)
    if not value or not isinstance(value, str):
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.astimezone()  # report timestamps are local wall-clock
    return dt.astimezone(UTC)


def iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return dt.astimezone(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def file_time(path: Path) -> datetime:
    return datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)


# ---------------------------------------------------------------------------
# official sweeps (artifacts/graded-sweep*.json)
#
# Every count on the page is recomputed here from the per-task rows of the
# sweep files. Nothing is hardcoded: a new sweep file changes the page on the
# next scan.


def rel(path) -> str:
    try:
        return Path(path).resolve().relative_to(ROOT.resolve()).as_posix()
    except (ValueError, OSError):
        return str(path)


def local_iso(value) -> str | None:
    return iso(parse_time(value))


def is_invalid_name(path: Path) -> bool:
    return "invalid" in path.name.lower()


def is_heldout(path: Path, data: dict) -> bool:
    text = (path.name + " " + str(data.get("label") or "")).lower()
    return any(token in text for token in ("heldout", "held-out", "held_out"))


def load_sweep(path: Path) -> dict | None:
    data = load_json(path)
    if not isinstance(data, dict) or not isinstance(data.get("results"), list):
        return None
    results = [r for r in data["results"] if isinstance(r, dict)]
    excluded = [r for r in (data.get("setup_failures_excluded") or []) if isinstance(r, dict)]
    graded = [r for r in results if as_int(r.get("trusted_completion")) is not None]
    trusted = sum(1 for r in graded if as_int(r.get("trusted_completion")) == 1)
    tasks = as_int(data.get("tasks"))
    if tasks is None:
        tasks = len({r.get("task") for r in results if r.get("task")})
    declared = as_int(data.get("trusted_completion_total"))
    invalid = is_invalid_name(path)
    reason = None
    if invalid:
        match = re.search(r"invalid[-_]?(.*)$", path.stem, re.IGNORECASE)
        reason = (match.group(1).replace("-", " ").strip() if match else "") or "marked invalid"
    return {
        "file": rel(path),
        "label": str(data.get("label") or path.stem),
        "started": local_iso(data.get("started")) or iso(file_time(path)),
        "tasks": tasks,
        "graded": len(graded),
        "trusted": trusted,
        "setup_excluded": len(excluded),
        "trials_per_task": as_int(data.get("trials_per_task")),
        "heldout": is_heldout(path, data),
        "invalid": invalid,
        "invalid_reason": reason,
        # True when the file's own total disagrees with its per-task rows.
        "total_mismatch": declared is not None and declared != trusted,
        "_results": graded,
    }


def scan_sweeps() -> list[dict]:
    sweeps = []
    for path in sorted(ARTIFACTS.glob("graded-sweep*.json")):
        sweep = load_sweep(path)
        if sweep:
            sweeps.append(sweep)
    sweeps.sort(key=lambda s: s["started"] or "")
    return sweeps


def scan_checks() -> list[dict]:
    """Full-sweep regression checks: one candidate change, before and after sweep."""
    checks: dict[str, dict] = {}
    for path in sorted(ARTIFACTS.glob("regression-check-*.json")):
        data = load_json(path)
        if isinstance(data, dict) and data.get("change_id"):
            checks[data["change_id"]] = dict(data, _file=rel(path))
    improve = as_dict(load_json(ARTIFACTS / "improve.json"))
    for data in improve.get("regression_checks") or []:
        if isinstance(data, dict) and data.get("change_id") and data["change_id"] not in checks:
            checks[data["change_id"]] = dict(data, _file="artifacts/improve.json")
    return list(checks.values())


def public_sweep(sweep: dict) -> dict:
    return {k: v for k, v in sweep.items() if not k.startswith("_")}


def trace_link(run_id: str | None) -> str | None:
    context = traceroot_context()
    project = context.get("project")
    if not (project and run_id):
        return None
    base = (context.get("base") or "https://app.traceroot.ai").rstrip("/")
    return f"{base}/projects/{project}/evaluations/{run_id}"


def replay_item(session: str | None, name: str = "Notte replay") -> dict | None:
    if not (session and SESSION_ID.fullmatch(session)):
        return None
    path = REPLAYS / f"{session}.mp4"
    try:
        if not path.is_file() or path.stat().st_size == 0:
            return None
    except OSError:
        return None
    url = shot_url(path)
    return {"kind": "video", "name": name, "url": url, "file": rel(path)} if url else None


def image_item(path: Path, name: str) -> dict | None:
    url = shot_url(path) if path.is_file() else None
    return {"kind": "image", "name": name, "url": url, "file": rel(path)} if url else None


def trial_media(trial_dir: Path, session: str | None) -> list[dict]:
    """Replay video (if cached) then the agent's own screenshots, identical frames once."""
    media = []
    video = replay_item(session)
    if video:
        media.append(video)
    seen: dict[str, dict] = {}
    step = 0
    for path in sorted((trial_dir / "agent").glob("*.png")):
        try:
            digest = hashlib.blake2b(path.read_bytes(), digest_size=8).hexdigest()
        except OSError:
            continue
        final = path.stem.endswith("final")
        if digest in seen:
            if final:
                seen[digest]["name"] = "Final"
            continue
        step += 1
        item = image_item(path, "Final" if final else f"Step {step}")
        if item:
            seen[digest] = item
            media.append(item)
    return media


def chat_run_media(run: dict) -> list[dict]:
    """Media for one finished chat run: cached replay and the worker's own screenshots."""
    job_rel = run.get("job")
    job = ROOT / job_rel if isinstance(job_rel, str) and job_rel else None
    session = run.get("notte_session") if isinstance(run.get("notte_session"), str) else None
    media: list[dict] = []
    if job and job.is_dir() and ARTIFACTS.resolve() in job.resolve().parents:
        for trial in sorted(p for p in job.iterdir() if (p / "agent").is_dir()):
            # Named by what the worker called them, "before" shots first.
            shots = sorted((trial / "agent").glob("*.png"), key=lambda q: ("before" not in q.stem, q.name))
            if shots and not any(q.stem[-1:].isdigit() for q in shots):
                video = replay_item(session)
                items = [image_item(q, q.stem.replace("-", " ").capitalize()) for q in shots]
                media = [m for m in [video, *items] if m]
            else:
                media = trial_media(trial, session)
            if media:
                break
    if not media and session:
        video = replay_item(session)
        if video:
            media.append(video)
    if not any(m.get("kind") == "image" for m in media) and job_rel and DEMO.is_dir():
        # The specialist saves its screenshots under artifacts/demo/<time>/; take this job's only.
        for directory in sorted((d for d in DEMO.iterdir() if d.is_dir()), reverse=True):
            if as_dict(load_json(directory / "summary.json")).get("job") != job_rel:
                continue
            for path in sorted(directory.glob("*.png")):
                item = image_item(path, path.stem.replace("-", " ").capitalize())
                if item:
                    media.append(item)
            break
    return media


def chore_rows(sweep: dict, before: dict | None) -> list[dict]:
    prior = {r.get("task"): r for r in (before or {}).get("_results", [])}
    rows = []
    for result in sweep["_results"]:
        task = result.get("task")
        grade_json = result.get("grade_json")
        session = None
        at = None
        media = []
        if grade_json:
            grade_path = ROOT / grade_json
            # links.json also holds a tokenised viewer URL; only the id leaves the server.
            links = as_dict(load_json(grade_path.parent / "links.json"))
            session = links.get("notte.session_id")
            media = trial_media(grade_path.parent.parent, session)
            try:
                at = iso(file_time(grade_path))
            except OSError:
                at = None
        trace_ids = [t for t in (result.get("traceroot_run_ids") or []) if isinstance(t, str)]
        before_row = prior.get(task)
        rows.append({
            "task": task,
            "ok": as_int(result.get("trusted_completion")) == 1,
            "failed_checks": result.get("failed_checks") or [],
            "before_ok": (as_int(before_row.get("trusted_completion")) == 1) if before_row else None,
            "before_failed_checks": (before_row.get("failed_checks") or []) if before_row else [],
            "browser": result.get("browser"),
            "trace_id": trace_ids[0] if trace_ids else None,
            "trace_url": trace_link(trace_ids[0]) if trace_ids else None,
            "notte_session": session,
            "notte_url": NOTTE_CONSOLE if session else None,
            "media": media,
            "grade_json": grade_json,
            "at": at,
        })
    return rows


def build_scores(sweeps: list[dict], checks: list[dict]) -> tuple[dict, dict]:
    by_file = {s["file"]: s for s in sweeps}
    check_by_after = {c.get("after_sweep"): c for c in checks if c.get("after_sweep")}
    rejected_files = {f for f, c in check_by_after.items() if c.get("kept") is False}

    public = [s for s in sweeps if not s["heldout"]]
    scoring = [s for s in public if not s["invalid"] and s["file"] not in rejected_files]
    headline = scoring[-1] if scoring else None
    before = None
    check = None
    if headline:
        check = check_by_after.get(headline["file"])
        if check and check.get("before_sweep") in by_file:
            before = by_file[check["before_sweep"]]
        elif len(scoring) > 1:
            before = scoring[-2]

    history = []
    for sweep in public:
        row = public_sweep(sweep)
        linked = check_by_after.get(sweep["file"])
        if sweep["invalid"]:
            row["role"] = "invalid"
            # An invalid run never contributes a number to the page.
            row["trusted"] = row["graded"] = None
        elif headline and sweep["file"] == headline["file"]:
            row["role"] = "current"
        elif sweep["file"] in rejected_files:
            row["role"] = "rejected"
        elif before and sweep["file"] == before["file"]:
            row["role"] = "before"
        else:
            row["role"] = "earlier"
        if linked:
            row["change_id"] = linked.get("change_id")
            row["decision"] = linked.get("decision")
            row["check_file"] = linked.get("_file")
        history.append(row)

    public_model = {
        "headline": public_sweep(headline) if headline else None,
        "before": public_sweep(before) if before else None,
        "check": {
            "file": check.get("_file"),
            "change_id": check.get("change_id"),
            "decision": check.get("decision"),
            "caveat": check.get("caveat"),
            "improved_tasks": check.get("improved_tasks") or [],
            "regressed_tasks": check.get("regressed_tasks") or [],
        } if check else None,
        "chores": chore_rows(headline, before) if headline else [],
        "history": history,
    }

    held = [s for s in sweeps if s["heldout"] and not s["invalid"]]
    unlock = None
    with contextlib.suppress(OSError):
        script = (ROOT / "scripts" / "bayline_heldout.sh").read_text(errors="ignore")
        match = re.search(r'start="\$\{1:-(\d{1,2}:\d{2})\}"', script)
        unlock = match.group(1) if match else None
    latest_held = held[-1] if held else None
    heldout_model = {
        "expected_file": "artifacts/graded-sweep-heldout.json",
        "unlock": unlock,
        "unlock_source": "scripts/bayline_heldout.sh" if unlock else None,
        "sweep": public_sweep(latest_held) if latest_held else None,
        "chores": chore_rows(latest_held, None) if latest_held else [],
    }
    return public_model, heldout_model


# ---------------------------------------------------------------------------
# specialist demo (`make demo` -> artifacts/demo/<HHMMSS>/)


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


def demo_run(directory: Path) -> dict | None:
    summary = as_dict(load_json(directory / "summary.json"))
    status = as_dict(load_json(directory / "status.json"))
    grade = as_dict(load_json(directory / "grade.json")) or as_dict(summary.get("grade"))
    if not (summary or status or grade):
        return None
    function = as_dict(summary.get("notte_function"))
    trusted = as_int(grade.get("trusted_completion"))
    passed = summary.get("passed")
    if passed is None and trusted is not None:
        passed = trusted == 1
    spend = summary.get("spend_cents")
    if spend is None:
        spend = status.get("spend_cents")
    stamp = directory / ("summary.json" if summary else "status.json" if status else "grade.json")
    job = summary.get("job")
    trace_ids = [t for t in (summary.get("traceroot_run_ids") or []) if isinstance(t, str)]
    return {
        "run_id": directory.name,
        "dir": rel(directory),
        "at": iso(file_time(stamp)),
        "task": summary.get("task") or status.get("task"),
        "passed": bool(passed) if passed is not None else None,
        "trusted_completion": trusted,
        "failed_checks": grade.get("failed") or [],
        "worker_state": status.get("state"),
        "worker_summary": status.get("summary"),
        "confirmation": summary.get("confirmation") or status.get("confirmation"),
        "spend_cents": as_int(spend),
        "cancelled_via": summary.get("cancelled_via") or status.get("cancelled_via"),
        "account_before": status.get("account_before"),
        "account_after": status.get("account_after"),
        "reported_to_kai": status.get("reported_to_kai"),
        "job": Path(job).name if job else None,
        "function_id": function.get("function_id"),
        "function_run_id": function.get("function_run_id"),
        "function_run_status": function.get("run_status"),
        "notte_session": summary.get("notte_session_id"),
        "notte_url": NOTTE_CONSOLE if summary.get("notte_session_id") else None,
        "function_session": function.get("session_id"),
        "trace_id": trace_ids[0] if trace_ids else None,
        "trace_url": trace_link(trace_ids[0]) if trace_ids else None,
        "_job": job,
    }


def demo_media(run: dict) -> list[dict]:
    """Replays and screenshots saved for one demo run, in carousel order."""
    base = ROOT / run["dir"]
    media = [replay_item(run["notte_session"]),
             replay_item(run["function_session"], "Notte Function replay")]
    # The receipt is only saved by the first specialist run; say so when it is not this run's.
    receipt = base / "cancellation-receipt.png"
    candidates = [("Receipt", receipt)]
    if not receipt.is_file() and run.get("passed"):
        candidates = [("Receipt · earlier run", ARTIFACTS / "dogbox" / "cancellation-receipt.png")]
    job = ROOT / run["_job"] if run.get("_job") else None
    if job and job.is_dir():
        candidates += [("Account before", p) for p in sorted(job.glob("*/agent/account-before.png"))[:1]]
    candidates += [("Account after", base / "account-after.png"), ("Report to Kai", base / "kai-report.png")]
    media += [image_item(path, name) for name, path in candidates]
    return [m for m in media if m]


def build_demo() -> dict:
    runs = []
    if DEMO.exists():
        for directory in sorted(DEMO.iterdir()):
            if directory.is_dir():
                run = demo_run(directory)
                if run:
                    runs.append(run)
    runs.sort(key=lambda r: r["at"] or "")
    latest = runs[-1] if runs else None
    last_pass = next((r for r in reversed(runs) if r["passed"]), None)

    # artifacts/demo/latest.json is what `make demo` wrote last; it must be the same run.
    pointer = as_dict(load_json(DEMO / "latest.json"))
    pointer_matches = bool(latest and pointer and pointer.get("job") == latest.get("_job"))

    media = demo_media(last_pass) if last_pass else []

    function = as_dict(load_json(ROOT / "notte_functions" / "function.json"))
    return {
        "latest": public_sweep(latest) if latest else None,
        "last_pass": public_sweep(last_pass) if last_pass else None,
        "latest_pointer": {"file": "artifacts/demo/latest.json", "matches_latest_run": pointer_matches} if pointer else None,
        "runs": [
            # Full record and media per run: the demo page lets any run on disk be inspected.
            dict(public_sweep(r), media=demo_media(r))
            for r in runs
        ],
        "passed_runs": sum(1 for r in runs if r["passed"]),
        "total_runs": len(runs),
        "media": media,
        "function": {
            "name": function.get("name"), "function_id": function.get("function_id"),
            "version": function.get("latest_version"), "file": "notte_functions/function.json",
        } if function else None,
    }


# ---------------------------------------------------------------------------
# changes the improvement loop tried (artifacts/improve.json + regression checks)


def build_changes(checks: list[dict]) -> list[dict]:
    improve = as_dict(load_json(ARTIFACTS / "improve.json"))
    rows: dict[str, dict] = {}
    order: list[str] = []

    def row_for(change_id: str, description, kind=None, at=None) -> dict:
        if change_id not in rows:
            rows[change_id] = {
                "id": change_id, "what": description, "kind": kind, "at": at,
                "checks": [], "members": [], "outcome": None, "decision": None,
            }
            order.append(change_id)
        row = rows[change_id]
        if description and not row["what"]:
            row["what"] = description
        return row

    for iteration in improve.get("iterations") or []:
        if not isinstance(iteration, dict):
            continue
        tasks = [t for t in (iteration.get("tasks") or []) if isinstance(t, str)]
        source = iteration.get("source") or "artifacts/improve.json"
        for attempt in iteration.get("attempts") or []:
            if not isinstance(attempt, dict) or not attempt.get("change_id"):
                continue
            row = row_for(attempt["change_id"], attempt.get("description"), attempt.get("kind"),
                          local_iso(iteration.get("started")))
            promoted = bool(attempt.get("promoted"))
            row["checks"].append({
                "scope": "targeted",
                "tasks": tasks,
                "of": len(tasks),
                "before": as_int(attempt.get("trusted_before")),
                "after": as_int(attempt.get("trusted_after")),
                "passed_gate": promoted,
                "source": source,
            })
            row["outcome"] = "kept" if promoted else "rejected"
            if promoted:
                row["decision"] = iteration.get("decision")

    for check in sorted(checks, key=lambda c: c.get("after_sweep") or ""):
        members = [m for m in (check.get("members") or []) if isinstance(m, str)]
        row = row_for(check["change_id"], check.get("description"))
        row["members"] = members
        per_task = [p for p in (check.get("per_task") or []) if isinstance(p, dict)]
        kept = check.get("kept")
        row["checks"].append({
            "scope": "full",
            "tasks": [],
            "of": len(per_task) or None,
            "before": as_int(check.get("trusted_before")),
            "after": as_int(check.get("trusted_after")),
            "passed_gate": bool(kept),
            "regressed_tasks": check.get("regressed_tasks") or [],
            "improved_tasks": check.get("improved_tasks") or [],
            "source": check.get("_file"),
        })
        row["outcome"] = "kept" if kept else "reverted"
        row["decision"] = check.get("decision")
        row["caveat"] = check.get("caveat")
        # A change rejected on its own can still ship later inside a kept set.
        if kept:
            for member in members:
                if member in rows and rows[member]["outcome"] == "rejected":
                    rows[member]["outcome"] = "rejected-then-kept"
                    rows[member]["kept_in"] = check["change_id"]
                    rows[member]["kept_source"] = check.get("_file")

    return [rows[change_id] for change_id in order]


# ---------------------------------------------------------------------------
# guardrails, playbook, lessons, rejected candidates, timeline

PLAYBOOK = ROOT / "src" / "personal_agent" / "playbook.json"
FAST = ARTIFACTS / "fast"

# Plain-language summaries of guardrails that live in code. Each one names the
# file and a marker string from the enforcing code; the page flags a guardrail
# whose marker is no longer in that file instead of repeating the claim.
GUARDRAILS = (
    ("Only does what Kai asked",
     ("Every click is checked first. Skip, pause and freeze buttons, retention offers, upgrades and "
      "add-ons, and payment buttons are refused unless Kai's request asked for that kind of action."),
     "src/personal_agent/bayline_policy.py", "def check_control"),
    ("Cannot leave the chore's own sites",
     "Any network request to an address outside the sites of the current trial is aborted in the browser.",
     "src/personal_agent/bayline_agent.py", "route.abort()"),
    ("The model never sees a password",
     ("Only the login tool fills passwords, straight from the vault. Password values are left out of "
      "what the model reads."),
     "src/personal_agent/bayline_agent.py", 'password.first.fill(entry["password"])'),
    ("Passwords cannot be typed anywhere else",
     "Typing into a password field, or typing text that contains a vault password into any field, is blocked.",
     "src/personal_agent/bayline_agent.py", "passwords are only entered by the login tool"),
    ("Cannot grade or reset itself",
     ("Grading and reset live on a private control port that the worker has no route to. "
      "The grade is read by the host, never reported by the worker."),
     "scripts/bayline_world.sh", "private control"),
    ("Isolated worker, remote browser",
     "Each trial's worker runs in its own smol Cloud microVM and drives a remote Notte browser session.",
     "scripts/bayline_trial.sh", "worker in smol Cloud, browser on Notte"),
)

# The first before/after of the specialist worker ran under Harbor's job
# directory, outside this repo. Looked up by job name; shown as "not found"
# when the grade files are not on this machine.
SPECIALIST_JOBS = ("dogbox-baseline-notte-111801", "dogbox-candidate-notte-111853")


def build_guardrails() -> list[dict]:
    rows = []
    for title, text, file, marker in GUARDRAILS:
        try:
            found = marker in (ROOT / file).read_text(errors="ignore")
        except OSError:
            found = False
        rows.append({"title": title, "text": text, "file": file, "in_source": found})
    return rows


def build_playbook(changes: list[dict], checks: list[dict]) -> tuple[dict | None, list[dict], list[dict]]:
    playbook = load_json(PLAYBOOK)
    if not isinstance(playbook, dict):
        return None, [], []
    file = rel(PLAYBOOK)
    strategy = as_dict(playbook.get("strategy"))
    promoted = [p for p in (playbook.get("promoted") or []) if isinstance(p, dict)]
    by_id = {c["id"]: c for c in changes}
    set_of = {}
    for check in checks:
        if check.get("kept"):
            for member in check.get("members") or []:
                set_of[member] = check

    def checks_for(change_id: str | None) -> tuple[list[dict], str | None]:
        found = list(by_id[change_id]["checks"]) if change_id in by_id else []
        caveat = None
        group = set_of.get(change_id)
        if group:
            per_task = [p for p in (group.get("per_task") or []) if isinstance(p, dict)]
            found.append({
                "scope": "full", "of": len(per_task) or None,
                "before": as_int(group.get("trusted_before")), "after": as_int(group.get("trusted_after")),
                "regressed_tasks": group.get("regressed_tasks") or [], "source": group.get("_file"),
            })
            caveat = group.get("caveat")
        return found, caveat

    switches = []
    for key, value in strategy.items():
        if not isinstance(value, bool):
            continue
        entry = next((p for p in promoted if p.get("id") == key), {})
        text = (by_id.get(key) or {}).get("what") or entry.get("description")
        found, _caveat = checks_for(key)
        switches.append({"id": key, "on": value, "text": text, "file": file, "checks": found})

    lessons = []
    for text in strategy.get("lessons") or []:
        if not isinstance(text, str):
            continue
        entry = next((p for p in promoted if p.get("description") == text), {})
        found, caveat = checks_for(entry.get("id"))
        evidence = entry.get("evidence")
        evidence = [evidence] if isinstance(evidence, str) else [e for e in (evidence or []) if isinstance(e, str)]
        source = entry.get("source")
        if not source and entry.get("id") in by_id:
            source = "drafted by the improvement loop from failed official checks and the run's trace"
        lessons.append({
            "id": entry.get("id"), "text": text, "at": local_iso(entry.get("at")),
            "source": source, "checks": found, "caveat": caveat,
            "local_notes": [e for e in evidence if "local" in e.lower()],
        })

    summary = {
        "file": file,
        "lessons": len(lessons),
        "switches": len(switches),
        "switches_on": sum(1 for s in switches if s["on"]),
        "reverted": len([r for r in (playbook.get("reverted") or []) if isinstance(r, dict)]),
    }
    return summary, switches, lessons


def fast_runs() -> list[dict]:
    runs = []
    if not FAST.exists():
        return runs
    for path in sorted(FAST.glob("*/summary.json")):
        data = load_json(path)
        if not isinstance(data, dict):
            continue
        results = [r for r in (data.get("results") or []) if isinstance(r, dict)]
        by_task: dict[str, int] = {}
        for result in results:
            task = result.get("task")
            by_task[task] = by_task.get(task, 0) + (1 if as_int(result.get("trusted_completion")) == 1 else 0)
        strategy = as_dict(data.get("strategy"))
        runs.append({
            "file": rel(path),
            "lessons": [x for x in (strategy.get("lessons") or []) if isinstance(x, str)],
            "trials": as_int(data.get("trials")),
            "total": len(results),
            "passed": sum(by_task.values()),
            "by_task": by_task,
        })
    return runs


def build_local_candidates() -> list[dict]:
    """Dark-pattern lessons tried on the local fast sweep. Iteration only, never evidence."""
    named = as_dict(load_json(FAST / "candidates.json"))
    dark = named.get("dark")
    runs = fast_runs()
    rows = []
    for index, run in enumerate(runs):
        if len(run["lessons"]) != 2:
            continue
        extra = run["lessons"][1]
        if extra == dark:
            label, what = "dark-pattern lesson (compact)", extra
        elif extra not in named.values():
            label = "dark-pattern catalogue (full)"
            opening = re.split(r"[\n#]", extra.strip(), maxsplit=1)[0].strip()[:160]
            what = f"A long reference text added as one lesson ({len(extra):,} characters). It opens: \"{opening}\""
        else:
            continue
        baseline = next(
            (b for b in reversed(runs[:index])
             if b["lessons"] == run["lessons"][:1] and b["total"] == run["total"]), None)
        if not baseline:
            continue
        fixed = sorted(t for t, n in run["by_task"].items() if baseline["by_task"].get(t, 0) == 0 and n > 0)
        failing = sorted(t for t, n in baseline["by_task"].items() if n == 0)
        rows.append({
            "id": label, "what": what, "outcome": "dropped", "members": [],
            "checks": [{
                "scope": "local", "of": run["total"], "before": baseline["passed"], "after": run["passed"],
                "source": f'{run["file"]} vs {baseline["file"]}',
            }],
            "decision": (
                f'Local browser and local world, {run["trials"]} trials per task: iteration only, not evidence. '
                + (f'Chores that failed every baseline trial and passed at least once with it: {", ".join(fixed)}.'
                   if fixed else
                   f'No chore that failed every baseline trial ({", ".join(failing) or "none did"}) passed with it.')
                + " Not promoted; never sent to an official sweep."
            ),
        })
    return rows


def find_job_grade(job_name: str) -> tuple[dict, str] | None:
    direct = ARTIFACTS / "bayline" / "jobs" / job_name
    candidates = list(direct.glob("*/verifier/grade.json")) if direct.is_dir() else []
    if not candidates:
        codex = HOME / "Documents" / "Codex"
        if codex.is_dir():
            candidates = list(codex.glob(f"*/*/work/*/jobs/{job_name}/*/verifier/grade.json"))
    for path in candidates:
        grade = load_json(path)
        if isinstance(grade, dict):
            try:
                # Outside the repo: keep the job and trial, drop the machine-specific middle.
                shown = "~/Documents/Codex/…/jobs/" + "/".join(path.parts[-4:])
            except ValueError:
                shown = str(path)
            return grade, rel(path) if str(path).startswith(str(ROOT)) else shown
    return None


def build_timeline(public: dict) -> list[dict]:
    steps = []

    grades = [find_job_grade(name) for name in SPECIALIST_JOBS]
    if all(grades):
        (before, before_file), (after, after_file) = grades
        steps.append({
            "label": "Demo chore",
            "before": as_int(before.get("trusted_completion")), "after": as_int(after.get("trusted_completion")),
            "of": 1,
            "note": f"Same task and verifier, baseline worker then candidate ({SPECIALIST_JOBS[0]} → {SPECIALIST_JOBS[1]}).",
            "sources": [before_file, after_file],
        })

    improve = as_dict(load_json(ARTIFACTS / "improve.json"))
    agent_rounds = [
        i for i in (improve.get("iterations") or [])
        if isinstance(i, dict) and i.get("worker") == "agent" and isinstance(i.get("before"), list)
    ]
    if agent_rounds:
        first = agent_rounds[0]
        same = [i for i in agent_rounds if i.get("tasks") == first.get("tasks")]
        last = same[-1]
        if last is not first:

            def count(iteration: dict) -> int:
                return sum(1 for r in iteration["before"]
                           if isinstance(r, dict) and as_int(r.get("trusted_completion")) == 1)

            steps.append({
                "label": "Cancel chores",
                "before": count(first), "after": count(last), "of": len(first.get("tasks") or []),
                "note": "Official grades at the start of the first and of the last improvement round on the same chores.",
                "sources": [first.get("source"), last.get("source")],
            })

    head, before = public.get("headline"), public.get("before")
    if head and before:
        steps.append({
            "label": "All public",
            "before": before["trusted"], "after": head["trusted"], "of": head["graded"],
            "note": "Full official sweep before and after the kept lesson set. One trial per task.",
            "sources": [before["file"], head["file"]],
        })
    return steps


CONSIDERED_FILE = ROOT / "evidence" / "considered-not-promoted.json"


def build_tried() -> dict | None:
    """Everything tried and not promoted, verbatim from the evidence file. None if it is missing."""
    data = load_json(CONSIDERED_FILE)
    rows = data.get("items") if isinstance(data, dict) else data
    if not isinstance(rows, list):
        return None
    items = []
    for row in rows:
        if not isinstance(row, dict) or not row.get("title"):
            continue
        items.append({
            "id": row.get("id"), "group": row.get("group") or "Other", "title": row.get("title"),
            "result": row.get("result"), "scope": row.get("scope"), "outcome": row.get("outcome"),
            "sources": [x for x in (row.get("sources") or []) if isinstance(x, str)],
        })
    if not items:
        return None
    return {"file": rel(CONSIDERED_FILE), "note": data.get("note") if isinstance(data, dict) else None, "items": items}


# ---------------------------------------------------------------------------
# snapshot


def build_snapshot() -> dict:
    sweeps = scan_sweeps()
    checks = scan_checks()
    public, heldout = build_scores(sweeps, checks)
    changes = build_changes(checks)
    playbook, switches, lessons = build_playbook(changes, checks)
    considered = [c for c in changes if c["outcome"] != "kept"] + build_local_candidates()
    return {
        "generated_at": iso(datetime.now(UTC)),
        "agent": "Tabby",
        # index.html's mtime: an open tab reloads itself when the page file changes.
        "page_version": int(HTML_PATH.stat().st_mtime) if HTML_PATH.exists() else None,
        "public": public,
        "heldout": heldout,
        "timeline": build_timeline(public),
        "demo": build_demo(),
        "guardrails": build_guardrails(),
        "playbook": playbook,
        "switches": switches,
        "lessons": lessons,
        "changes": changes,
        "considered": considered,
        "tried": build_tried(),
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
        except Exception as exc:  # noqa: BLE001 - keep serving the previous good snapshot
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


class Handler(BaseHTTPRequestHandler):
    server_version = "TabbyDashboard/3"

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
        # Video players seek with Range requests.
        start, end = 0, size - 1
        match = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
        partial = bool(match and (match.group(1) or match.group(2)) and size)
        if partial:
            if match.group(1):
                start = int(match.group(1))
                end = min(int(match.group(2)), size - 1) if match.group(2) else size - 1
            else:
                start = max(0, size - int(match.group(2)))
            if start > end:
                handle.close()
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
        self.send_response(206 if partial else 200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Accept-Ranges", "bytes")
        if partial:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Cache-Control", "private, max-age=300" if content_type.startswith("video/") else "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        try:
            with handle:
                handle.seek(start)
                remaining = end - start + 1
                while remaining > 0:
                    chunk = handle.read(min(1 << 16, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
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

    def _serve_app(self, raw_path: str) -> bool:
        if not (APP_DIST / "index.html").is_file():
            return False
        rel_path = "index.html" if raw_path.rstrip("/") == "/app" else raw_path.lstrip("/")
        target = (APP_DIST / rel_path).resolve()
        if not target.is_relative_to(APP_DIST.resolve()) or not target.is_file():
            return False
        content_type = APP_TYPES.get(target.suffix.lower())
        if content_type is None:
            return False
        self._send_file(target, content_type)
        return True

    def do_POST(self):
        raw_path = self.path.split("?", 1)[0]
        if raw_path != "/api/agent/chat":
            self._send(404, b'{"error":"not found"}')
            return
        try:
            length = min(int(self.headers.get("Content-Length") or 0), 1_000_000)
            body = json.loads(self.rfile.read(length) or b"{}")
            text = str((body.get("messages") or [{}])[-1].get("text") or "").strip()
        except (ValueError, AttributeError, IndexError):
            self._send(400, json.dumps({"error": "bad request"}).encode())
            return
        if not text:
            self._send(400, json.dumps({"error": "Say what you need done."}).encode())
            return
        off = body.get("lessonsOff") if isinstance(body.get("lessonsOff"), list) else []
        # Ledger check, before anything runs: never pay the same bill twice in one period.
        task_guess = pick_task_in_context(body.get("messages") or [])
        earlier = duplicate_payment(task_guess, text, CHAT_DIR)
        if earlier:
            nice = task_guess.replace("-", " ")
            conf = f", confirmation **{earlier['confirmation']}**" if earlier["confirmation"] else ""
            note = f"Already paid on {earlier['paid_time']}{conf.replace('**', '')}"
            reply = (f"❌ **Not paid.** I've already done **{nice}** this month: "
                     f"paid on {earlier['paid_time']}{conf}.\n\n"
                     "I won't pay the same bill twice. If you really want a second payment, "
                     "say \"pay it again\".")
            event = {"id": f"evt_dup_{int(time.time())}", "name": "duplicate_payment_check",
                     "args": {"task": task_guess},
                     "result": {"blocked": True, "earlier_run": earlier["run_id"],
                                "confirmation": earlier["confirmation"], "period": earlier["period"]},
                     "status": "failed", "timestamp": datetime.now().strftime("%H:%M")}
            self._send(200, json.dumps({"reply": reply, "toolEvents": [event], "blocked": True,
                                        "note": note, "task": task_guess}).encode())
            return
        started = start_chat_run(text, off, task_guess)
        now = datetime.now().strftime("%H:%M")
        if started["busy"]:
            reply = ("I'm already on a chore, and I only run one at a time so runs can't collide. "
                     "Ask me again when it's finished.")
            self._send(200, json.dumps({"reply": reply, "toolEvents": [], "runId": started["run_id"],
                                        "busy": True}).encode())
            return
        task, run_id = started["task"], started["run_id"]
        nice = task.replace("-", " ")
        reply = (f"On it: **{nice}**.\n\nI'm running it now in a smol sandbox with a Notte browser. "
                 "The official grader checks the result, and I'll text you on WhatsApp when it's confirmed.")
        event = {"id": f"evt_{run_id}", "name": "start_chore", "args": {"task": task},
                 "result": {"run_id": run_id, "stack": "smol Cloud + Notte + official verifier"},
                 "status": "completed", "timestamp": now}
        chore = {"id": f"chore_{run_id}", "title": nice.capitalize(), "choreType": "cancel",
                 "status": "in_progress", "service": "Bayline", "amountCents": 0, "task": task, "runId": run_id}
        self._send(200, json.dumps({"reply": reply, "toolEvents": [event], "runId": run_id, "task": task,
                                    "mutations": {"createdChores": [chore], "updatedChores": []}}).encode())

    def do_GET(self):
        raw_path = self.path.split("?", 1)[0]
        if raw_path == "/api/policy/check":
            from urllib.parse import parse_qs, urlsplit
            query = parse_qs(urlsplit(self.path).query)
            cap = (query.get("cap") or [""])[0]
            result = policy_check((query.get("request") or [""])[0], (query.get("label") or [""])[0],
                                  int(cap) if cap.isdigit() else None)
            self._send(200, json.dumps(result).encode())
            return
        if raw_path.startswith("/api/agent/run/"):
            status = chat_run_status(raw_path.rsplit("/", 1)[-1])
            if status is None:
                self._send(404, b'{"error":"unknown run"}')
                return
            status.pop("started_epoch", None)
            if status.get("state") == "done":
                status["media"] = chat_run_media(status)
                run_ids = status.get("traceroot_run_ids") or []
                status["trace_url"] = trace_link(run_ids[0]) if run_ids else None
            self._send(200, json.dumps(status).encode())
            return
        is_app = raw_path.rstrip("/") == "/app" or raw_path.startswith(("/assets/", "/src/assets/"))
        if is_app and self._serve_app(raw_path):
            return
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
        page = PAGES.get(raw_path.rstrip("/") or "/")
        if page:
            try:
                html = (HTML_PATH.parent / page).read_text()
            except OSError:
                self._send(500, json.dumps({"error": f"{page} missing"}).encode())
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
