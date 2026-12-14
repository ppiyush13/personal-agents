"""Capture the Tabby product app (/app) for the README and build a slideshow GIF.

Usage: uv run python scripts/readme_product_screenshots.py   (dashboard server on :13130, `make app` built)
The chat frame shows the latest finished chat run in artifacts/chat/, rendered by the app itself.
"""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "docs" / "screenshots"
BASE = "http://127.0.0.1:13130/app"


def finished_run() -> dict | None:
    runs = sorted((REPO / "artifacts/chat").glob("chat-*.json"), key=lambda p: p.stat().st_mtime)
    for path in reversed(runs):
        run = json.loads(path.read_text())
        if run.get("state") == "done" and run.get("passed"):
            return run
    return None


def chat_state(run: dict) -> dict:
    """The app's saved state for one conversation, built from a real finished run."""
    spend = f"${(run.get('spend_cents') or 0) / 100:.2f}"
    nice = run["task"].replace("-", " ")
    done = (f"**Done.** {run.get('summary', '')}\n\n- Official grade: **1/1 trusted**\n"
            f"- Confirmation: **{run.get('confirmation') or '—'}**\n- Spent: **{spend}**\n"
            f"- WhatsApp: {'sent ✓' if (run.get('photon') or {}).get('sent') else 'not sent'}\n"
            f"- Took {run.get('seconds', '?')}s on smol Cloud + Notte")
    t = run.get("started", "")[:5]
    thread = {"id": "thread_readme", "title": run.get("request", nice)[:42], "updatedAt": t, "messages": [
        {"id": "m1", "role": "user", "text": run.get("request", nice), "timestamp": t},
        {"id": "m2", "role": "assistant", "timestamp": t,
         "text": f"On it: **{nice}**.\n\nI'm running it now in a smol sandbox with a Notte browser. "
                 "The official grader checks the result, and I'll text you on WhatsApp when it's confirmed.",
         "toolEvents": [{"id": "e1", "name": "start_chore", "args": {"task": run["task"]},
                         "result": {"run_id": run["run_id"]}, "status": "completed", "timestamp": t}]},
        {"id": "m3", "role": "assistant", "timestamp": run.get("updated", "")[:5], "text": done,
         "toolEvents": [
             {"id": "e2", "name": "official_grade", "args": {"task": run["task"]},
              "result": {"trusted_completion": 1, "failed": []}, "status": "completed", "timestamp": t},
             {"id": "e3", "name": "whatsapp_via_photon", "args": {},
              "result": {"sent": bool((run.get("photon") or {}).get("sent"))}, "status": "completed",
              "timestamp": t}]},
    ]}
    return {"threads": [thread], "activeThreadId": "thread_readme", "chores": [], "lessons": [],
            "approvalCapCents": 30000, "followExplicitCancelLink": True, "probeUnlinkedSections": True,
            "toolLog": [], "tone": "balanced", "theme": "light"}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    run = finished_run()
    shots: list[Path] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.goto(BASE, wait_until="networkidle")
        key = page.evaluate("Object.keys(localStorage).find(k => k.startsWith('tabby_personal_agent')) || 'tabby_personal_agent_v5'")
        if run:
            page.evaluate("([k, v]) => localStorage.setItem(k, v)", [key, json.dumps(chat_state(run))])

        def shot(name: str, route: str, action=None) -> None:
            page.goto(f"{BASE}#{route}", wait_until="networkidle")
            page.reload(wait_until="networkidle")
            page.wait_for_timeout(1500)
            if action:
                action()
            path = OUT / f"tabby-app-{name}.png"
            page.screenshot(path=str(path))
            shots.append(path)

        shot("home", "home")
        if run:
            shot("chat", "chat")

        def open_evidence() -> None:
            page.get_by_text("Rebook cancelled flight", exact=False).first.click()
            page.wait_for_timeout(1200)
            page.keyboard.press("ArrowRight")
            page.keyboard.press("ArrowRight")
            page.wait_for_timeout(900)

        shot("tasks", "tasks")
        shot("evidence", "tasks", open_evidence)
        shot("safety", "safety")
        shot("skills", "skills")
        browser.close()
    frames = [Image.open(p).convert("RGB").resize((960, 675), Image.LANCZOS) for p in shots]
    frames = [f.quantize(colors=128, method=Image.MEDIANCUT) for f in frames]
    frames[0].save(OUT / "tabby-app-tour.gif", save_all=True, append_images=frames[1:],
                   duration=2800, loop=0, optimize=True)
    for p in [*shots, OUT / "tabby-app-tour.gif"]:
        print(p.name, f"{p.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
