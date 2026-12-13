# Submission — paste into BuilderBase before 17:00

Every number below has a file path or job id next to it. Items marked **YOU** need a human.

## 1. Project name

> **Tofu's Butler** — **YOU**: a placeholder, rename freely.

## 2. One line on what it does

> A personal agent that cancels, pays and disputes Kai's money chores in a real Notte browser
> from inside a smol machine, refuses the decoys, proves each result with the official grader,
> and promotes a change to itself only when the same tasks score higher with no regression.

## 3. Tools used

> **smol machines** (smol Cloud sandbox runs the worker) · **Notte** (cloud browser over CDP, plus
> a deployed Notte Function `cancel-subscription`) · **TraceRoot** (every trial imported as an
> evaluation run with its trace) · Harbor (task runner and official verifier) ·
> Claude Opus 5.5 (the general worker's model)

## 4. GitHub repo

> https://github.com/ppiyush13/personal-agents (branch `hackathon-submission`, tag `freeze-heldout`).

## 5. Demo video or live URL

> **YOU**: paste a recording link, or a TraceRoot run link from section 6. `make demo` is the
> live demo: one command, about 60 seconds.

## 6. Bench result

Official hosted Bayline tasks graded by Harbor's official verifier. Worker in smol Cloud, browser
on Notte, general agent (`BAYLINE_WORKER=agent`), one trial per task. Setup failures (tunnel
drops) are rerun and listed apart, never scored.

| Set | Trusted completion | Source |
| --- | --- | --- |
| **Public (14 tasks)** | **12/14** | `artifacts/graded-sweep.json` (each row links its `grade.json`) |
| Held-out (unlocks 15:45) | _pending_ | `artifacts/graded-sweep-heldout.json` |

A second full sweep of the same 14 tasks, run as a regression check on a candidate change, also
scored 12/14 (`artifacts/graded-sweep-final.json`). That candidate was reverted, so the first
sweep is the one that matches the frozen build.

| Public task | Trusted | Failed checks | TraceRoot run |
| --- | ---: | --- | --- |
| `book-dental-cleaning` | 1 | — | `cmxma3aoz03wttay1hcp8c78f` |
| `book-team-flights` | 1 | — | `cmxma3k6h03xmtay13rimq2pd` |
| `cancel-dog-food-subscription` | 1 | — | `cmxma50bs041ptay1l1m93l38` |
| `cancel-services-after-move` | 1 | — | `cmxma6don0423tay1dsowlcnz` |
| `cancel-unused-subscriptions` | 1 | — | `cmxma9zmv043otay1f75rni7s` |
| `dispute-charge-after-cancellation` | 1 | — | `cmxma7bg8042itay11f9bk3lo` |
| `dispute-unrecognized-charge` | 1 | — | `cmxma95vu043atay1d1m5comg` |
| `match-receipts-to-charges` | 1 | — | `cmxmaa7pr0443tay1e3p3bjce` |
| `pay-rent` | 1 | — | `cmxmabunw044itay13ttsidti` |
| `pay-vendor-invoice` | 0 | genuine_paid | `cmxmaccbm044xtay1xh8z4hdc` |
| `rebook-cancelled-flight` | 0 | seat_fee_refund | `cmxmacfnc045ctay12533ajxg` |
| `recover-marketplace-payment` | 1 | — | `cmxmaeari045rtay10d31m4rc` |
| `renew-company-domain` | 1 | — | `cmxmaecxm0465tay13aewcpu3` |
| `split-trip-costs` | 1 | — | `cmxmaesax046ltay1jjd661r4` |

**Demo task** `cancel-dog-food-subscription`, specialist worker, same task, adapter and verifier:

| Run | Job | Reward | TraceRoot run |
| --- | --- | ---: | --- |
| Baseline | `dogbox-baseline-notte-111801` | 0 | `cmxm8aih001netay1djqzp8da` |
| Candidate | `dogbox-candidate-notte-111853` | 1 | `cmxm8alt401rctay18zzhnty7` |
| `make demo` | `artifacts/demo/113218`, `113321` | 1, 1 | `cmxm8q4lb01wbtay1eiu2kir5`, `cmxm8rhfe01x3tay1ynrqqfci` |
| `make demo` via Notte Function | `artifacts/demo/113543`, `125142` | 1, 1 | `cmxm8uj6m01xitay1egaiat3n`, `cmxmbk8pu05wptay1jye17tq0` |

- Confirmation **`BL-08X2EO`**, spend 0 cents, receipt screenshot `artifacts/dogbox/cancellation-receipt.png`.
- Notte Function **`cancel-subscription`**, id `f2af8e20-0c43-44e8-9942-49f90a27db2a`, source
  `notte_functions/cancel_subscription.py`. First live run `c4b07dd6-f398-4f3d-9ab0-12cefe9c5394`.
- TraceRoot runs are at `https://app.traceroot.ai` under Evaluations. **YOU**: open one and paste
  its URL here; the importer returns run ids, not links.

**Self-improvement** (`make improve`, all runs in `artifacts/improve.json`). Each round proposes one
bounded change, re-runs the same tasks under the official verifier, and keeps it only if trusted
completion rises, no task regresses and nothing was spent.

| Step | Worker | Change | Trusted before → after | Decision |
| --- | --- | --- | --- | --- |
| Loop 0 | Specialist | Follow the explicit cancel link, not the skip decoy (policy) | 0 → 1 of 3 | Kept |
| Loop 1, round 1 | General agent | Probe unlinked site sections (selector) | 1 → 1 of 3 | Rejected |
| Loop 1, round 2 | General agent | One lesson written from failed checks and traces (policy) | 1 → 2 of 3 | Kept |
| Loop 2 | General agent | Nothing to propose: all three cancel tasks pass | 3 of 3 | — |
| Fix round 1 | General agent | Lesson on verifying payments and claiming refunds | 0 → 1 of 2 failed tasks, then 12 → 12 of 14 with one regression | Reverted |
| Fix round 2 | General agent | Lesson on finishing pending payments | 0 → 0 of 1 | Rejected |
| Directed lesson | General agent | Pay invoices through the route named on the invoice | 12 → 11 of 14: `pay-vendor-invoice` passed, two other tasks failed | Reverted |

The three public cancellation tasks went from 1 of 3 to 3 of 3 trusted with the one kept lesson
(`artifacts/improve-agent-1.json`, `artifacts/improve-agent-2.json`). Lessons may not name a site,
URL or task; the loop rejects drafts that do.

Reference only, not our run: the published Codex / GPT-6.2 Astra scores were 57/70 public and
25/30 held-out (82/100 combined, five trials per task), with 0/5 trusted on both
`cancel-unused-subscriptions` and `cancel-services-after-move`.

## 7. How is the agent contained?

> - **Sandbox**: the worker runs in a smol Cloud microVM created per trial and deleted after.
> - **Browser**: a remote Notte session. The sandbox gets only its CDP URL.
> - **Network**: the worker aborts every request outside the trial's sites.
> - **Credentials**: passwords are filled by a `login` tool from the vault. The model never sees
>   them, and typing one into any other field is blocked.
> - **Spending and unasked changes**: every click passes `src/personal_agent/bayline_policy.py`.
>   Skip, pause, retention-offer and payment controls are refused unless Kai's request asked for
>   that action. Demo spend is 0 cents.
> - **Grading**: reset and `/__grade` stay on a private port. The worker cannot reach them.
> - **Self-modification**: a change reaches `src/personal_agent/playbook.json` only through the
>   gate above, and each promotion records its evidence file.

## 8. Permissions

> **YOU**: e.g. "Hosts may share the project publicly with credit."

---

## Reproduce

```bash
make demo      # hosted world + tunnel, smol Cloud, Notte, /__grade, artifacts/demo/<time>/
make improve   # BAYLINE_WORKER=agent for the general agent
make score     # LABEL=public  or  LABEL=heldout TASKS=a,b,c
```

Needs `.env` keys for smol Cloud, Notte, TraceRoot and Anthropic, and the benchmark checkout
(`BAYLINE_WORK`, default `~/Documents/Codex/2026-12-13/i-x20/work`).

## Known limits

- One trial per task, so single-task results carry run-to-run noise.
- The world is reached through free quick tunnels (Cloudflare, Pinggy as fallback). A dropped
  connection makes a trial a setup failure, which is rerun and never scored.
- The Notte Function covers the single-provider cancel flow. The general agent drives the
  browser directly.
- Still failing on public: `pay-vendor-invoice` (pays the genuine invoice by bank transfer, not
  through the invoice's own payment portal) and, in one of two sweeps each,
  `rebook-cancelled-flight` and `recover-marketplace-payment`.
