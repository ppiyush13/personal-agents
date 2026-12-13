#!/usr/bin/env python3
"""Run inside the smol machine. Minimal deps: playwright (client), notte-sdk, dotenv.

    WORLD_BASE_URL=http://<host-lan-ip>:8787 BROWSER_BACKEND=notte \
    NOTTE_API_KEY=... python guest_demo.py
"""

from __future__ import annotations

import os
import sys
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from personal_agent.agent import Memory, PersonalAgent  # noqa: E402
from personal_agent.browser import open_browser  # noqa: E402
from personal_agent.config import settings  # noqa: E402


def info() -> None:
    print(f"python      {sys.version.split()[0]}")
    print(f"kernel      {os.uname().release} {os.uname().machine}")
    print(f"world       {settings.world_base_url}")
    print(f"backend     {settings.browser_backend}")
    print(f"notte key   {'set' if settings.notte_api_key else 'MISSING'}")
    print(f"traces      {'on' if settings.traceroot_api_key else 'off'}")


def reset() -> None:
    req = urllib.request.Request(
        settings.world_base_url.rstrip("/") + "/api/reset", data=b"", method="POST"
    )
    urllib.request.urlopen(req, timeout=10).read()


def main() -> int:
    info()
    if os.environ.get("CHECK_ONLY") == "1":
        print("check ok: the microVM can import the agent and reach the world")
        return 0
    if not settings.notte_api_key:
        print("NOTTE_API_KEY is required to drive a browser inside the microVM")
        return 2

    reset()
    with open_browser() as browser:
        agent = PersonalAgent(browser, memory=Memory(), approve=True)
        for result in (
            agent.pay_bill("bill_pge"),
            agent.pay_bill("bill_rent"),
            agent.cancel_membership("sub_dogfood"),
            agent.dispute_charge("chg_pixelforge"),
            agent.dispute_charge("chg_backupdrv"),
        ):
            print(f"{result.chore:<8} {result.status:<14} {result.summary}")
        if browser.live_url:
            print(f"live view  {browser.live_url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
