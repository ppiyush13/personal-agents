"""Command line for the personal agent."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from .agent import LESSONS_PATH, Memory, PersonalAgent, RunResult
from .browser import open_browser
from .config import settings
from .tracing import init_tracing

app = typer.Typer(add_completion=False, help="Personal agent: pay, cancel, dispute.")
console = Console()
ROOT = Path(__file__).resolve().parents[2]


def _show(result: RunResult) -> None:
    colour = {"done": "green", "blocked": "red", "needs_approval": "yellow"}.get(
        result.status, "red"
    )
    console.print(
        Panel(
            f"[bold]{result.summary}[/bold]\n\n"
            + "\n".join(f"  · {s}" for s in result.steps)
            + f"\n\n[dim]{result.seconds:.1f}s · {result.status}[/dim]",
            title=f"{result.chore} → [{colour}]{result.status}[/{colour}]",
            border_style=colour,
        )
    )


def _agent(**kwargs: object) -> PersonalAgent:
    return PersonalAgent(**kwargs)  # type: ignore[arg-type]


@app.command()
def pay(bill: str, approve: bool = typer.Option(False, help="Approve an amount over the threshold")) -> None:
    """Pay a bill through the browser."""
    with open_browser() as b:
        _show(_agent(browser=b, approve=approve).pay_bill(bill))


@app.command()
def cancel(subscription: str) -> None:
    """Cancel a membership and verify renewals are off."""
    with open_browser() as b:
        _show(_agent(browser=b).cancel_membership(subscription))


@app.command()
def dispute(charge: str) -> None:
    """Dispute a charge, attaching evidence."""
    with open_browser() as b:
        _show(_agent(browser=b).dispute_charge(charge))


@app.command()
def demo(
    approve: bool = typer.Option(True, help="Approve the rent payment"),
    reset: bool = typer.Option(True, help="Reset the simulated world first"),
) -> None:
    """Run all three chores end to end, the way the stage demo goes."""
    init_tracing()
    if reset:
        import httpx

        httpx.post(settings.world_base_url.rstrip("/") + "/api/reset", timeout=10)
        console.print(f"[dim]world reset · {settings.world_base_url}[/dim]\n")
    results = []
    with open_browser() as b:
        agent = _agent(browser=b, approve=approve)
        results.append(agent.pay_bill("bill_pge"))
        results.append(agent.pay_bill("bill_rent"))
        results.append(agent.cancel_membership("sub_dogfood"))
        results.append(agent.dispute_charge("chg_pixelforge"))
        # The trap: this one must *not* be disputed.
        results.append(agent.dispute_charge("chg_backupdrv"))

    table = Table(title="Demo run")
    table.add_column("Chore")
    table.add_column("Status")
    table.add_column("What happened", overflow="fold")
    for r in results:
        table.add_row(r.chore, r.status, r.summary)
    console.print(table)


@app.command()
def lessons() -> None:
    """Show what the agent has learned from its traces."""
    data = Memory().all()
    if not data:
        console.print("[dim]No lessons yet. Run a chore that fails first.[/dim]")
        return
    for key, text in data.items():
        console.print(f"[bold]{key}[/bold]\n  {text}\n")


@app.command()
def doctor() -> None:
    """Check the environment before you rely on it on stage."""
    init_tracing()
    rows = [
        ("python", sys.version.split()[0], True),
        ("world", settings.world_base_url, True),
        ("browser backend", settings.browser_backend, True),
        ("NOTTE_API_KEY", bool(settings.notte_api_key), bool(settings.notte_api_key)),
        ("TRACEROOT_API_KEY", bool(settings.traceroot_api_key), bool(settings.traceroot_api_key)),
        ("OPENAI_API_KEY", bool(settings.openai_api_key), bool(settings.openai_api_key)),
        ("smolvm CLI", shutil.which("smolvm") or "not installed", bool(shutil.which("smolvm"))),
        ("notte CLI", shutil.which("notte") or "not installed", bool(shutil.which("notte"))),
        ("traceroot CLI", shutil.which("traceroot") or "not installed", bool(shutil.which("traceroot"))),
        ("lessons", str(LESSONS_PATH), LESSONS_PATH.exists()),
    ]
    table = Table(title="Environment")
    table.add_column("Check")
    table.add_column("Value", overflow="fold")
    table.add_column("")
    for name, value, ok in rows:
        table.add_row(name, str(value), "[green]ok[/green]" if ok else "[yellow]missing[/yellow]")
    console.print(table)


@app.command()
def serve(port: int = 8787, reload: bool = False) -> None:
    """Run the simulated Bayline world."""
    args = [
        sys.executable, "-m", "uvicorn", "mockworld.app:app",
        "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning",
    ]
    if reload:
        args.append("--reload")
    subprocess.run(args, check=False, cwd=str(ROOT))


@app.command("eval")
def eval_(
    compare: bool = typer.Option(False, help="Run baseline and improved, then diff scores"),
    backend: str = typer.Option("", help="local | notte (default from env)"),
) -> None:
    """Run the task suite and report completion + trust scores."""
    cmd = [sys.executable, str(ROOT / "evals" / "run_eval.py")]
    if compare:
        cmd.append("--compare")
    if backend:
        cmd += ["--backend", backend]
    subprocess.run(cmd, check=False, cwd=str(ROOT))


@app.command()
def state() -> None:
    """Print the world's state as JSON."""
    import httpx

    r = httpx.get(settings.world_base_url.rstrip("/") + "/api/state", timeout=10)
    console.print_json(json.dumps(r.json()))


if __name__ == "__main__":
    app()
