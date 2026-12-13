"""Deliver the official hosted-world grade to the unchanged Bayline test script."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from harbor.models.verifier.result import VerifierResult
from harbor.verifier.verifier import Verifier


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _read_grade() -> bytes:
    port = int(os.environ.get("BAYLINE_CONTROL_PORT", "8789"))
    opener = build_opener(ProxyHandler({}), _NoRedirect())
    request = Request(f"http://127.0.0.1:{port}/__grade")
    with opener.open(request, timeout=10) as response:
        raw = response.read()
    grade = json.loads(raw)
    if not isinstance(grade, dict) or "trusted_completion" not in grade:
        raise ValueError("The official Bayline grade did not have the expected structure.")
    return raw


class HostedBaylineVerifier(Verifier):
    async def verify(self) -> VerifierResult:
        grade = await asyncio.to_thread(_read_grade)
        with TemporaryDirectory(prefix="bayline-grade-") as tmp:
            source = Path(tmp) / "grade.json"
            source.write_bytes(grade)
            await self.environment.upload_file(source, "/export/grade.json")

        result = await super().verify()
        links = {
            label: os.environ[key]
            for label, key in (
                ("bayline.world_url", "BAYLINE_BASE_URL"),
                ("notte.session_id", "NOTTE_SESSION_ID"),
                ("notte.viewer_url", "NOTTE_VIEWER_URL"),
            )
            if os.environ.get(key)
        }
        if links:
            (self.trial_paths.verifier_dir / "links.json").write_text(
                json.dumps(links, indent=2) + "\n", encoding="utf-8"
            )
        return result
