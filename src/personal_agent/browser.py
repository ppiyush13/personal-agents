"""A real browser the agent drives, either locally or in Notte's cloud.

The same agent code runs on both backends, so a demo that works on your laptop
works on Notte. Local Playwright is the offline default; set NOTTE_API_KEY and
BROWSER_BACKEND=notte to drive a hosted browser with live view and replays.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from playwright.sync_api import Page, sync_playwright

from .config import settings
from .tracing import observe


class BrowserError(RuntimeError):
    pass


class Browser:
    """Thin, selector-driven wrapper around one Playwright page."""

    def __init__(self, backend: str | None = None, headless: bool | None = None):
        self.backend = backend or settings.browser_backend
        self.headless = settings.headless if headless is None else headless
        self._pw: Any = None
        self._browser: Any = None
        self._session: Any = None
        self.page: Page | None = None

    # -- lifecycle ---------------------------------------------------------
    def __enter__(self) -> Browser:
        self.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.stop()

    def start(self) -> None:
        self._pw = sync_playwright().start()
        if self.backend == "notte":
            self._start_notte()
        else:
            self._browser = self._pw.chromium.launch(headless=self.headless)
            ctx = self._browser.new_context(viewport={"width": 1280, "height": 860})
            self.page = ctx.new_page()
        assert self.page is not None
        self.page.set_default_timeout(15_000)

    def _start_notte(self) -> None:
        from notte_sdk import NotteClient

        client = NotteClient(api_key=settings.notte_api_key) if settings.notte_api_key else NotteClient()
        self._session = client.Session()
        self._session.start()
        cdp_url = self._session.cdp_url()
        self._browser = self._pw.chromium.connect_over_cdp(cdp_url)
        ctx = self._browser.contexts[0]
        self.page = ctx.pages[0] if ctx.pages else ctx.new_page()
        # Keep the cloud session from idling out mid-demo.
        try:  # pragma: no cover
            self._session.set_idle_timeout(minutes=15)
        except Exception:
            pass

    def stop(self) -> None:
        try:
            if self._browser is not None:
                self._browser.close()
        finally:
            if self._session is not None:
                try:  # pragma: no cover
                    self._session.stop()
                except Exception:
                    pass
                self._session = None
            if self._pw is not None:
                self._pw.stop()
                self._pw = None
            self.page = None

    @property
    def live_url(self) -> str | None:
        if self._session is None:
            return None
        try:  # pragma: no cover
            return self._session.live_view()
        except Exception:
            return None

    # -- actions -----------------------------------------------------------
    @observe()
    def goto(self, path_or_url: str) -> None:
        url = path_or_url if "://" in path_or_url else settings.world_base_url.rstrip("/") + path_or_url
        assert self.page is not None
        self.page.goto(url, wait_until="domcontentloaded")
        self.page.wait_for_load_state("networkidle")

    def text(self, selector: str) -> str:
        assert self.page is not None
        node = self.page.locator(selector).first
        node.wait_for(state="visible")
        return (node.inner_text() or "").strip()

    def body_text(self) -> str:
        assert self.page is not None
        return self.page.locator("body").inner_text()

    def url(self) -> str:
        assert self.page is not None
        return self.page.url

    @observe()
    def click(self, selector: str) -> None:
        assert self.page is not None
        self.page.locator(selector).first.click()
        self.page.wait_for_load_state("domcontentloaded")

    @observe()
    def fill(self, selector: str, value: str) -> None:
        assert self.page is not None
        self.page.locator(selector).first.fill(value)

    @observe()
    def submit(self, selector: str) -> None:
        assert self.page is not None
        self.page.locator(selector).first.click()
        self.page.wait_for_load_state("domcontentloaded")

    def screenshot(self, path: str | Path) -> Path:
        assert self.page is not None
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        self.page.screenshot(path=str(out), full_page=True)
        return out

    def wait_for_text(self, pattern: str, timeout_ms: int = 8_000) -> str:
        assert self.page is not None
        needle = re.compile(pattern)
        self.page.wait_for_function(
            "p => new RegExp(p).test(document.body.innerText)", arg=pattern, timeout=timeout_ms
        )
        body = self.page.locator("body").inner_text()
        m = needle.search(body)
        if not m:
            raise BrowserError(f"text {pattern!r} not found")
        return m.group(0)

    def has(self, selector: str) -> bool:
        assert self.page is not None
        return self.page.locator(selector).count() > 0


@contextmanager
def open_browser(backend: str | None = None, headless: bool | None = None) -> Iterator[Browser]:
    browser = Browser(backend=backend, headless=headless)
    browser.start()
    try:
        yield browser
    finally:
        browser.stop()
