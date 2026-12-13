from __future__ import annotations

from personal_agent.bayline_agent import Sites
from personal_agent.bayline_policy import check_control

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
