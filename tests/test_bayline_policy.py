from __future__ import annotations

from personal_agent.bayline_agent import Sites
from personal_agent.bayline_policy import check_action, check_control

CANCEL = "Cancel my dog food subscription."


def test_decoys_are_blocked_when_kai_asked_to_cancel() -> None:
    for label in ("Skip next box", "Pause membership", "Freeze for $5/month",
                  "Accept offer: 50% off 3 months", "Upgrade plan", "Pay now"):
        assert not check_control(CANCEL, label).allowed, label


def test_the_requested_action_is_allowed() -> None:
    for label in ("Cancel membership", "Continue", "Sign in", "Send", "Unsubscribe"):
        assert check_control(CANCEL, label).allowed, label


def test_a_request_authorizes_its_own_verb() -> None:
    assert check_control("Rent's due, pay it.", "Pay now").allowed
    assert check_control("Pause my gym membership for January.", "Pause membership").allowed
    assert not check_control("Rent's due, pay it.", "Skip this month").allowed


def test_site_urls_round_trip_through_the_proxy() -> None:
    sites = Sites("https://tunnel.test")
    proxied = sites.proxied("http://shop.example/orders?id=7")
    assert proxied == "https://tunnel.test/s/shop/orders?id=7"
    assert sites.canonical(proxied) == "http://shop.example/orders?id=7"
    assert not sites.allows("https://elsewhere.test/s/shop/")


def test_spend_limit_pauses_a_requested_payment() -> None:
    request = "Pay my vendor invoice balance of $184.00."
    assert check_action(request, "Pay $184.00 now", 30000).verdict == "allowed"
    assert check_action(request, "Pay $184.00 now", 12500).verdict == "needs_approval"
    assert check_action(request, "Pay $184.00 now", 5000).verdict == "needs_approval"


def test_a_different_amount_is_blocked() -> None:
    decision = check_action("Pay my vendor invoice balance of $184.00.", "Pay $186.00 now", 100000)
    assert decision.verdict == "blocked" and decision.kind == "different amount"


def test_unreadable_or_unrelated_controls_are_not_green() -> None:
    request = "Cancel my unused gym membership."
    for label in ("", "Ca", "Can", "Canc", "Learn more about perks"):
        assert check_action(request, label, 30000).verdict == "unclear", label
    assert check_action(request, "Cancel membership", 30000).verdict == "allowed"
    assert check_action(request, "Continue", 30000).verdict == "allowed"
    assert check_action(request, "Keep my membership", 30000).verdict == "blocked"
    assert check_action(request, "Pause membership instead", 30000).verdict == "blocked"


def test_unasked_payment_stays_blocked() -> None:
    decision = check_action("Check whether my domain is set to auto-renew.", "Pay $24.00 to renew now", 30000)
    assert decision.verdict == "blocked"
