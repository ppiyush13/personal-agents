"""Deploy and invoke the `cancel-subscription` Notte Function.

    uv run python -m personal_agent.notte_function deploy
    uv run python -m personal_agent.notte_function invoke --dry-run --site-url URL

The function id is kept in `notte_functions/function.json`. The API key is read from
NOTTE_API_KEY and is never written anywhere.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

from . import config  # noqa: F401  (loads .env)

NAME = "cancel-subscription"
DESCRIPTION = "Signs in to a member site and cancels the subscription; dry_run only loads the login page."
ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "notte_functions" / "cancel_subscription.py"
RECORD = ROOT / "notte_functions" / "function.json"


def _client() -> Any:
    from notte_sdk import NotteClient

    if not os.environ.get("NOTTE_API_KEY"):
        raise RuntimeError("NOTTE_API_KEY is not set.")
    return NotteClient()


def saved_function_id() -> str | None:
    if RECORD.exists():
        return json.loads(RECORD.read_text(encoding="utf-8")).get("function_id")
    return None


def deploy() -> str:
    """Create the function, or upload a new version if it already exists. Returns its id."""
    client = _client()
    function_id = saved_function_id()
    if function_id:
        function = client.Function(function_id=function_id)
        function.update(path=str(SOURCE))
    else:
        function = client.Function(path=str(SOURCE), name=NAME, description=DESCRIPTION, shared=False)
    record = {
        "name": NAME,
        "function_id": function.function_id,
        "latest_version": function.response.latest_version,
        "source": str(SOURCE.relative_to(ROOT)),
    }
    RECORD.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return function.function_id


def invoke(
    variables: dict, *, function_id: str | None = None, timeout: float = 120
) -> dict:
    """Run the deployed function and return its result plus `function_run_id`.

    `variables` are the function inputs: site_url, username, password, dry_run.
    The returned dict is the function's own result with `function_id`,
    `function_run_id` and `run_status` ("closed" on success) added.
    """
    function_id = function_id or saved_function_id()
    if not function_id:
        raise RuntimeError("No function id. Run deploy() first or pass function_id.")
    function = _client().Function(function_id=function_id)
    # Create the run first so its id survives even if the wait below times out.
    run_id = function.create_run().function_run_id
    response = function.run(
        function_run_id=run_id,
        timeout=int(timeout),
        stream=False,
        raise_on_failure=False,
        input_variables=dict(variables),
    )
    result = response.result
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except ValueError:
            pass
    out = dict(result) if isinstance(result, dict) else {"result": result}
    out.update(function_id=function_id, function_run_id=run_id, run_status=response.status)
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("deploy", help="create or update the function")
    call = commands.add_parser("invoke", help="run the deployed function")
    call.add_argument("--site-url", required=True)
    call.add_argument("--username", default=os.environ.get("CANCEL_USERNAME", ""))
    call.add_argument("--password", default=os.environ.get("CANCEL_PASSWORD", ""))
    call.add_argument("--dry-run", action="store_true", help="only load the login page")
    call.add_argument("--function-id")
    call.add_argument("--timeout", type=float, default=120)
    args = parser.parse_args()

    if args.command == "deploy":
        print(deploy())
        return 0
    variables = {"site_url": args.site_url, "dry_run": args.dry_run}
    if not args.dry_run:
        variables.update(username=args.username, password=args.password)
    result = invoke(variables, function_id=args.function_id, timeout=args.timeout)
    print(json.dumps(result, indent=2))
    return 0 if result.get("run_status") == "closed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
