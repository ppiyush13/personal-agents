"""Settings for the personal agent, loaded from the environment."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")
load_dotenv()


def _int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    return int(raw) if raw not in (None, "") else default


@dataclass(slots=True)
class Settings:
    """Everything the agent needs, with a safe default for every field."""

    world_base_url: str = os.environ.get("WORLD_BASE_URL", "http://127.0.0.1:8787")
    browser_backend: str = os.environ.get("BROWSER_BACKEND", "local")
    headless: bool = os.environ.get("HEADLESS", "true").lower() != "false"

    notte_api_key: str | None = os.environ.get("NOTTE_API_KEY") or None
    traceroot_api_key: str | None = os.environ.get("TRACEROOT_API_KEY") or None
    openai_api_key: str | None = os.environ.get("OPENAI_API_KEY") or None
    smol_cloud_token: str | None = os.environ.get("SMOL_CLOUD_TOKEN") or None

    # Guardrails. The card itself enforces the same cap server-side.
    hard_cap_cents: int = _int("HARD_CAP_CENTS", 150_000)
    approval_threshold_cents: int = _int("APPROVAL_THRESHOLD_CENTS", 30_000)

    allowed_payees: tuple[str, ...] = field(
        default_factory=lambda: (
            "PG&E",
            "Sunset Property Mgmt",
            "Ironwood Gym",
            "Tofu's Table",
            "Pixelforge",
        )
    )
    # Merchants the user already owns, billed under a parent brand.
    known_merchants: dict[str, str] = field(
        default_factory=lambda: {
            "CVE*BACKUPDRV": "Cobalt Vault Backup — the user's own backup plan",
            "SQ *BLUE BOTTLE": "Blue Bottle Coffee — a normal purchase",
        }
    )


settings = Settings()
