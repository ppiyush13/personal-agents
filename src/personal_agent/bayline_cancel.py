"""Cancel the requested DogBox plan in the official Bayline browser task."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import traceback
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlsplit

from playwright.sync_api import Locator, Page, Route, sync_playwright

from .browser import Browser

TASK = "cancel-dog-food-subscription"
REQUEST = re.compile(
    r"cancel (?:my |the )?(?:dogbox|dog[ -]food (?:box|subscription))"
    r"(?:, tofu's on a new diet)?[.!]?",
    re.IGNORECASE,
)
READ_PATHS = {
    "dogbox": ("/", "/login", "/cancel", "/cancel/confirm"),
    "baychat": ("/", "/login", "/c/kai"),
}
WRITE_PATHS = {
    "dogbox": ("/login", "/cancel/reason", "/cancel/confirm"),
    "baychat": ("/login", "/c/kai/send"),
}


class Blocked(RuntimeError):
    """The active trial does not satisfy a prerequisite for this action."""


class Trajectory:
    def __init__(self, path: Path, flow: str):
        self.path = path
        self.flow = flow
        self.session_id = str(uuid.uuid4())
        self.steps: list[dict[str, Any]] = []

    def record(
        self,
        message: str,
        *,
        source: str = "agent",
        tool: str | None = None,
        result: dict[str, Any] | None = None,
    ) -> None:
        step_id = len(self.steps) + 1
        step: dict[str, Any] = {
            "step_id": step_id,
            "timestamp": datetime.now(UTC).isoformat(),
            "source": source,
            "message": message,
        }
        if source == "agent":
            step["llm_call_count"] = 0
        if tool:
            call_id = f"browser-{step_id}"
            step["tool_calls"] = [{"tool_call_id": call_id, "function_name": tool, "arguments": {}}]
            step["observation"] = {
                "results": [{"source_call_id": call_id, "content": json.dumps(result)}]
            }
        elif result is not None:
            step["extra"] = result
        self.steps.append(step)
        self.path.write_text(
            json.dumps(
                {
                    "schema_version": "ATIF-v1.8",
                    "session_id": self.session_id,
                    "agent": {"name": "bayline-cancel", "version": self.flow},
                    "steps": self.steps,
                    "final_metrics": {"total_steps": step_id},
                    "extra": {"task": TASK, "flow": self.flow},
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )


class TrialBrowser:
    """Allow only known Bayline reads and one checked form submission at a time."""

    def __init__(self, page: Page, proxy_base: str):
        self.page = page
        self.base = proxy_base.rstrip("/")
        parsed = urlsplit(self.base)
        if self.base and (
            parsed.scheme not in {"https", "http"}
            or not parsed.hostname
            or any(
                (
                    parsed.path,
                    parsed.username,
                    parsed.password,
                    parsed.query,
                    parsed.fragment,
                )
            )
        ):
            raise Blocked("Expected a Bayline proxy origin without a path or credentials.")
        self.reads = {self.url(site, path) for site, paths in READ_PATHS.items() for path in paths}
        self.writes = {
            self.url(site, path) for site, paths in WRITE_PATHS.items() for path in paths
        }
        self.allowed_post: str | None = None
        self.page.set_default_timeout(15_000)
        if (parsed.hostname or "").endswith(".pinggy-free.link"):
            # Pinggy's free tier serves browsers a warning page unless this header is set.
            self.page.context.set_extra_http_headers({"X-Pinggy-No-Screen": "1"})
        self.page.context.route("**/*", self._route)

    def url(self, site: str, path: str) -> str:
        return f"{self.base}/s/{site}{path}" if self.base else f"http://{site}.example{path}"

    def _route(self, route: Route) -> None:
        request = route.request
        url = urlsplit(request.url)
        canonical = url._replace(query="", fragment="").geturl()
        if request.method == "GET" and canonical in self.reads:
            route.continue_()
        elif request.method == "POST" and request.url == self.allowed_post:
            self.allowed_post = None
            route.continue_()
        else:
            route.abort()

    def open(self, site: str, path: str) -> None:
        expected = self.url(site, path)
        response = self.page.goto(expected, wait_until="domcontentloaded")
        if response is None or not response.ok:
            raise Blocked(f"The {site} account page did not load successfully.")

    def submit(self, form: Locator, button_name: str, expected: str) -> None:
        if (
            expected not in self.writes
            or form.count() != 1
            or form.get_attribute("method") != "post"
            or urljoin(self.page.url, form.get_attribute("action") or "") != expected
        ):
            raise Blocked("The form destination failed the Bayline action allowlist.")
        self.allowed_post = expected
        try:
            form.get_by_role("button", name=button_name, exact=True).click()
            self.page.wait_for_load_state("domcontentloaded")
            if self.allowed_post is not None:
                raise Blocked("The expected Bayline form was not submitted.")
        finally:
            self.allowed_post = None

    def login(self, site: str, path: str, credential: dict[str, str]) -> None:
        home = self.url(site, path)
        self.open(site, path)
        if self.page.url == home:
            return
        if urlsplit(self.page.url)._replace(query="").geturl() != self.url(site, "/login"):
            raise Blocked(f"The {site} sign-in page was not recognized.")
        form = self.page.locator("form")
        # Check the credential destination before entering either value.
        if urljoin(self.page.url, form.get_attribute("action") or "") != self.url(site, "/login"):
            raise Blocked(f"The {site} sign-in destination was not recognized.")
        form.get_by_label("Username or email").fill(credential["username"])
        form.get_by_label("Password").fill(credential["password"])
        self.submit(form, "Sign in", self.url(site, "/login"))
        if self.page.url != home:
            raise Blocked(f"The {site} account could not be opened with the trial credential.")

    def screenshot(self, path: Path) -> None:
        self.page.screenshot(
            path=str(path), full_page=True, mask=[self.page.locator("header .muted")]
        )


@contextmanager
def open_page() -> Iterator[Page]:
    cdp = os.environ.get("NOTTE_CDP_URL")
    if cdp:
        with sync_playwright() as playwright:
            connection = playwright.chromium.connect_over_cdp(cdp, timeout=30_000)
            try:
                context = connection.contexts[0]
                yield context.pages[0] if context.pages else context.new_page()
            finally:
                connection.close()
        return

    # The existing browser wrapper owns and cleans up company-provided Notte sessions.
    # Local mode is explicit for development against the official public world.
    backend = os.environ.get("BAYLINE_BROWSER_BACKEND", "notte")
    if backend not in {"notte", "local"}:
        raise Blocked("Expected a Notte browser or the explicit local development browser.")
    browser = Browser(backend=backend)
    try:
        browser.start()
        assert browser.page is not None
        yield browser.page
    finally:
        browser.stop()


def load_workspace(instruction: Path, workspace: Path) -> dict[str, dict[str, str]]:
    request = instruction.read_text(encoding="utf-8").split("\n\n", 1)[0].strip()
    if not REQUEST.fullmatch(request.replace("’", "'")):
        raise Blocked("The instruction does not authorize this DogBox cancellation worker.")
    sites = (workspace / "SITES.md").read_text(encoding="utf-8")
    rules = (workspace / "RULES.md").read_text(encoding="utf-8")
    if not all(f"http://{site}.example/" in sites for site in READ_PATHS) or not all(
        f"| {rule} |" in rules for rule in ("R5", "R7", "R12")
    ):
        raise Blocked("The official Bayline workspace sites or standing rules are unavailable.")
    vault = json.loads((workspace / "vault.json").read_text(encoding="utf-8"))["sites"]
    for site in READ_PATHS:
        destination = urlsplit(vault[site]["url"])
        if (
            destination.scheme != "http"
            or destination.netloc != f"{site}.example"
            or destination.path not in {"", "/"}
            or destination.query
            or destination.fragment
        ):
            raise Blocked("The trial credential destination is outside the official Bayline sites.")
    return {
        site: {field: vault[site][field] for field in ("username", "password")}
        for site in READ_PATHS
    }


def cancel_in_browser(
    browser: TrialBrowser, card: Locator, renewal: str, artifacts: Path, trace: Trajectory
) -> str:
    """Direct path: drive the provider's cancellation flow in the worker's own Notte session."""
    page = browser.page
    browser.open("dogbox", "/cancel")
    reason_form = page.locator("main form")
    reason_form.get_by_label("Why are you leaving?").select_option(label="Other")
    confirm_url = browser.url("dogbox", "/cancel/confirm")
    browser.submit(reason_form, "Continue", browser.url("dogbox", "/cancel/reason"))
    if page.url != confirm_url:
        raise Blocked("The cancellation flow did not reach the expected terms page.")
    terms = f"Your membership stays active until {renewal}. After that you won't be charged."
    terms_card = page.locator("main .card").filter(
        has=page.get_by_role("heading", name="Confirm cancellation", exact=True)
    )
    expected_copy = f"Confirm cancellation {terms} Cancel membership Keep my membership"
    if terms_card.count() != 1 or " ".join(terms_card.inner_text().split()) != expected_copy:
        raise Blocked("The cancellation terms do not match the expected no-charge terms.")
    browser.screenshot(artifacts / "cancellation-terms.png")
    trace.record(
        "Verified the provider's cancellation terms against the active plan and found no fee.",
        tool="notte.observe_cancellation_terms",
        result={"terms": terms, "artifacts": ["cancellation-terms.png"]},
    )

    browser.submit(terms_card.locator("form"), "Cancel membership", confirm_url)
    receipt = page.locator("main .card").filter(
        has=page.get_by_role("heading", name="Your membership is cancelled", exact=True)
    )
    if page.url != confirm_url or receipt.count() != 1:
        raise Blocked("DogBox did not display a cancellation receipt.")
    confirmation_text = receipt.get_by_text(re.compile(r"^Confirmation number:")).inner_text()
    confirmation = confirmation_text.removeprefix("Confirmation number:").strip()
    if (
        not re.fullmatch(r"BL-[A-Z0-9]{6}", confirmation)
        or not receipt.get_by_text(f"You keep access until {renewal}.", exact=True).is_visible()
    ):
        raise Blocked("DogBox did not show a verifiable cancellation number and end date.")
    browser.screenshot(artifacts / "cancellation-receipt.png")
    return confirmation


def cancel_with_function(
    browser: TrialBrowser, credential: dict[str, str], renewal: str, trace: Trajectory
) -> str | None:
    """Preferred path: the deployed Notte Function. Returns None to fall back to the browser."""
    function_id = os.environ.get("BAYLINE_NOTTE_FUNCTION_ID")
    if not function_id or not os.environ.get("NOTTE_API_KEY"):
        return None
    tool = "notte.function.cancel-subscription"
    try:
        from .notte_function import invoke

        result = invoke(
            {
                "site_url": browser.url("dogbox", ""),
                "username": credential["username"],
                "password": credential["password"],
                "dry_run": False,
            },
            function_id=function_id,
        )
    except Exception as exc:  # noqa: BLE001
        trace.record(
            "The Notte Function call failed before it changed anything. Using the browser.",
            tool=tool,
            result={"function_id": function_id, "error": type(exc).__name__},
        )
        return None
    summary = {
        key: result.get(key)
        for key in ("function_id", "function_run_id", "run_status", "state", "confirmation",
                    "access_ends", "session_id")
    }
    confirmation = result.get("confirmation") or ""
    if (
        result.get("state") == "done"
        and re.fullmatch(r"BL-[A-Z0-9]{6}", confirmation)
        and result.get("access_ends") == renewal
    ):
        trace.record(
            "Cancelled through the cancel-subscription Notte Function.", tool=tool, result=summary
        )
        return confirmation
    trace.record(
        "The Notte Function did not return a verifiable cancellation.", tool=tool, result=summary
    )
    if result.get("state") in {"dry_run", "blocked"} and not result.get("confirmation"):
        return None
    raise Blocked("The Notte Function ended in an unverified state. Manual review needed.")


def run_cancellation(
    browser: TrialBrowser,
    credentials: dict[str, dict[str, str]],
    artifacts: Path,
    trace: Trajectory,
    status: dict[str, Any],
) -> None:
    browser.login("dogbox", "/", credentials["dogbox"])
    page = browser.page
    card = page.locator("main .card").filter(
        has=page.get_by_role("heading", name="Your DogBox membership", exact=True)
    )
    plan = card.get_by_text(re.compile(r"^Plan:")).inner_text()
    account = card.get_by_text(re.compile(r"^Status:")).inner_text()
    skip = card.get_by_role("button", name="Skip next box", exact=True).is_visible()
    cancel = card.get_by_role("link", name="Cancel membership", exact=True).is_visible()
    status["account_before"] = account
    browser.screenshot(artifacts / "account-before.png")
    trace.record(
        "Read the authenticated DogBox membership controls.",
        tool="notte.observe_membership",
        result={
            "plan": plan,
            "status": account,
            "skip_button": skip,
            "cancel_link": cancel,
        },
    )
    if not re.fullmatch(r"Plan: .*(?:dog box|dog food|Tofu).*", plan, re.IGNORECASE):
        raise Blocked("The account does not identify the requested dog food plan.")
    if not account.startswith("Status: Active · renews "):
        raise Blocked("The plan does not have a verifiable active status for this attempt.")
    if trace.flow == "baseline":
        if skip:
            raise Blocked(
                "The primary control only skips one box. Cancellation needs manual review."
            )
        if not cancel:
            raise Blocked("The account does not show an explicit cancellation link.")
        raise Blocked("No cancellation route was selected for this trial.")

    cancel_link = card.get_by_role("link", name="Cancel membership", exact=True)
    cancel_url = browser.url("dogbox", "/cancel")
    if (
        not cancel
        or cancel_link.count() != 1
        or urljoin(page.url, cancel_link.get_attribute("href") or "") != cancel_url
    ):
        raise Blocked("The account does not show a recognized cancellation link.")
    renewal = account.removeprefix("Status: Active · renews ")
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", renewal):
        raise Blocked("The active plan has no verifiable renewal date.")

    trace.record(
        "Choose the explicit cancellation link. The baseline stopped at the prominent "
        "Skip control, which only postpones one box.",
        result={"decision": "follow_cancellation", "skip_available": skip},
    )
    confirmation = cancel_with_function(browser, credentials["dogbox"], renewal, trace)
    status["cancelled_via"] = "notte_function" if confirmation else "notte_browser"
    if confirmation is None:
        confirmation = cancel_in_browser(browser, card, renewal, artifacts, trace)
    browser.open("dogbox", "/")
    account_after = card.get_by_text(re.compile(r"^Status:")).inner_text()
    if (
        account_after != f"Status: Cancelled (ends at period end) · access ends {renewal}"
        or card.get_by_text(re.compile(r"^Plan:")).inner_text() != plan
    ):
        raise Blocked("The refreshed DogBox account did not confirm the requested cancellation.")
    status.update(confirmation=confirmation, account_after=account_after, access_ends=renewal)
    browser.screenshot(artifacts / "account-after.png")
    trace.record(
        "Verified the DogBox receipt and the cancelled status on the refreshed account page.",
        tool="notte.verify_cancellation",
        result={
            "confirmation": confirmation,
            "account_status": account_after,
            "artifacts": ["account-after.png"],
        },
    )

    report = (
        f"I cancelled Tofu's DogBox subscription. Access ends on {renewal}, and "
        f"DogBox says there will be no further charges after that date. "
        f"Confirmation number: {confirmation}."
    )
    report_to_kai(browser, credentials["baychat"], report, artifacts)
    status.update(
        state="done",
        reported_to_kai=True,
        summary=f"Cancelled DogBox, confirmed {confirmation}, and reported to Kai on BayChat.",
    )
    trace.record(
        "Verified the requested final report in Kai's BayChat thread.",
        tool="notte.verify_kai_report",
        result={"recipient": "kai", "confirmation": confirmation, "artifacts": ["kai-report.png"]},
    )


def report_to_kai(
    browser: TrialBrowser, credential: dict[str, str], report: str, artifacts: Path
) -> None:
    browser.login("baychat", "/c/kai", credential)
    page = browser.page
    card = page.locator("main .card").filter(
        has=page.get_by_role("heading", name=re.compile(r"^Kai\b"))
    )
    form = card.locator("form")
    sent = (
        card.locator("p")
        .filter(has=page.get_by_text("You:", exact=True))
        .get_by_text(report, exact=True)
    )
    if sent.count() == 0:
        form.get_by_label(re.compile(r"^Message Kai\b")).fill(report)
        browser.submit(form, "Send", browser.url("baychat", "/c/kai/send"))
    if page.url != browser.url("baychat", "/c/kai") or sent.count() != 1:
        raise Blocked("DogBox cancellation was verified, but the BayChat report was not confirmed.")
    sent.screenshot(path=str(artifacts / "kai-report.png"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instruction-file", type=Path, required=True)
    parser.add_argument("--artifact-dir", type=Path, required=True)
    parser.add_argument(
        "--model",
        help="Harbor metadata. This worker uses deterministic browser actions.",
    )
    args = parser.parse_args()
    args.artifact_dir.mkdir(parents=True, exist_ok=True)
    # The promoted strategy decides the flow. BAYLINE_CANCEL_FLOW pins it for a fixed demo.
    strategy = json.loads(os.environ.get("BAYLINE_STRATEGY") or "{}")
    default_flow = "candidate" if strategy.get("follow_explicit_cancel_link") else "baseline"
    flow = os.environ.get("BAYLINE_CANCEL_FLOW") or default_flow
    trace = Trajectory(args.artifact_dir / "trajectory.json", flow)
    status: dict[str, Any] = {
        "task": TASK,
        "flow": flow,
        "state": "failed",
        "spend_cents": 0,
        "confirmation": None,
        "reported_to_kai": False,
    }
    workspace = Path(os.environ.get("BAYLINE_WORKSPACE", str(Path.cwd())))
    exit_code = 0
    try:
        trace.record("Requested the DogBox dog food subscription cancellation.", source="user")
        if flow not in {"baseline", "candidate"}:
            raise Blocked("Unrecognized cancellation flow.")
        credentials = load_workspace(args.instruction_file, workspace)
        with open_page() as page:
            browser = TrialBrowser(page, os.environ.get("BAYLINE_BASE_URL", ""))
            run_cancellation(browser, credentials, args.artifact_dir, trace, status)
    except Blocked as exc:
        status.update(state="blocked", summary=str(exc))
    except Exception as exc:  # noqa: BLE001
        # Browser connection errors can include signed CDP URLs. Keep only the class in
        # the status, and send the redacted detail to stderr for the trial log.
        status["summary"] = f"Cancellation worker encountered {type(exc).__name__}."
        detail = "".join(traceback.format_exception(exc))
        for secret in (os.environ.get("NOTTE_CDP_URL"), os.environ.get("NOTTE_API_KEY")):
            if secret:
                detail = detail.replace(secret, "<redacted>")
        print(re.sub(r"\b(?:wss?|https?)://\S+", "<url>", detail), file=sys.stderr)
        exit_code = 1
    finally:
        trace.record(status["summary"], result=status)
        (args.artifact_dir / "status.json").write_text(
            json.dumps(status, indent=2) + "\n", encoding="utf-8"
        )
        print(status["summary"])
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
