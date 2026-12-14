# Tabby — a personal agent for money chores

Personal Agents Hackathon · Notte × smol machines × TraceRoot · 13 Dec 2026

Tabby does Kai's chores in a real browser: cancel a subscription, pay a bill, dispute a charge,
rebook a flight. It runs inside a smol machine, browses through Notte, is graded by the official
benchmark verifier, and improves between runs from its own failed traces.

## The product

![Tabby product tour: home, a chat that runs a real chore, tasks, chore evidence, safety rules, skills](docs/screenshots/tabby-app-tour.gif)

Ask Tabby in chat and it runs the chore for real: worker in a smol machine, browser on Notte,
result checked by the official grader, confirmation texted over WhatsApp through Photon. Tasks
shows every graded chore, and each one opens its evidence: the Notte session replay, screenshots
and the grade. Build it with `make app`, start `make dashboard`, and open
<http://127.0.0.1:13130/app>.

<details>
<summary>Screenshots of each page</summary>

| | |
| --- | --- |
| **Home** <br> ![Home](docs/screenshots/tabby-app-home.png) | **Chat** (a real run: graded 1/1, WhatsApp sent) <br> ![Chat](docs/screenshots/tabby-app-chat.png) |
| **Tasks** <br> ![Tasks](docs/screenshots/tabby-app-tasks.png) | **Chore evidence** <br> ![Chore evidence](docs/screenshots/tabby-app-evidence.png) |
| **Safety rules** <br> ![Safety rules](docs/screenshots/tabby-app-safety.png) | **Skills and history** <br> ![Skills](docs/screenshots/tabby-app-skills.png) |

</details>

## The dashboard

![Tabby dashboard tour: overview, score history, public chores, chore evidence, specialist demo, self-improvement](docs/screenshots/tabby-tour.gif)

Every number on it is read from the graded result files at request time. Run it with
`make dashboard` and open <http://127.0.0.1:13130/>.

<details>
<summary>Screenshots of each tab</summary>

| | |
| --- | --- |
| **Overview** <br> ![Overview](docs/screenshots/tabby-overview.png) | **Score history** <br> ![Score history](docs/screenshots/tabby-score-history.png) |
| **Public chores** <br> ![Public chores](docs/screenshots/tabby-public-chores.png) | **Chore evidence** (Notte replay and screenshots) <br> ![Chore evidence](docs/screenshots/tabby-chore-evidence.png) |
| **Specialist demo** <br> ![Specialist demo](docs/screenshots/tabby-specialist-demo.png) | **Self-improvement** <br> ![Self-improvement](docs/screenshots/tabby-self-improvement.png) |

</details>

## Results

Official `personal-agent-bench` tasks, graded by Harbor's official verifier. Worker in smol Cloud,
browser on Notte, one trial per task.

| Set | Trusted completion | Evidence |
| --- | --- | --- |
| Public, 14 tasks | **14/14** | `evidence/graded-sweep-lesson-set.json` |
| Public, previous playbook | 12/14 | `evidence/graded-sweep.json` |
| Held-out, 3 tasks released | **3/3** | `evidence/graded-sweep-heldout.json` |

- One trial per task. In local repeat runs the same build passes about 69 of 70, so a repeat
  official sweep can land at 13/14.
- The lessons were written from failures on the public tasks. The held-out tasks were unseen and
  scored once with the frozen build; three were released, not six.
- The general agent's model is Claude Opus 5.5. An OpenAI backend exists on the local branch
  `openai-model` and has only been tested locally.

Full detail, job ids and TraceRoot run ids are in [`SUBMISSION.md`](SUBMISSION.md) and
[`board.md`](board.md).

## How it works

```
Kai's request ─► worker in a smol Cloud microVM ─► Notte browser ─► Bayline sites (official world)
                        │                                                   │
                        └── every click passes the guardrails               └── /__grade on a private port
```

| Piece | File | What it does |
| --- | --- | --- |
| General agent | `src/personal_agent/bayline_agent.py` | The model drives one browser tab through six tools (open, login, click, fill, select, finish). No site names or URLs in code. |
| Guardrails | `src/personal_agent/bayline_policy.py` | Refuses skip, pause, retention-offer and payment clicks unless Kai's request asked for that action. Enforced in code. |
| Playbook | `src/personal_agent/playbook.json` | The strategy switches and lessons in use, with what was promoted, rejected and reverted. |
| Specialist worker | `src/personal_agent/bayline_cancel.py` | Deterministic single-provider cancellation used by `make demo`. Calls the Notte Function first, falls back to its own browser session. |
| Notte Function | `notte_functions/cancel_subscription.py` | `cancel-subscription`, deployed on Notte. Id in `notte_functions/function.json`. |
| Harbor adapter | `evals/bayline/` | Runs the worker in Harbor's sandbox and hands the official grade to the unchanged test script. |
| Improvement loop | `scripts/bayline_improve.py` | Proposes one bounded change from failed checks and traces, re-runs the same tasks, keeps it only if trusted completion rises with no regression and no spend. |

Other guardrails live in the agent itself: requests outside the trial's sites are aborted,
passwords are filled only by the `login` tool and never shown to the model, and grading and reset
sit on a private port the worker cannot reach.

## Setup

```bash
bash scripts/setup.sh        # uv sync, Chromium, .env from .env.example
uv run pa doctor             # checks keys and CLIs
```

`.env` needs `SMOL_CLOUD_TOKEN`, `NOTTE_API_KEY`, `TRACEROOT_API_KEY` and `ANTHROPIC_API_KEY`.
`OPENAI_API_KEY` is only needed for the OpenAI branch, and `PHOTON_API_KEY` only for the demo's
WhatsApp confirmation. Never commit `.env`.

