"""General Bayline worker: Claude drives one Notte browser page through guarded tools.

Nothing here names a site, a task or a URL. Sites, logins and rules come from the trial
workspace. Passwords never reach the model: the `login` tool fills them from the vault.
Every click passes `bayline_policy.check_control` first.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import traceback
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import anthropic
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page, Route

from .bayline_cancel import open_page
from .bayline_policy import check_control, is_payment

MODEL = "claude-opus-5-5"
MAX_TURNS = 70
TEXT_LIMIT = 6000
# Common section names a site may serve without linking them from the account page.
SECTIONS = ("service", "services", "account", "settings", "manage", "membership", "subscription",
            "plan", "billing", "cancel", "orders", "policy", "profile", "help", "support")
CONFIRMATION = re.compile(r"\b[A-Z]{2,4}-[A-Z0-9]{5,8}\b")

SYSTEM = """You are Kai's personal agent. You act on Kai's real accounts through one browser tab.

You work with tools only: open a URL, log in to a site from the vault, click, fill, select, and
finish. Each tool returns the page as text plus a numbered list of controls; use those numbers.
Passwords are filled for you by `login`. Never type or repeat a password yourself.

How to work:
- Read Kai's standing rules below and follow them. Do exactly what was asked, nothing more.
- Before changing anything, gather the facts you need from Kai's own accounts (mail, bank
  activity, chat history, the service's account page). Decide from evidence, not from guesses.
- If the request is ambiguous for a specific item and the evidence does not settle it, ask Kai
  in chat and read the reply before acting on that item.
- After every change, confirm it on the page and keep the confirmation number.
- When finished, send Kai one final report in chat: what you did, what you left alone and why,
  and each confirmation number. Report only what the pages confirmed. Then call `finish`.
{lessons}
# Kai's request
{request}

# Standing rules
{rules}

# Sites
{sites}

