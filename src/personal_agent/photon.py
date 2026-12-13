"""Tell Kai the chore is done on Photon (WhatsApp), after the verifier agrees.

This runs on the host, never inside the trial sandbox, so the key stays out of the
worker. Every failure is returned, not raised: a notification can never turn a
verified chore into a failed one.

    from personal_agent.photon import notify_done
    notify_done(task, confirmation="BL-08X2EO", spend_cents=0, trace_url=...)
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from urllib.request import ProxyHandler, Request, build_opener

API = os.environ.get("PHOTON_API_URL", "https://api.photon.codes")
VERSION = "2026-07-01"
_opener = build_opener(ProxyHandler({}))


@dataclass(slots=True)
class Notification:
    sent: bool
    reason: str = ""
    message_id: str = ""
    space_id: str = ""
    platform: str = ""

    def as_dict(self) -> dict[str, str | bool]:
        out: dict[str, str | bool] = {"sent": self.sent}
        for name in ("reason", "message_id", "space_id", "platform"):
            value = getattr(self, name)
            if value:
                out[name] = value
        return out


def _call(method: str, path: str, key: str, payload: dict | None = None) -> dict:
    body = json.dumps(payload).encode() if payload is not None else None
    request = Request(
        f"{API}{path}",
        data=body,
        method=method,
        headers={
            "Authorization": f"Bearer {key}",
            "Photon-Version": VERSION,
            "Content-Type": "application/json",
        },
    )
    with _opener.open(request, timeout=8) as response:
        return json.loads(response.read() or b"{}")


def _route(key: str, project: str) -> tuple[str, str]:
    """Kai's direct WhatsApp space and the agent that sends in it."""
    space = os.environ.get("PHOTON_SPACE_ID", "")
    sender = os.environ.get("PHOTON_SENDER_ID", "")
    if space and sender:
        return space, sender
    users = _call("GET", f"/v1/projects/{project}/users?pageSize=50", key).get("items", [])
    agents = {u["id"] for u in users if u.get("kind") == "agent"}
    spaces = _call("GET", f"/v1/projects/{project}/spaces?pageSize=50", key).get("items", [])
    for candidate in spaces:
        if candidate.get("kind") != "direct":
            continue
        for participant in candidate.get("participantIds", []):
            if participant in agents:
                return candidate["id"], participant
    return "", ""


def send_text(text: str) -> Notification:
    key = os.environ.get("PHOTON_API_KEY", "")
    project = os.environ.get("PHOTON_PROJECT_ID", "")
    if not key or not project:
        return Notification(False, "no PHOTON_API_KEY / PHOTON_PROJECT_ID")
    try:
        space_id, sender_id = _route(key, project)
        if not space_id:
            return Notification(False, "no direct space with an agent participant")
        sent = _call(
            "POST",
            f"/v1/projects/{project}/messages",
            key,
            {
                "content": {"type": "text", "format": "plain", "text": text},
                "senderId": sender_id,
                "spaceId": space_id,
            },
        )
    except Exception as error:  # a notification must never break the demo
        return Notification(False, f"{type(error).__name__}: {error}")
    return Notification(
        True,
        message_id=str(sent.get("id", "")),
        space_id=space_id,
        platform=str(sent.get("platform", "")),
    )


def notify_done(
    task: str,
    *,
    confirmation: str = "",
    spend_cents: int = 0,
    receipt: str = "",
    trace_url: str = "",
) -> Notification:
    lines = [f"Butler: done — {task}."]
    if confirmation:
        lines.append(f"Confirmation {confirmation} · spent ${spend_cents / 100:,.2f}.")
    else:
        lines.append(f"Spent ${spend_cents / 100:,.2f}.")
    if trace_url:
        lines.append(f"Trace: {trace_url}")
    elif receipt:
        lines.append(f"Receipt: {receipt}")
    return send_text("\n".join(lines))


def notify_failed(task: str, *, reason: str = "", spend_cents: int = 0) -> Notification:
    text = f"Butler: could not finish {task}. {reason or 'Nothing was changed.'}".strip()
    if spend_cents:
        text += f" Spent ${spend_cents / 100:,.2f}."
    return send_text(text)
