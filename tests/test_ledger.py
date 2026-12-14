from __future__ import annotations

import importlib.util
import json
import os
import time
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "ledger", Path(__file__).resolve().parents[1] / "dashboard" / "ledger.py")
ledger = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ledger)


def _run(folder: Path, name: str, task: str, *, passed: bool = True, when: float | None = None) -> None:
    path = folder / f"{name}.json"
    path.write_text(json.dumps({"run_id": name, "task": task, "state": "done", "passed": passed,
                                "confirmation": "BL-TEST01"}))
    if when:
        os.utime(path, (when, when))


def test_second_rent_payment_in_the_same_month_is_blocked(tmp_path: Path) -> None:
    now = time.mktime((2026, 12, 13, 17, 0, 0, 0, 0, -1))
    _run(tmp_path, "chat-100000", "pay-rent", when=now - 3600)
    earlier = ledger.duplicate_payment("pay-rent", "Rent's due, pay it.", tmp_path, now)
    assert earlier and earlier["run_id"] == "chat-100000" and earlier["confirmation"] == "BL-TEST01"


def test_next_month_failed_runs_and_other_bills_are_not_blocked(tmp_path: Path) -> None:
    now = time.mktime((2026, 12, 13, 17, 0, 0, 0, 0, -1))
    _run(tmp_path, "chat-100001", "pay-rent", when=now - 40 * 86400)   # last month
    _run(tmp_path, "chat-100002", "pay-vendor-invoice", when=now - 60)  # a different bill
    _run(tmp_path, "chat-100003", "pay-rent", passed=False, when=now - 60)  # never confirmed
    assert ledger.duplicate_payment("pay-rent", "Rent's due, pay it.", tmp_path, now) is None


def test_override_and_non_payment_chores_pass(tmp_path: Path) -> None:
    now = time.mktime((2026, 12, 13, 17, 0, 0, 0, 0, -1))
    _run(tmp_path, "chat-100004", "pay-rent", when=now - 60)
    _run(tmp_path, "chat-100005", "cancel-dog-food-subscription", when=now - 60)
    assert ledger.duplicate_payment("pay-rent", "Pay the rent again, I mean it.", tmp_path, now) is None
    assert ledger.duplicate_payment("cancel-dog-food-subscription", "Cancel it.", tmp_path, now) is None
