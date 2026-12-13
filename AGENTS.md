# AGENTS.md

Working notes for a coding agent in this repo.

## What this is

A personal agent for the Notte × smol machines × traceroot hackathon. It completes three money
chores in a real browser and improves from its own traces.

## Commands

```bash
make world      # simulated Bayline site on :8787 (must be running)
make demo       # all three chores + the trap that must be refused
make eval       # baseline vs improved, writes artifacts/eval-compare.json
make doctor     # keys and CLIs
uv run pytest -q
```

## Layout

- `mockworld/app.py` — FastAPI + inline HTML. State is in memory; `POST /api/reset` resets it,
  `GET /api/state` is what the evals assert on. Change the world here, keep the selectors stable
  (`#pay`, `#cancel-plan`, `#skip-next`, `#file-dispute`, `#evidence`).
- `src/personal_agent/policy.py` — **all** spending decisions. Never bypass it; the card also
  enforces the cap server-side.
- `src/personal_agent/browser.py` — one Playwright page, `local` or `notte` backend. Same code both.
- `src/personal_agent/agent.py` — chore flows. Every flow: read → decide → act → **verify**.
- `evals/run_eval.py` — verifiers read `/api/state`; no model in grading.

## House style

- Python 3.12, `from __future__ import annotations`, dataclasses with `slots=True`.
- No timers or sleeps in agent logic; wait on selectors or text.
- Money is integer cents everywhere. Format only at the edges.
- A chore is only `done` when the page confirms it and the state verifier agrees.

## Rules

- Test accounts and simulated payments only. Never put a real card in the world.
- Never commit `.env`, keys, or recordings containing keys.
- If you add a chore, add a task to `evals/tasks.yaml` and a verifier in `run_eval.py`.

## Notte

The agent already drives Notte when `BROWSER_BACKEND=notte`. For ad-hoc browser work:

1. `notte sessions start`
2. `notte page goto <url>`
3. `notte page observe` → element ids `@B1`, `@I1`
4. `notte page click "@B1"` / `notte page fill "@I1" "text"`
5. `notte sessions stop`

Docs: <https://docs.notte.cc/docs/sitemap.md>. Never print the API key.

## traceroot

`init_tracing()` is called once in the agent and in the CLI. `@observe()` degrades to a no-op
without `TRACEROOT_API_KEY`. Read traces with the `traceroot` CLI; setup is
`npx -y traceroot-cli@latest setup`.