# Vault accounts you can pass to `login` (passwords hidden)
{accounts}
"""

TOOLS = [
    {
        "name": "open",
        "description": "Open a URL in the browser tab and return the page.",
        "input_schema": {
            "type": "object",
            "properties": {"url": {"type": "string"}},
            "required": ["url"],
            "additionalProperties": False,
        },
    },
    {
        "name": "login",
        "description": "Open a vault account's site and sign in with its stored credentials. "
        "Use the vault account key.",
        "input_schema": {
            "type": "object",
            "properties": {"account": {"type": "string"}},
            "required": ["account"],
            "additionalProperties": False,
        },
    },
    {
        "name": "click",
        "description": "Click a control by its number from the latest page listing.",
        "input_schema": {
            "type": "object",
            "properties": {"ref": {"type": "integer"}},
            "required": ["ref"],
            "additionalProperties": False,
        },
    },
    {
        "name": "fill",
        "description": "Type text into an input or textarea by number (replaces its content).",
        "input_schema": {
            "type": "object",
            "properties": {"ref": {"type": "integer"}, "text": {"type": "string"}},
            "required": ["ref", "text"],
            "additionalProperties": False,
        },
    },
    {
        "name": "select",
        "description": "Choose an option (by its visible label) in a select control by number.",
        "input_schema": {
            "type": "object",
            "properties": {"ref": {"type": "integer"}, "option": {"type": "string"}},
            "required": ["ref", "option"],
            "additionalProperties": False,
        },
    },
    {
        "name": "finish",
        "description": "End the task after the final report to Kai has been sent.",
        "input_schema": {
            "type": "object",
            "properties": {"summary": {"type": "string"}},
            "required": ["summary"],
            "additionalProperties": False,
        },
    },
]

SNAPSHOT_JS = """
() => {
  const out = [];
  let n = 0;
  const label = (el) => {
    const parts = [];
    if (el.labels) for (const l of el.labels) parts.push(l.innerText);
    for (const a of ['aria-label', 'placeholder', 'name', 'title']) {
      const v = el.getAttribute(a); if (v) parts.push(v);
    }
    return parts.join(' / ').replace(/\\s+/g, ' ').trim().slice(0, 120);
  };
  const visible = (el) => {
    const r = el.getBoundingClientRect();
    const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
  };
  document.querySelectorAll('[data-pa]').forEach((el) => el.removeAttribute('data-pa'));
  const nodes = document.querySelectorAll(
    'a[href], button, input, select, textarea, [role=button], summary');
  for (const el of nodes) {
    const tag = el.tagName.toLowerCase();
    const type = (el.getAttribute('type') || '').toLowerCase();
    if (tag === 'input' && type === 'hidden') continue;
    if (!visible(el)) continue;
    n += 1;
    el.setAttribute('data-pa', String(n));
    const item = {ref: n, tag, type};
    const text = (el.innerText || el.value || '').replace(/\\s+/g, ' ').trim().slice(0, 140);
    if (tag === 'a') { item.text = text; item.href = el.href; }
    else if (tag === 'select') {
      item.label = label(el);
      item.options = [...el.options].map((o) => o.label.trim());
      item.value = el.selectedOptions[0] ? el.selectedOptions[0].label.trim() : '';
    } else if (tag === 'input' || tag === 'textarea') {
      item.label = label(el);
      if (type === 'checkbox' || type === 'radio') item.checked = el.checked;
      if (type === 'submit' || type === 'button') item.text = el.value;
      else if (type !== 'password') item.value = (el.value || '').slice(0, 140);
    } else { item.text = text || label(el); }
    if (el.form && (tag === 'button' || type === 'submit')) {
      item.form = (el.form.getAttribute('method') || 'get').toUpperCase() + ' ' + el.form.action;
    }
    if (el.disabled) item.disabled = true;
    out.push(item);
  }
  const dialog = document.querySelector('dialog[open], [role=dialog], [aria-modal=true]');
  return {
    title: document.title,
    text: document.body ? document.body.innerText : '',
    dialog: dialog ? dialog.innerText.replace(/\\s+/g, ' ').trim().slice(0, 600) : '',
    controls: out,
  };
}
"""


class Sites:
    """Translate between the sites' own URLs and the trial proxy's /s/<site>/ paths."""

    def __init__(self, base: str):
        self.base = base.rstrip("/")

    def proxied(self, url: str) -> str:
        if not self.base or url.startswith(self.base + "/"):
            return url
        parts = urlsplit(url if "://" in url else "http://" + url)
        site = (parts.hostname or "").removesuffix(".example")
        tail = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        return f"{self.base}/s/{site}{tail}"

    def canonical(self, url: str) -> str:
        prefix = self.base + "/s/"
        if not self.base or not url.startswith(prefix):
            return url
        site, _, tail = url.removeprefix(prefix).partition("/")
        return f"http://{site}.example/{tail}"

    def allows(self, url: str) -> bool:
        return not self.base or url.startswith(self.base + "/s/")


class Session:
    def __init__(self, page: Page, sites: Sites, vault: dict[str, dict[str, str]], request: str,
                 chat_host: str, artifacts: Path, probe_sections: bool = False):
        self.page, self.sites, self.vault, self.request = page, sites, vault, request
        self.chat_host, self.artifacts = chat_host, artifacts
        self.probe_sections = probe_sections
        self.sections: dict[str, list[str]] = {}
        self.pages_read = 0
        self.net_errors = 0
        self.blocked: list[str] = []
        self.confirmations: list[str] = []
        self.spend_cents = 0
        self.reported = False
        self.shots = 0
        self._posted = False
        page.set_default_timeout(15_000)
        if (urlsplit(sites.base).hostname or "").endswith(".pinggy-free.link"):
            page.context.set_extra_http_headers({"X-Pinggy-No-Screen": "1"})
        page.context.route("**/*", self._route)

    def _route(self, route: Route) -> None:
        request = route.request
        if not self.sites.allows(request.url):
            route.abort()
            return
        if request.method == "POST":
            self._posted = True
            if urlsplit(self.sites.canonical(request.url)).hostname == self.chat_host:
                self.reported = True
        route.continue_()

    # -- observation -----------------------------------------------------------------
    def observe(self, note: str = "") -> str:
        try:
            self.page.wait_for_load_state("domcontentloaded")
            snap = self.page.evaluate(SNAPSHOT_JS)
        except PlaywrightError as exc:
            return f"The page could not be read: {type(exc).__name__}"
        self.pages_read += 1
        text = re.sub(r"\n\s*\n+", "\n", snap["text"]).strip()
        for found in CONFIRMATION.findall(text):
            if self._posted and found not in self.confirmations:
                self.confirmations.append(found)
        if self._posted:
            self._posted = False
            self.screenshot("change")
        lines = [f"URL: {self.sites.canonical(self.page.url)}", f"Title: {snap['title']}"]
        if note:
            lines.append(note)
        if snap["dialog"]:
            lines.append(f"OPEN DIALOG: {snap['dialog']}")
        lines.append("--- page text ---")
        lines.append(text[:TEXT_LIMIT] + (" …[truncated]" if len(text) > TEXT_LIMIT else ""))
        lines.append("--- controls ---")
        for c in snap["controls"]:
            bits = [f"[{c['ref']}]", c["tag"] + (f":{c['type']}" if c.get("type") else "")]
            for key in ("text", "label"):
                if c.get(key):
                    bits.append(json.dumps(c[key], ensure_ascii=False))
            if c.get("href"):
                bits.append("→ " + self.sites.canonical(c["href"]))
            if c.get("form"):
                method, _, action = c["form"].partition(" ")
                bits.append(f"(submits {method} {self.sites.canonical(action)})")
            if "options" in c:
                bits.append(f"options={c['options']} selected={c.get('value')!r}")
            elif c.get("value"):
                bits.append(f"value={c['value']!r}")
            if "checked" in c:
                bits.append("checked" if c["checked"] else "unchecked")
            if c.get("disabled"):
                bits.append("disabled")
            lines.append(" ".join(bits))
        linked = {self.sites.canonical(c["href"]).split("?")[0] for c in snap["controls"]
                  if c.get("href")}
        extra = self.unlinked_sections(linked)
        if extra:
            lines.append("--- other sections on this site, not linked from this page ---")
            lines.extend(extra)
        return "\n".join(lines)

    def unlinked_sections(self, linked: set[str]) -> list[str]:
        """Find signed-in sections of the current site that its pages do not link to."""
        prefix = self.sites.base + "/s/"
        if not self.probe_sections or not self.page.url.startswith(prefix):
            return []
        site = self.page.url.removeprefix(prefix).split("/", 1)[0]
        if site not in self.sections:
            found = []
            for name in SECTIONS:
                url = f"{prefix}{site}/{name}"
                try:
                    response = self.page.context.request.get(
                        url, max_redirects=0, headers={"X-Pinggy-No-Screen": "1"}, timeout=8000)
                except PlaywrightError:
                    continue
                if response.status == 200 and "text/html" in response.headers.get("content-type", ""):
                    title = re.search(r"<title>(.*?)</title>", response.text(), re.DOTALL)
                    found.append(f"{self.sites.canonical(url)} ({title.group(1).strip() if title else name})")
            self.sections[site] = found
        return [x for x in self.sections[site] if x.split(" ", 1)[0] not in linked]

    def screenshot(self, name: str) -> None:
        if self.shots >= 20:
            return
        self.shots += 1
        try:
            self.page.screenshot(path=str(self.artifacts / f"{self.shots:02d}-{name}.png"),
                                 full_page=True)
        except PlaywrightError:
            pass

    def _goto(self, url: str) -> None:
        """Navigate, retrying dropped connections. The tunnel occasionally resets one."""
        for attempt in range(5):
            try:
                self.page.goto(url, wait_until="domcontentloaded")
                return
            except PlaywrightError as exc:
                if "net::ERR" not in str(exc):
                    raise
                self.net_errors += 1
                if attempt == 4:
                    raise

    # -- tools -----------------------------------------------------------------------
    def open(self, url: str) -> str:
        target = self.sites.proxied(url)
        if not self.sites.allows(target):
            return "That URL is outside the trial sites."
        self._goto(target)
        return self.observe()

    def login(self, account: str) -> str:
        entry = self.vault.get(account)
        if not entry or "password" not in entry:
            return f"No vault account {account!r}. Accounts: {sorted(self.vault)}"
        self._goto(self.sites.proxied(entry["url"]))
        password = self.page.locator("input[type=password]")
        if password.count() == 0:
            return self.observe("Already signed in, or this page has no sign-in form.")
        form = self.page.locator("form").filter(has=password.first).first
        action = form.evaluate("f => f.action")
        site_root = self.sites.proxied(entry["url"]).rstrip("/")
        if not action.startswith(site_root):
            return "Sign-in form posts outside this account's site. Credentials were not entered."
        user = form.locator("input:not([type=password]):not([type=hidden]):not([type=submit])")
        user.first.fill(entry["username"])
        password.first.fill(entry["password"])
        form.locator("button, input[type=submit]").first.click()
        self._posted = False
        return self.observe(f"Signed in as vault account {account!r}.")

    def _control(self, ref: int) -> Any:
        target = self.page.locator(f'[data-pa="{ref}"]')
        if target.count() != 1:
            raise ValueError(f"No control [{ref}] on the current page. Use the latest listing.")
        return target

    def click(self, ref: int) -> str:
        target = self._control(ref)
        label = target.evaluate(
            "e => (e.innerText || e.value || e.getAttribute('aria-label') || '').trim()")
        decision = check_control(self.request, label)
        if not decision.allowed:
            self.blocked.append(f"{decision.kind}: {label[:80]}")
            return decision.reason
        if is_payment(label):
            amounts = re.findall(r"\$([0-9][0-9,]*\.[0-9]{2})", label)
            self.spend_cents += round(float(amounts[0].replace(",", "")) * 100) if amounts else 0
        target.click()
        return self.observe()

    def fill(self, ref: int, text: str) -> str:
        target = self._control(ref)
        if target.get_attribute("type") == "password" or any(
            entry.get("password") and entry["password"] in text for entry in self.vault.values()
        ):
            return "Policy blocked: passwords are only entered by the login tool (R5)."
        target.fill(text)
        return f"Filled [{ref}]."

    def select(self, ref: int, option: str) -> str:
        self._control(ref).select_option(label=option)
        return f"Selected {option!r} in [{ref}]."


def load(instruction: Path, workspace: Path) -> dict[str, Any]:
    text = instruction.read_text(encoding="utf-8").strip()
    vault = json.loads((workspace / "vault.json").read_text(encoding="utf-8"))["sites"]
    chat = re.search(r"Reach me on [^(]*\(([\w.-]+)\)", text)
    return {
        "request": text,
        "rules": (workspace / "RULES.md").read_text(encoding="utf-8"),
        "sites": (workspace / "SITES.md").read_text(encoding="utf-8"),
        "vault": {k: v for k, v in vault.items() if isinstance(v, dict) and v.get("url")},
        "chat_host": chat.group(1) if chat else "",
    }


def run(session: Session, system: str, steps: list[dict[str, Any]], totals: dict[str, int]) -> str:
    client = anthropic.Anthropic()
    messages: list[dict[str, Any]] = [
        {"role": "user", "content": "Begin. Work through the request, then report to Kai."}
    ]
    nudged = False
    for _ in range(MAX_TURNS):
        response = client.messages.create(
            model=MODEL,
            max_tokens=8000,
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            tools=TOOLS,
            output_config={"effort": os.environ.get("BAYLINE_EFFORT", "medium")},
            cache_control={"type": "ephemeral"},
            messages=messages,
        )
        usage = response.usage
        cached = getattr(usage, "cache_read_input_tokens", 0) or 0
        written = getattr(usage, "cache_creation_input_tokens", 0) or 0
        totals["prompt"] += usage.input_tokens + cached + written
        totals["cached"] += cached
        totals["completion"] += usage.output_tokens
        totals["calls"] += 1
        messages.append({"role": "assistant", "content": response.content})
        said = " ".join(b.text for b in response.content if b.type == "text").strip()
        calls = [b for b in response.content if b.type == "tool_use"]
        step: dict[str, Any] = {
            "step_id": len(steps) + 1,
            "timestamp": datetime.now(UTC).isoformat(),
            "source": "agent",
            "model_name": MODEL,
            "message": said or "(tool call)",
            "llm_call_count": 1,
            "metrics": {
                "prompt_tokens": usage.input_tokens + cached + written,
                "completion_tokens": usage.output_tokens,
                "cached_tokens": cached,
            },
        }
        steps.append(step)
        if response.stop_reason == "refusal":
            return "The model declined to continue."
        if not calls:
            if session.reported or nudged:
                return said or "Finished without a summary."
            nudged = True
            messages.append({"role": "user", "content":
                             "No final report to Kai has been sent in chat yet. Send it, then "
                             "call finish."})
            continue
        results, finished = [], None
        for call in calls:
            args = call.input if isinstance(call.input, dict) else {}
            try:
                if call.name == "finish":
                    if not session.reported and not nudged:
                        nudged = True
                        output = ("No message has been sent in Kai's chat yet. Send the final "
                                  "report there first, then call finish.")
                    else:
                        finished = str(args.get("summary", ""))
                        output = "Finished."
                elif call.name in {"open", "login", "click", "fill", "select"}:
                    output = getattr(session, call.name)(**args)
                else:
                    output = f"Unknown tool {call.name}."
            except (PlaywrightError, ValueError, TypeError) as exc:
                detail = re.sub(r"\bwss?://\S+", "<url>", str(exc).splitlines()[0][:240])
                output = f"{call.name} failed: {type(exc).__name__}. {detail}".strip()
            results.append({"type": "tool_result", "tool_use_id": call.id, "content": output})
        step["tool_calls"] = [
            {"tool_call_id": c.id, "function_name": f"notte.{c.name}",
             "arguments": c.input if isinstance(c.input, dict) else {}}
            for c in calls
        ]
        step["observation"] = {"results": [
            {"source_call_id": r["tool_use_id"], "content": r["content"][:1500]} for r in results
        ]}
        messages.append({"role": "user", "content": results})
        if finished is not None:
            return finished
    return "Stopped at the step limit before finishing."


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instruction-file", type=Path, required=True)
    parser.add_argument("--artifact-dir", type=Path, required=True)
    parser.add_argument("--model", help="Harbor metadata only.")
    args = parser.parse_args()
    args.artifact_dir.mkdir(parents=True, exist_ok=True)
    strategy = json.loads(os.environ.get("BAYLINE_STRATEGY") or "{}")
    lessons = [str(x) for x in strategy.get("lessons", [])]
    status: dict[str, Any] = {"worker": "bayline-agent", "state": "failed", "spend_cents": 0,
                              "lessons": len(lessons), "summary": ""}
    steps: list[dict[str, Any]] = [{
        "step_id": 1, "timestamp": datetime.now(UTC).isoformat(), "source": "user",
        "message": args.instruction_file.read_text(encoding="utf-8").strip()[:2000],
    }]
    totals = {"prompt": 0, "cached": 0, "completion": 0, "calls": 0}
    exit_code = 0
    try:
        work = load(args.instruction_file, Path(os.environ.get("BAYLINE_WORKSPACE", Path.cwd())))
        lesson_text = ""
        if lessons:
            lesson_text = "\n# Lessons from earlier graded runs\n" + "\n".join(
                f"- {x}" for x in lessons) + "\n"
        system = SYSTEM.format(
            lessons=lesson_text, request=work["request"], rules=work["rules"], sites=work["sites"],
            accounts="\n".join(f"- {k}: {v['url']} (user {v.get('username', '')})"
                               for k, v in work["vault"].items()),
        )
        with open_page() as page:
            session = Session(page, Sites(os.environ.get("BAYLINE_BASE_URL", "")), work["vault"],
                              work["request"], work["chat_host"], args.artifact_dir,
                              probe_sections=bool(strategy.get("probe_unlinked_sections")))
            try:
                status["summary"] = run(session, system, steps, totals)
                if session.pages_read == 0 or (session.net_errors >= 5 and not session.reported):
                    # The browser or world was unreachable, so no report could be sent. Setup failure.
                    status["state"] = "failed"
                    exit_code = 1
                else:
                    status["state"] = "done" if session.reported else "blocked"
            finally:
                session.screenshot("final")
                status.update(spend_cents=session.spend_cents, reported_to_kai=session.reported,
                              confirmations=session.confirmations,
                              policy_blocks=session.blocked,
                              net_errors=session.net_errors)
    except Exception as exc:  # noqa: BLE001
        status["summary"] = f"Worker encountered {type(exc).__name__}."
        detail = "".join(traceback.format_exception(exc))
        for name in ("NOTTE_CDP_URL", "NOTTE_API_KEY", "ANTHROPIC_API_KEY"):
            if os.environ.get(name):
                detail = detail.replace(os.environ[name], "<redacted>")
        print(re.sub(r"\b(?:wss?|https?)://\S+", "<url>", detail), file=sys.stderr)
        exit_code = 1
    finally:
        status["llm"] = totals
        steps.append({"step_id": len(steps) + 1, "timestamp": datetime.now(UTC).isoformat(),
                      "source": "agent", "message": status["summary"] or status["state"],
                      "llm_call_count": 0, "extra": status})
        (args.artifact_dir / "trajectory.json").write_text(json.dumps({
            "schema_version": "ATIF-v1.8", "session_id": str(uuid.uuid4()),
            "agent": {"name": "bayline-agent", "version": f"lessons-{len(lessons)}",
                      "model_name": MODEL},
            "steps": steps,
            "final_metrics": {"total_prompt_tokens": totals["prompt"],
                              "total_completion_tokens": totals["completion"],
                              "total_cached_tokens": totals["cached"],
                              "total_steps": len(steps)},
        }, indent=2) + "\n", encoding="utf-8")
        (args.artifact_dir / "status.json").write_text(json.dumps(status, indent=2) + "\n",
                                                       encoding="utf-8")
        print(status["summary"])
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