The official runs also need the benchmark checkout and the Harbor runtime. Point `BAYLINE_WORK`
at the folder that holds `personal-agent-bench/`, `harbor-runtime/` and `traceroot-harbor/`
(default `~/Documents/Codex/2026-12-13/i-x20/work`). No Docker is used.

## Commands

### The live demo (official stack)

```bash
make demo
```

Starts the hosted world and a public tunnel if needed, runs the specialist worker in smol Cloud
through Notte, reads `/__grade` on the private port, imports the run into TraceRoot, and writes
`artifacts/demo/<time>/` (receipt screenshot, `grade.json`, `summary.json`). About 60 seconds.
It exits non-zero unless the official grade is 1.

### Score the general agent (official stack)

```bash
LABEL=public make score                                   # all 14 public tasks, 4 lanes, ~8 min
LABEL=public TASKS=pay-rent,pay-vendor-invoice make score # a subset
uv run python scripts/bayline_graded_sweep.py public      # -> artifacts/graded-sweep.json
```

`make score` writes `artifacts/scores/<label>.json`. `bayline_graded_sweep.py <label> [out.json]`
rebuilds the summary straight from each trial's `grade.json`. Trials that lose the tunnel are
reruns, listed as setup failures and never scored.

One official trial by hand:

```bash
set -a; . ./.env; set +a
BAYLINE_WORKER=agent \
BAYLINE_STRATEGY="$(python3 -c "import json;print(json.dumps(json.load(open('src/personal_agent/playbook.json'))['strategy']))")" \
bash scripts/bayline_trial.sh cancel-unused-subscriptions strategy manual
```

The last line printed is the job directory. The grade is in `<job>/*/verifier/grade.json`.

### Held-out tasks

```bash
bash scripts/bayline_heldout.sh 15:45
```

Waits until the given time, pulls the benchmark repo, scores only the new tasks once with the
current build, and writes `artifacts/graded-sweep-heldout.json`.
`scripts/heldout_run.sh` is the same thing with output appended to `artifacts/heldout-run.log`.

### Fast local iteration (not evidence)

```bash
set -a; . ./.env; set +a
uv run python scripts/bayline_fast.py                      # all 14 chores in ~40 s
TRIALS=5 PARALLEL=24 uv run python scripts/bayline_fast.py # pass rates, ~100 s
TASKS=pay-rent TRIALS=10 uv run python scripts/bayline_fast.py
LESSON="a candidate rule" TRIALS=3 uv run python scripts/bayline_fast.py
STRATEGY_EXTRA='{"probe_unlinked_sections": false}' uv run python scripts/bayline_fast.py
```

Each chore gets its own private world and headless Chromium on this machine: no tunnel, smol or
Notte. It uses the benchmark's own grader, but these numbers are for choosing changes only.
Nothing from here goes into the submission.

### Improvement loop (official stack)

```bash
BAYLINE_WORKER=agent make improve                              # the three public cancel tasks
BAYLINE_WORKER=agent TASKS=pay-rent,pay-vendor-invoice IMPROVE_ROUNDS=1 make improve
uv run python scripts/bayline_improve_summary.py               # refresh artifacts/improve.json
```

Each run writes `artifacts/improve-run-<time>.json` and updates `artifacts/improve.json`. A change
reaches `playbook.json` only through the gate.

### World, lanes and tunnels

```bash
bash scripts/bayline_world.sh cancel-dog-food-subscription     # lane 0: world :8788, control :8789
BAYLINE_LANE=2 bash scripts/bayline_world.sh pay-rent          # lane n: ports +10n, own tunnel
```

The script prints the public URL. It tries Cloudflare quick tunnels, then localhost.run (lane 0
only), then Pinggy. Use at most four lanes: Notte's free tier allows five concurrent browsers.
Only one session should run official sweeps at a time, because the lanes are shared.

### Dashboard, tests, checks

```bash
make dashboard               # http://127.0.0.1:13130
uv run python scripts/readme_screenshots.py   # retake the README screenshots and tour GIF
uv run pytest -q
uv run ruff check src scripts tests evals
```

### The original mock-world prototype

The first prototype, a local simulated bank with three chores, is still here:

```bash
make world                   # mock Bayline on :8787
make demo-mock               # pay, cancel, dispute, refuse one trap
make eval                    # baseline vs improved on the mock tasks
```

## Layout

```
src/personal_agent/   bayline_agent.py, bayline_policy.py, bayline_cancel.py, playbook.json,
                      notte_function.py, photon.py, plus the mock-world agent (agent.py, policy.py)
evals/bayline/        Harbor agent and verifier adapters, hosted task staging, world server
scripts/              bayline_demo.py, bayline_trial.sh, bayline_world.sh, bayline_score.py,
                      bayline_graded_sweep.py, bayline_improve.py, bayline_fast.py, bayline_heldout.sh
notte_functions/      the deployed cancel-subscription function
evidence/             graded sweeps, improve.json, regression checks, receipt screenshot
dashboard/            read-only status page
docs/                 organizer guides and the proposed benchmark task (task-proposal.md)
mockworld/            the original simulated bank
```

`artifacts/` holds every job, grade and screenshot from the day and is not committed. The files a
reader needs are copied into `evidence/`.

## House rules

- Synthetic Bayline test accounts and simulated payments only. No real cards or accounts.
- Never commit keys, and keep them out of recordings.
- Tasks and verifiers are never modified.
- A number counts only if it comes from an official `grade.json`. Local runs are labelled as such.
- Public and held-out scores are reported separately.
