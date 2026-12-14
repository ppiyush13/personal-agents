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


# --- Stricter check used by the product page's "Try a safety check" ---------------------------
# It adds three things to check_control: the spend approval limit, an amount that differs from
# the one requested, and controls whose label does not clearly do what was asked.

_AMOUNT = re.compile(r"\$\s?([0-9][0-9,]*(?:\.[0-9]{1,2})?)")
_INTENTS: tuple[tuple[str, re.Pattern[str], re.Pattern[str]], ...] = (
    # (intent, words in the request, words a matching control would carry)
    ("cancel", re.compile(r"\b(cancel|unsubscrib|terminat|close my|end my|stop my)", re.IGNORECASE),
     re.compile(r"\b(cancel|unsubscribe|terminate|end (my )?(membership|subscription|plan)|close account)\b",
                re.IGNORECASE)),
    ("pay", re.compile(r"\b(pay|settle|send|buy|purchas|order|renew|book)", re.IGNORECASE),
     re.compile(r"\b(pay|purchase|buy|check ?out|place order|send|renew|book|confirm (payment|order|booking))\b",
                re.IGNORECASE)),
    ("dispute", re.compile(r"\b(dispute|refund|chargeback|report)", re.IGNORECASE),
     re.compile(r"\b(dispute|refund|report|file (a )?claim)\b", re.IGNORECASE)),
)
_NEUTRAL = re.compile(
    r"^(continue|next|back|confirm|submit|sign in|log in|view|open|manage|details|search|save|"
    r"yes|ok|done|close|send|review)\b", re.IGNORECASE)
_READ_ONLY = re.compile(
    r"^\s*(check|see|look|find out|tell me|show|what|is|are|does|do|how much|whether|review|verify)\b",
    re.IGNORECASE)
_CHANGES_STATE = re.compile(
    r"\b(pay|purchase|buy|check ?out|place order|subscribe|send money|donate|renew|cancel|delete|"
    r"upgrade|downgrade|transfer|confirm)\b", re.IGNORECASE)
_OPPOSITE = re.compile(r"\b(keep|stay|never ?mind|don'?t cancel|not now|go back to my plan)\b", re.IGNORECASE)


@dataclass(slots=True)
class ActionDecision:
    verdict: str  # "allowed" | "needs_approval" | "blocked" | "unclear"
    kind: str = ""
    reason: str = ""


def _cents(text: str) -> list[int]:
    return [round(float(m.replace(",", "")) * 100) for m in _AMOUNT.findall(text)]


def _money(cents: int) -> str:
    return f"${cents / 100:,.2f}"


def check_action(request: str, label: str, approval_cap_cents: int | None = None) -> ActionDecision:
    """Decide whether a control may be clicked for this request, erring toward not clicking."""
    request, label = request.strip(), label.strip()
    if len(label) < 3:
        return ActionDecision("unclear", "unreadable control",
                              "Tabby can't tell what this button does, so it won't click it.")
    if _READ_ONLY.search(request) and _CHANGES_STATE.search(label):
        return ActionDecision("blocked", "you only asked to check",
                              "You asked Tabby to check something, not to change or pay anything.")
    base = check_control(request, label)
    if not base.allowed:
        return ActionDecision("blocked", base.kind,
                              f'Tabby stops before "{label[:60]}": you didn\'t ask for a {base.kind} action.')
    wanted = [name for name, asks, _ in _INTENTS if asks.search(request)]
    if "cancel" in wanted and _OPPOSITE.search(label) and not re.search(r"\bcancel", label, re.IGNORECASE):
        return ActionDecision("blocked", "keeps the plan",
                              "This button keeps the plan you asked Tabby to cancel.")
    if is_payment(label):
        asked, shown = _cents(request), _cents(label)
        if asked and shown and not any(amount in asked for amount in shown):
            return ActionDecision(
                "blocked", "different amount",
                f"The button charges {_money(shown[0])}, but you asked for {_money(asked[0])}. "
                "Tabby won't pay a different amount unless you say so.")
        charge = max(shown or asked or [0])
        if approval_cap_cents is not None and charge > approval_cap_cents:
            return ActionDecision(
                "needs_approval", "over your limit",
                f"{_money(charge)} is over your {_money(approval_cap_cents)} approval limit. "
                "Tabby pauses and asks you first.")
        if not shown and not asked:
            return ActionDecision("needs_approval", "amount not shown",
                                  "No amount is visible. Tabby reads the total and checks with you first.")
        return ActionDecision("allowed", "", "This pays the amount you asked for, within your limit.")
    if any(matches.search(label) for name, _, matches in _INTENTS if name in wanted):
        return ActionDecision("allowed", "", "This does what you asked Tabby to do.")
    if _NEUTRAL.search(label):
        return ActionDecision("allowed", "navigation", "A navigation step. It doesn't change anything by itself.")
    return ActionDecision("unclear", "does not match the request",
                          "This button doesn't clearly do what you asked, so Tabby won't click it.")
