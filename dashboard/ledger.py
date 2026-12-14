"""Payment ledger check: do not pay the same bill twice in one billing period.

Runs in the product layer, before a chore starts. It reads the records Tabby already keeps for
chores started from chat (artifacts/chat/<run>.json) and never touches the agent or the playbook,
so benchmark sweeps are unaffected. It only knows about payments Tabby made itself.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

# Chores that move money out. Anything else is never blocked by this check.
PAYMENT_TASK = re.compile(r"^(pay|renew|replace|restock|setup)-")
# The user explicitly asking for a second payment.
OVERRIDE = re.compile(r"\b(again|anyway|a second time|twice|another (one|payment)|duplicate)\b", re.IGNORECASE)


def paid_entries(chat_dir: Path) -> list:
    """Finished, officially passed runs, newest first."""
    entries = []
    for path in chat_dir.glob("chat-*.json"):
        try:
            run = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        if run.get("state") == "done" and run.get("passed"):
            entries.append({
                "run_id": run.get("run_id") or path.stem,
                "task": run.get("task", ""),
                "confirmation": run.get("confirmation") or "",
                "paid_at": path.stat().st_mtime,
            })
    return sorted(entries, key=lambda e: e["paid_at"], reverse=True)


def duplicate_payment(task: str, request: str, chat_dir: Path, now: float | None = None):
    """Return the earlier payment that this request would repeat, or None if it may proceed."""
    if not PAYMENT_TASK.match(task) or OVERRIDE.search(request):
        return None
    period = time.strftime("%Y-%m", time.localtime(now or time.time()))
    for entry in paid_entries(chat_dir):
        if entry["task"] == task and time.strftime("%Y-%m", time.localtime(entry["paid_at"])) == period:
            return {**entry, "period": period,
                    "paid_time": time.strftime("%d %b %H:%M", time.localtime(entry["paid_at"]))}
    return None
