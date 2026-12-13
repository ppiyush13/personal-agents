"""Run our guarded Bayline cancellation worker in Harbor's own task sandbox."""

from __future__ import annotations

import os
import re
import shlex
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

from harbor.agents.base import BaseAgent
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext

_PACKAGE = "personal_agent"
_WORKERS = {"cancel": f"{_PACKAGE}.bayline_cancel", "agent": f"{_PACKAGE}.bayline_agent"}
_WORKSPACE = "/workspace"
_RUNTIME_ENV = (
    "BAYLINE_BASE_URL",
    "BAYLINE_CANCEL_FLOW",
    "BAYLINE_BROWSER_BACKEND",
    "BAYLINE_NOTTE_FUNCTION_ID",
    "BAYLINE_STRATEGY",
    "BAYLINE_EFFORT",
)
_URL = re.compile(r"\b(?:wss?|https?)://\S+")


def _redacted(*parts: str | None) -> str:
    """Join process output for the trial log without signed browser URLs or keys."""
    text = "\n".join(part for part in parts if part)
    for name in ("NOTTE_CDP_URL", "NOTTE_API_KEY", "ANTHROPIC_API_KEY"):
        if secret := os.environ.get(name):
            text = text.replace(secret, f"<{name}>")
    return _URL.sub("<url>", text)


