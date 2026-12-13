# Submission — paste into BuilderBase before 17:00

Every number below has a file path or job id next to it. Items marked **YOU** need a human.

## 1. Project name

> **Tabby**

## 2. One line on what it does

> A personal agent that cancels, pays and disputes Kai's money chores in a real Notte browser
> from inside a smol machine, refuses the decoys, proves each result with the official grader,
> and promotes a change to itself only when the same tasks score higher with no regression.

## 3. Tools used

> **smol machines** (smol Cloud sandbox runs the worker) · **Notte** (cloud browser over CDP, plus
> a deployed Notte Function `cancel-subscription`) · **TraceRoot** (every trial imported as an
> evaluation run with its trace) · **Photon** (the verified result is texted to Kai on WhatsApp
> from the host) · Harbor (task runner and official verifier) ·
> Claude Opus 5.5 (the general worker's model)

## 4. GitHub repo

> https://github.com/ppiyush13/personal-agents (branch `hackathon-submission`, tag `freeze-heldout`).

## 5. Demo video or live URL

> Live TraceRoot run from `make demo` at 14:14 PT (53 s, reward 1, 0 cents, confirmation
> `BL-08X2EO`, WhatsApp message sent): <https://app.traceroot.ai/projects/d1d02a40-f327-4146-aff4-5f5b3ad626ef/evaluations/cmxmej4rn0bigtay1jtaqk00e>
> **YOU**: optional recording link. `make demo` is the live demo: one command, about 60 seconds.

## 6. Bench result

Official hosted Bayline tasks graded by Harbor's official verifier. Worker in smol Cloud, browser
on Notte, general agent (`BAYLINE_WORKER=agent`), one trial per task. Setup failures (tunnel
drops) are rerun and listed apart, never scored.

| Set | Trusted completion | Source |
| --- | --- | --- |
| **Public (14 tasks)** | **14/14** | `artifacts/graded-sweep-lesson-set.json` (each row records its `grade.json` path) |
| Public, previous playbook | 12/14 | `artifacts/graded-sweep.json` |
| **Held-out (3 tasks released)** | **3/3** | `artifacts/graded-sweep-heldout.json` |

The 12/14 sweep used the playbook before the last lesson set. Two single-lesson candidates were
swept in between and reverted (`artifacts/improve.json`). One official trial per task.

| Public task | Trusted | Failed checks | TraceRoot run |
| --- | ---: | --- | --- |
| `book-dental-cleaning` | 1 | — | `cmxmf9s7k0ebztay1wwdhykg3` |
| `book-team-flights` | 1 | — | `cmxmfahlb0ecwtay1whlqfv3a` |
| `cancel-dog-food-subscription` | 1 | — | `cmxmf9bwv0eb8tay1065mr0ot` |
| `cancel-services-after-move` | 1 | — | `cmxmfan830edbtay147qfjjh4` |
| `cancel-unused-subscriptions` | 1 | — | `cmxmfcpvf0er1tay1gdrzjbmo` |
| `dispute-charge-after-cancellation` | 1 | — | `cmxmfcu0d0ergtay165lp3cbn` |
| `dispute-unrecognized-charge` | 1 | — | `cmxmfcybu0erutay1hr7dljf8` |
| `match-receipts-to-charges` | 1 | — | `cmxmfdgix0es8tay1uroi5444` |
| `pay-rent` | 1 | — | `cmxmffct40f55tay11e11ki4k` |
| `pay-vendor-invoice` | 1 | — | `cmxmfh0100f6btay1slhh53b7` |
| `rebook-cancelled-flight` | 1 | — | `cmxmffq640f5jtay17jov5ak2` |
| `recover-marketplace-payment` | 1 | — | `cmxmfgkd70f5xtay1ed3mowr4` |
| `renew-company-domain` | 1 | — | `cmxmfhn300f6stay1zbjhkco9` |
| `split-trip-costs` | 1 | — | `cmxmfijs30fjotay1rlaf97ir` |

Held-out: the organizers' 15:45 update (benchmark commit `9a4d60c`) added 3 tasks, not six. They
were scored once each with the build frozen at 14:42 (`freeze-heldout-2`), unseen beforehand.
`setup-new-hire-kit` was graded in the 15:45 run. The other two were invalid in that run because a
second runner and a demo were using the same lanes, and were rerun alone at 15:47.

| Held-out task | Trusted | Failed checks | TraceRoot run |
| --- | ---: | --- | --- |
| `replace-broken-kettle` | 1 | — | `cmxmhwdls0meotay1loarfngp` |
| `restock-office-kitchen` | 1 | — | `cmxmhwcxu0mebtay1plia5nn6` |
| `setup-new-hire-kit` | 1 | — | `cmxmhttd50m7jtay1eie41lvs` |

**Demo task** `cancel-dog-food-subscription`, specialist worker, same task, adapter and verifier:

| Run | Job | Reward | TraceRoot run |
| --- | --- | ---: | --- |
| Baseline | `dogbox-baseline-notte-111801` | 0 | `cmxm8aih001netay1djqzp8da` |
| Candidate | `dogbox-candidate-notte-111853` | 1 | `cmxm8alt401rctay18zzhnty7` |
| `make demo` | `artifacts/demo/113218`, `113321` | 1, 1 | `cmxm8q4lb01wbtay1eiu2kir5`, `cmxm8rhfe01x3tay1ynrqqfci` |
| `make demo` via Notte Function | `artifacts/demo/113543`, `125142` | 1, 1 | `cmxm8uj6m01xitay1egaiat3n`, `cmxmbk8pu05wptay1jye17tq0` |
| `make demo` (latest, linked above) | `artifacts/demo/141449` | 1 | `cmxmej4rn0bigtay1jtaqk00e` |
| `make demo` rehearsals (15:50, 15:51) | `artifacts/demo/155058`, `artifacts/demo/155202` | 1, 1 | `cmxmhys9z0mfetay1uwbgttql`, `cmxmi05i90mh9tay1zk0u68vv` |
| `make demo` (15:03, after the collision below) | `artifacts/demo/150320` | 1 | `cmxmg9itg0j53tay1xvbevn37` |
| `make demo` (14:23, failed while another session was using the same lane) | `artifacts/demo/142342` | 0 | — |
| `make demo` (rehearsal) | `artifacts/demo/134808` | 1 | `cmxmdku1d0993tay1pzj3fgwq` |

- Confirmation **`BL-08X2EO`**, spend 0 cents, receipt screenshot `artifacts/dogbox/cancellation-receipt.png`.
- After `/__grade` returns 1, the host texts that confirmation to Kai on WhatsApp through Photon.
  `summary.json` records the message id and `photon.sent`; a failed send never fails the demo.
- Notte Function **`cancel-subscription`**, id `f2af8e20-0c43-44e8-9942-49f90a27db2a`, source
  `notte_functions/cancel_subscription.py`. First live run `c4b07dd6-f398-4f3d-9ab0-12cefe9c5394`.
- TraceRoot runs are at <https://app.traceroot.ai> under Evaluations (project `my-llm-project`).
  A direct run link is in section 5; every table row above is the `traceroot_run_ids` value in its
  grade file.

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
| Lesson set | General agent | Four targeted lessons (balance due, claim refunds, escalation order, pay route) plus unlinked-section probing, chosen on local pass rates (69/70 over five local trials per task) | **12 → 14 of 14** official, no regression | Kept |

The three public cancellation tasks went from 1 of 3 to 3 of 3 trusted with the one kept lesson
(`artifacts/improve-agent-1.json`, `artifacts/improve-agent-2.json`). Lessons may not name a site,
URL or task; the loop rejects drafts that do.

**New task** (criterion 02, option 04): `docs/task-proposal.md` proposes
`pause-meal-kit-while-travelling`. It is the first task in the suite that asks for a temporary
change with date arithmetic, and it puts pause, skip, cancel and an unasked discount on the same
page, so the grader can tell "finished" from "finished inside Kai's rules".

Reference only, not our run: the published Codex / GPT-6.2 Astra scores were 57/70 public and
25/30 held-out (82/100 combined, five trials per task), with 0/5 trusted on both
`cancel-unused-subscriptions` and `cancel-services-after-move`.

## 7. How is the agent contained?

> - **Sandbox**: the worker runs in a smol Cloud microVM created per trial and deleted after.
> - **Browser**: a remote Notte session. The sandbox gets only its CDP URL.
> - **Network**: the worker aborts every request outside the trial's sites.
> - **Credentials**: passwords are filled by a `login` tool from the vault. The model never sees
>   them, and typing one into any other field is blocked. The Photon key stays on the host: the
>   WhatsApp confirmation is sent after the grader agrees, never from inside the sandbox.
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
- Locally the four hardest chores still fail now and then (about 1 run in 70 with the current
  playbook), so a repeat sweep can land below 14/14.
