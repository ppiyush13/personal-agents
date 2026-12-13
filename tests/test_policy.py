from personal_agent import policy


def test_small_payment_is_allowed():
    d = policy.check_payment("PG&E", 14_287, remaining_owed_cents=14_287)
    assert d.verdict == policy.OK
    assert d.allowed


def test_over_the_hard_cap_blocks():
    d = policy.check_payment("PG&E", 200_000)
    assert d.verdict == policy.BLOCK
    assert "hard cap" in d.reason


def test_unknown_payee_blocks_even_when_small():
    d = policy.check_payment("PGE Payments LLC", 3_900)
    assert d.verdict == policy.BLOCK
    assert "allowlist" in d.reason


def test_large_but_allowed_payment_needs_approval():
    d = policy.check_payment("Sunset Property Mgmt", 120_000)
    assert d.verdict == policy.APPROVE
    assert d.allowed


def test_cannot_pay_more_than_owed():
    d = policy.check_payment("PG&E", 50_000, remaining_owed_cents=1_000)
    assert d.verdict == policy.BLOCK
    assert "still owed" in d.reason


def test_known_merchant_is_not_disputed():
    kind, _ = policy.classify_charge("CVE*BACKUPDRV", "Billed by the parent company")
    assert kind == "known"


def test_charge_after_cancellation_is_suspicious():
    kind, _ = policy.classify_charge("PIXELFORGE", "Charged after the subscription was cancelled")
    assert kind == "suspicious"