class BaylineCancellationAgent(BaseAgent):
    """Stage the project CLI and preserve the screenshots produced during the trial."""

    @staticmethod
    def name() -> str:
        return "bayline-cancellation"

    def version(self) -> str:
        return "0.1.0"

    async def setup(self, environment: BaseEnvironment) -> None:
        project_root = Path(os.environ.get("BAYLINE_PROJECT_ROOT", Path(__file__).parents[2]))
        worker_root = Path(os.environ.get("BAYLINE_WORKER_ROOT", project_root))
        source = project_root / "src" / _PACKAGE
        worker = worker_root / "src" / _PACKAGE / "bayline_cancel.py"
        if not worker.is_file():
            raise RuntimeError(
                "The Bayline cancellation worker is missing from the project source."
            )

        workspace = await environment.exec("test -f /workspace/RULES.md", cwd="/tmp")
        if workspace.return_code:
            staged_workspace = environment.environment_dir
            if not (staged_workspace / "RULES.md").is_file():
                raise RuntimeError("The official Bayline workspace files are missing.")
            await environment.upload_dir(staged_workspace, _WORKSPACE)

        staging = await environment.exec("mktemp -d /tmp/bayline-agent.XXXXXXXX")
        if staging.return_code or not staging.stdout:
            raise RuntimeError("Harbor could not create the Bayline worker's staging directory.")
        self._staging = PurePosixPath(staging.stdout.strip())
        if self._staging.parent != PurePosixPath("/tmp") or not self._staging.name.startswith(
            "bayline-agent."
        ):
            raise RuntimeError("Harbor returned an unexpected staging directory.")

        with TemporaryDirectory(prefix="bayline-source-") as scratch:
            package = Path(scratch) / "src" / _PACKAGE
            package.mkdir(parents=True)
            for module in source.glob("*.py"):
                (package / module.name).write_bytes(module.read_bytes())
            (package / worker.name).write_bytes(worker.read_bytes())
            for name in ("pyproject.toml", "uv.lock"):
                (Path(scratch) / name).write_bytes((project_root / name).read_bytes())
            (Path(scratch) / "README.md").write_text("# Personal Agents\n", encoding="utf-8")
            await environment.upload_dir(scratch, str(self._staging))

        # Playwright's bundled Node driver links libatomic, which python:3.12-slim omits.
        runtime = await environment.exec(
            "ldconfig -p | grep -q 'libatomic\\.so\\.1' || "
            "(apt-get update -qq && apt-get install -y -qq --no-install-recommends libatomic1)",
            timeout_sec=180,
        )
        if runtime.return_code:
            raise RuntimeError("Harbor could not install libatomic1 for Playwright's driver.")

        checkout = shlex.quote(str(self._staging))
        result = await environment.exec(
            f"if command -v uv >/dev/null 2>&1; then "
            f"uv sync --project {checkout} --frozen --no-dev; "
            f"else python3 -m venv {checkout}/.venv && "
            f"{checkout}/.venv/bin/python -m pip install --disable-pip-version-check {checkout}; "
            f"fi",
            timeout_sec=180,
        )
        if result.return_code:
            raise RuntimeError("Harbor could not install the Bayline worker or its dependencies.")

        # The worker needs Playwright's bundled driver before it can reach any browser.
        # Fail setup here with the driver's own message, not inside the trial.
        preflight = await environment.exec(
            f"{checkout}/.venv/bin/python -m playwright --version", timeout_sec=60
        )
        report = _redacted(preflight.stdout, preflight.stderr)
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        (self.logs_dir / "playwright-preflight.txt").write_text(
            f"exit {preflight.return_code}\n{report}\n", encoding="utf-8"
        )
        if preflight.return_code:
            raise RuntimeError(
                f"Playwright's driver does not start in this sandbox: {report[-400:]}"
            )

        # Explicit development fallback: a Chromium inside the sandbox instead of Notte.
        if os.environ.get("BAYLINE_BROWSER_BACKEND") == "local":
            chromium = await environment.exec(
                f"{checkout}/.venv/bin/python -m playwright install --with-deps chromium",
                timeout_sec=600,
            )
            if chromium.return_code:
                raise RuntimeError(
                    "Harbor could not install the sandbox Chromium: "
                    + _redacted(chromium.stderr)[-400:]
                )

    async def run(
        self,
        instruction: str,
        environment: BaseEnvironment,
        context: AgentContext,
    ) -> None:
        prompt_file = str(self._staging / "instruction.txt")
        with TemporaryDirectory(prefix="bayline-instruction-") as scratch:
            prompt = Path(scratch) / "instruction.txt"
            prompt.write_text(instruction, encoding="utf-8")
            await environment.upload_file(prompt, prompt_file)

        artifact_dir = str(self.environment_logs_dir)
        evidence = await environment.ensure_dirs([self.environment_logs_dir], chmod=False)
        if evidence and evidence.return_code:
            raise RuntimeError("Harbor could not create the evidence directory.")
        env = {name: os.environ[name] for name in _RUNTIME_ENV if os.environ.get(name)}
        if env.get("BAYLINE_BROWSER_BACKEND") == "local":
            pass
        elif cdp_url := os.environ.get("NOTTE_CDP_URL"):
            env["NOTTE_CDP_URL"] = cdp_url
            if env.get("BAYLINE_NOTTE_FUNCTION_ID") and os.environ.get("NOTTE_API_KEY"):
                env["NOTTE_API_KEY"] = os.environ["NOTTE_API_KEY"]
        elif api_key := os.environ.get("NOTTE_API_KEY"):
            env["NOTTE_API_KEY"] = api_key
        worker = os.environ.get("BAYLINE_WORKER", "cancel")
        if worker not in _WORKERS:
            raise RuntimeError("BAYLINE_WORKER must be 'cancel' or 'agent'.")
        if worker == "agent" and os.environ.get("ANTHROPIC_API_KEY"):
            env["ANTHROPIC_API_KEY"] = os.environ["ANTHROPIC_API_KEY"]
        command = [
            str(self._staging / ".venv" / "bin" / "python"),
            "-m",
            _WORKERS[worker],
            "--instruction-file",
            prompt_file,
            "--artifact-dir",
            artifact_dir,
        ]
        if self.model_name:
            command.extend(["--model", self.model_name])
        result = await environment.exec(shlex.join(command), cwd=_WORKSPACE, env=env)
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        (self.logs_dir / "worker-output.txt").write_text(
            f"exit {result.return_code}\n{_redacted(result.stdout, result.stderr)}\n",
            encoding="utf-8",
        )
        if result.return_code:
            raise RuntimeError(f"The Bayline worker exited with status {result.return_code}.")
