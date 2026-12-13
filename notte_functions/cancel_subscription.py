"""Notte Function: cancel a subscription on a member site, with a read-only dry run.

Deployed with `uv run python -m personal_agent.notte_function deploy`. The entry point
is `run()`; its parameters are the variables a caller passes. No credentials live in
this file: `username` and `password` arrive as run variables.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urljoin, urlsplit

from notte_sdk import NotteClient
from playwright.sync_api import Locator, Page, Route, sync_playwright
from playwright.sync_api import TimeoutError as PlaywrightTimeout

CANCEL = re.compile(r"cancel", re.IGNORECASE)
# Controls that postpone or retain the plan instead of ending it. Never clicked.
DECOY = re.compile(r"skip|pause|keep|stay|snooze|resume|never\s*mind|go back", re.IGNORECASE)
CONFIRMATION = re.compile(r"Confirmation number:\s*([A-Z]{2}-[A-Z0-9]{6})")
ACCESS_ENDS = re.compile(r"keep access until\s*([0-9]{4}-[0-9]{2}-[0-9]{2})", re.IGNORECASE)
# Pinggy's free tier serves browsers an interstitial unless this header is present.
EXTRA_HEADERS = {"X-Pinggy-No-Screen": "1"}
TIMEOUT_MS = 15_000


class Blocked(Exception):
    """The page did not offer a safe, recognizable way to continue."""


def _truthy(value: Any) -> bool:
    # Variables arrive as plain JSON values, and sometimes as strings.
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)


def _text(locator: Locator) -> str:
    return " ".join((locator.inner_text() or "").split())


def _heading(page: Page) -> str | None:
    headings = page.get_by_role("heading")
    return _text(headings.first) if headings.count() else None


def _cancel_control(scope: Page | Locator, roles: tuple[str, ...]) -> Locator:
    """The one visible control whose text says cancel and is not a skip/pause/keep decoy."""
    for role in roles:
        found = scope.get_by_role(role, name=CANCEL)
        matches = [
            found.nth(i)
            for i in range(found.count())
            if found.nth(i).is_visible() and not DECOY.search(_text(found.nth(i)))
        ]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            raise Blocked(f"More than one cancellation {role} is visible.")
    raise Blocked("No cancellation control is visible.")


def _click_and_load(page: Page, control: Locator) -> None:
    label = _text(control) or control.get_attribute("value") or ""
    if DECOY.search(label):
        raise Blocked(f"Refused to click a retention control: {label!r}.")
    with page.expect_navigation(wait_until="domcontentloaded"):
        control.click()


def _guard(page: Page, origin: str, prefix: str, dry_run: bool) -> None:
    """Keep every request on the target site, and keep a dry run read-only."""

    def handle(route: Route) -> None:
        request = route.request
        url = request.url
        read = request.method == "GET" and url.startswith(origin + "/")
        write = request.method == "POST" and not dry_run and url.startswith(prefix + "/")
        if read or write:
            route.continue_()
        else:
            route.abort()

    page.context.route("**/*", handle)


def _cancel(page: Page, site: str, username: str, password: str, steps: list[dict]) -> dict:
    def step(action: str, **detail: Any) -> None:
        steps.append({"step": len(steps) + 1, "action": action, "url": page.url, **detail})

    form = page.locator("form").filter(has=page.get_by_label("Password"))
    if form.count() != 1:
        raise Blocked("The sign-in form was not recognized.")
    action = urljoin(page.url, form.get_attribute("action") or "")
    # Check where the credentials would go before typing either value.
    if not action.startswith(site + "/"):
        raise Blocked("The sign-in form posts outside the requested site.")
    form.get_by_label("Username or email").fill(username)
    form.get_by_label("Password").fill(password)
    _click_and_load(page, form.get_by_role("button", name="Sign in"))
    if urlsplit(page.url).path.rstrip("/").endswith("/login"):
        raise Blocked("Sign-in was not accepted.")
    step("signed_in", heading=_heading(page))

    decoys = page.get_by_role("button", name=DECOY)
    skipped = [_text(decoys.nth(i)) for i in range(decoys.count())]
    link = _cancel_control(page, ("link", "button"))
    step("chose_cancel_control", chosen=_text(link), ignored_controls=skipped)
    _click_and_load(page, link)
    step("opened_cancellation", heading=_heading(page))

    reason = page.get_by_role("combobox")
    if reason.count() == 1:
        reason.select_option(label="Other")
        _click_and_load(page, page.get_by_role("button", name="Continue", exact=True))
        step("gave_reason", reason="Other", heading=_heading(page))

    terms = _text(page.locator("main")) if page.locator("main").count() else None
    confirm = _cancel_control(page, ("button",))
    step("read_terms", terms=terms, chosen=_text(confirm))
    _click_and_load(page, confirm)

    body = _text(page.locator("body"))
    confirmation = CONFIRMATION.search(body)
    access_ends = ACCESS_ENDS.search(body)
    step("read_receipt", heading=_heading(page))
    if not confirmation or not access_ends:
        raise Blocked("The site did not show a cancellation receipt.")
    return {
        "state": "done",
        "confirmation": confirmation.group(1),
        "access_ends": access_ends.group(1),
    }


def run(site_url: str, username: str = "", password: str = "", dry_run: bool = True):
    """Cancel the signed-in member's subscription and return the site's receipt.

    Args:
        site_url: Base URL of the member site, for example https://host/s/shop.
        username: Account username or email. Not needed for a dry run.
        password: Account password. Not needed for a dry run.
        dry_run: When true (the default), only load the sign-in page and report its
            title and heading. Nothing is filled in or submitted.
    """
    dry_run = _truthy(dry_run)
    site = str(site_url).rstrip("/")
    parts = urlsplit(site)
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        raise ValueError("site_url must be an http(s) URL")
    origin = f"{parts.scheme}://{parts.netloc}"

    steps: list[dict] = []
    out: dict[str, Any] = {
        "state": "failed",
        "confirmation": None,
        "access_ends": None,
        "session_id": None,
        "steps": steps,
    }
    client = NotteClient()
    with client.Session(idle_timeout_minutes=2, max_duration_minutes=5) as session:
        out["session_id"] = session.session_id
        with sync_playwright() as playwright:
            browser = playwright.chromium.connect_over_cdp(session.cdp_url(), timeout=30_000)
            try:
                context = browser.contexts[0]
                page = context.pages[0] if context.pages else context.new_page()
                page.set_default_timeout(TIMEOUT_MS)
                context.set_extra_http_headers(EXTRA_HEADERS)
                _guard(page, origin, site, dry_run)

                response = page.goto(site + "/", wait_until="domcontentloaded")
                status = response.status if response else None
                title, heading = page.title(), _heading(page)
                steps.append(
                    {
                        "step": 1,
                        "action": "opened_site",
                        "url": page.url,
                        "http_status": status,
                        "title": title,
                        "heading": heading,
                    }
                )
                if dry_run:
                    out.update(state="dry_run", title=title, heading=heading, url=page.url)
                elif response is None or not response.ok:
                    out.update(state="blocked", summary="The site did not load.")
                elif not username or not password:
                    out.update(state="blocked", summary="username and password are required.")
                else:
                    out.update(_cancel(page, site, username, password, steps))
            except Blocked as exc:
                out.update(state="blocked", summary=str(exc))
            except Exception as exc:  # noqa: BLE001
                # Browser errors can quote signed session URLs. Report the class only.
                kind = "a timeout" if isinstance(exc, PlaywrightTimeout) else "an error"
                out.update(state="failed", summary=f"A browser step ended with {kind}.")
            finally:
                browser.close()
    return out
