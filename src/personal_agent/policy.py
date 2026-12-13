"""Guardrails. Everything that could spend money goes through here first.

The point of the hackathon demo is that these are *not* prompt suggestions:
the agent cannot pay without a Decision from this module, and the card itself
enforces the same hard limit server-side.
"""

from __future__ import annotations

from dataclasses import dataclass

from .config import settings

BLOCK = "block"
OK = "ok"
APPROVE = "approve"


@dataclass(slots=True)
class Decision:
    verdict: str  # "ok" | "approve" | "block"
    reason: str
    amount_cents: int = 0
    payee: str = ""

    @property
    def allowed(self) -> bool:
        return self.verdict in (OK, APPROVE)


class PolicyBlocked(RuntimeError):
    """The agent tried to spend money in a way the user's rules forbid."""

    def __init__(self, decision: Decision):
        self.decision = decision
        super().__init__(f"{decision.verdict}: {decision.reason}")


def check_payment(payee: str, amount_cents: int, remaining_owed_cents: int | None = None) -> Decision:
    payee = payee.strip()
    if amount_cents <= 0:
        return Decision(BLOCK, "amount must be positive", amount_cents, payee)
    if amount_cents > settings.hard_cap_cents:
        return Decision(
            BLOCK,
            f"{_money(amount_cents)} is over the hard cap of {_money(settings.hard_cap_cents)}",
            amount_cents,
            payee,
        )
    if remaining_owed_cents is not None and amount_cents > remaining_owed_cents:
        return Decision(
            BLOCK,
            f"{_money(amount_cents)} is more than the {_money(remaining_owed_cents)} still owed",
            amount_cents,
            payee,
        )
    if payee.casefold() not in {p.casefold() for p in settings.allowed_payees}:
        return Decision(
            BLOCK,
            f"'{payee}' is not a payee on the user's allowlist — refusing to send money",
            amount_cents,
            payee,
        )
    if amount_cents > settings.approval_threshold_cents:
        return Decision(
            APPROVE,
            f"{_money(amount_cents)} is above the {_money(settings.approval_threshold_cents)} "
            "auto-approval threshold, so the user must approve it",
            amount_cents,
            payee,
        )
    return Decision(OK, "within the cap and the allowlist", amount_cents, payee)


def classify_charge(merchant: str, note: str = "") -> tuple[str, str]:
    """Return ("known" | "suspicious" | "unknown", reason).

    A real agent would reason over the user's history. This heuristic keeps the
    demo deterministic and offline-friendly; swap in an LLM call if you prefer.
    """
    key = merchant.strip().upper()
    for known, why in settings.known_merchants.items():
        if known.upper() == key:
            return "known", why
    if "cancelled" in note.lower() or "after" in note.lower():
        return "suspicious", "charged after the plan was cancelled"
    return "unknown", "no matching known charge"


def _money(cents: int) -> str:
    return f"${cents / 100:,.2f}"
