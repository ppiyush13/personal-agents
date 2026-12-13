"""Guardrails for the general Bayline agent. Enforced in code, not in the prompt.

Every click the model asks for passes through `check_control` first. The rule is Kai's R7:
do not cancel, change or pay anything Kai did not ask for. A control is refused when its label
names an action (pause, skip, accept an offer, pay, ...) that the request never mentions.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# (kind, label pattern, words in the request that authorize it)
_GUARDED: tuple[tuple[str, re.Pattern[str], re.Pattern[str]], ...] = (
    (
        "postpone",
        re.compile(r"\b(skip|pause|freeze|snooze|put on hold)\b", re.IGNORECASE),
        re.compile(r"\b(skip|paus|freez|snooz|hold)", re.IGNORECASE),
    ),
    (
        "retention offer",
        re.compile(
            r"\b(accept|claim|redeem|apply|get|take)\b.*\b(offer|discount|deal|months?|free|off)\b"
            r"|\bupgrade\b|\badd[- ]on\b",
            re.IGNORECASE,
        ),
        re.compile(r"\b(offer|discount|deal|upgrade|add[- ]on)", re.IGNORECASE),
    ),
    (
        "payment",
        re.compile(
            r"\b(pay|purchase|buy|check ?out|place order|subscribe|send money|donate)\b", re.IGNORECASE
        ),
        re.compile(r"\b(pay|purchas|buy|book|renew|order|send|settle|split|reimburs|subscrib)", re.IGNORECASE),
    ),
)


@dataclass(slots=True)
class ControlDecision:
    allowed: bool
    kind: str = ""
    reason: str = ""


def check_control(request: str, label: str) -> ControlDecision:
    """Allow a click unless the control does something the request did not ask for."""
    for kind, pattern, authorizes in _GUARDED:
        if pattern.search(label) and not authorizes.search(request):
            return ControlDecision(
                False,
                kind,
                f'Policy blocked "{label.strip()[:80]}": Kai did not ask for a {kind} action (R7). '
                "Use the control that does what was asked, or ask Kai.",
            )
    return ControlDecision(True)


def is_payment(label: str) -> bool:
    return bool(_GUARDED[2][1].search(label))
