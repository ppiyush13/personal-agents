"""Capture the dashboard tabs for the README and build a slideshow GIF from them.

Usage: uv run python scripts/readme_screenshots.py   (dashboard must be running on :13130)
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[1] / "docs" / "screenshots"
BASE = "http://127.0.0.1:13130/"
TABS = (("overview", ""), ("score-history", "history"), ("public-chores", "chores"),
        ("specialist-demo", "demo"), ("self-improvement", "improvements"))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    shots: list[Path] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 900}, device_scale_factor=1)
        page.add_init_script("localStorage.setItem('kai-dashboard-theme', 'light')")
        for name, route in TABS:
            page.goto(BASE + (f"#{route}" if route else ""), wait_until="networkidle")
            page.wait_for_timeout(2500)  # let entrance animations settle
            path = OUT / f"tabby-{name}.png"
            page.screenshot(path=str(path))
            shots.append(path)
            if route == "chores":
                page.get_by_text("Pay rent", exact=True).first.click()
                page.wait_for_timeout(1500)
                page.keyboard.press("ArrowRight")  # past the replay video to a screenshot
                page.keyboard.press("ArrowRight")
                page.wait_for_timeout(1200)
                path = OUT / "tabby-chore-evidence.png"
                page.screenshot(path=str(path))
                shots.append(path)
                page.keyboard.press("Escape")
                page.keyboard.press("Escape")
                page.wait_for_timeout(600)
        browser.close()
    frames = [Image.open(p).convert("RGB").resize((960, 675), Image.LANCZOS) for p in shots]
    frames = [f.quantize(colors=128, method=Image.MEDIANCUT) for f in frames]
    frames[0].save(OUT / "tabby-tour.gif", save_all=True, append_images=frames[1:],
                   duration=2800, loop=0, optimize=True)
    for p in [*shots, OUT / "tabby-tour.gif"]:
        print(p.name, f"{p.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
