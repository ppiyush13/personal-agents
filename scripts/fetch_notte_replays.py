"""Download Notte session replays (MP4) for the dashboard's per-chore carousel.

    uv run --env-file .env python scripts/fetch_notte_replays.py

Read-only against Notte: it asks for the replay of sessions that already
finished and downloads the MP4. It never starts a session. Files land in
artifacts/notte-replays/<session_id>.mp4 (git-ignored); existing files are
skipped, so re-running only fetches what is new (e.g. the held-out sweep).
The presigned URLs are used once and never printed or stored.
"""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

from notte_sdk import NotteClient

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "artifacts"
CACHE = ARTIFACTS / "notte-replays"
SWEEPS = ("graded-sweep-lesson-set.json", "graded-sweep-heldout.json")


def load(path: Path) -> dict:
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def session_ids() -> dict[str, str]:
    """session id -> short label, for the official sweeps and the latest demo."""
    found: dict[str, str] = {}
    for name in SWEEPS:
        for row in load(ARTIFACTS / name).get("results") or []:
            grade = row.get("grade_json") if isinstance(row, dict) else None
            if not grade:
                continue
            links = load((ROOT / grade).parent / "links.json")
            if links.get("notte.session_id"):
                found[links["notte.session_id"]] = f"{name}:{row.get('task')}"
    demo = ARTIFACTS / "demo"
    runs = sorted(p for p in demo.glob("*/summary.json")) if demo.is_dir() else []
    if runs:
        summary = load(runs[-1])
        if summary.get("notte_session_id"):
            found[summary["notte_session_id"]] = f"demo:{runs[-1].parent.name}:worker"
        function_session = (summary.get("notte_function") or {}).get("session_id")
        if function_session:
            found[function_session] = f"demo:{runs[-1].parent.name}:function"
    return found


def main() -> int:
    CACHE.mkdir(parents=True, exist_ok=True)
    client = NotteClient()
    failures = 0
    for session_id, label in session_ids().items():
        target = CACHE / f"{session_id}.mp4"
        if target.is_file() and target.stat().st_size > 0:
            print(f"cached   {label}")
            continue
        try:
            replay = client.sessions.replay(session_id, wait=False)
        except Exception as exc:  # noqa: BLE001 - report what the API said and move on
            failures += 1
            print(f"no replay {label}: {type(exc).__name__}: {str(exc)[:200]}")
            continue
        if not replay.mp4_url:
            failures += 1
            print(f"no mp4   {label}: replay has no mp4_url")
            continue
        partial = target.with_suffix(".part")
        try:
            with urllib.request.urlopen(replay.mp4_url, timeout=120) as response, partial.open("wb") as out:
                while chunk := response.read(1 << 16):
                    out.write(chunk)
            partial.replace(target)
        except OSError as exc:
            failures += 1
            partial.unlink(missing_ok=True)
            print(f"failed   {label}: {type(exc).__name__}")
            continue
        seconds = (replay.video_duration_ms or 0) / 1000
        print(f"saved    {label}: {target.stat().st_size / 1e6:.1f} MB, {seconds:.0f}s")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
