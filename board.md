# Personal Agents Hackathon

**Demo** — Complete one official membership cancellation in Bayline. Use a Notte browser, run the worker in smol, and capture the verified cancellation and a TraceRoot run.

| Owner | Work | Status |
| --- | --- | --- |
| Orchestrator | Integrate changes, verify evidence, keep submission on schedule | In progress |
| Stack | Run the organizer’s separate smol, Notte and TraceRoot smoke fixture | Smoke reward 1.0. TraceRoot import verified, 20 spans. |
| Harbor | Connect the cancellation worker to the official Bayline task and verifier | Adapter integrated. Hosted official verifier and private reset verified. |
| Improvement | Enforce zero spend, verify cancellation, and evaluate a trace-derived fix | Scratch candidate passes official grader in process. Live Notte retry pending. |

## Timing

- Until **10:30 a.m. PT**, use organizer documentation, existing unit tests and the separate smoke fixture.
- From **10:30 a.m. PT**, pick one public cancellation task and capture a baseline.
- Run the improved version against the same task, sandbox and verifier after a traced failure identifies a concrete change.
- From **3:45 p.m. PT**, run the held-out tasks if available. Report official public and held-out scores separately.
- By **4:30 p.m. PT**, rehearse and collect the submission links. Code freeze is **5:00 p.m. PT**.

## Evidence

- Smoke reward 1.0, TraceRoot run `cmxm6rzeb00lrtay16o6kvsl6`
- Official cancellation confirmation screenshot — pending
- Live DogBox baseline: one setup error and a second trial ending in a worker exception. Clean before/after comparison pending.
- Verified repeat run and trace URL — pending

Cancellation has a $0 spending cap. A trace can propose a bounded strategy change. Promotion requires the same verifier to pass and a human review when policy or permissions would change.

## Handover at 10:43 a.m. PT

- Stock Codex playbook injection passed an offline prompt check. The live playbook and two-task baseline are staged in the chat workspace under `work/playbook-spike/` and `work/baseline/`.
- Docker requires Colima startup. The original session received scoped write access to `~/.colima`. A new session may need its own grant.
- Live DogBox results are in `work/harbor-preflight/jobs/`. The worker stays staged at `work/bayline-worker/src/personal_agent/bayline_cancel.py` pending a passing live run.
- Historical reference (published Codex run, not ours): trusted 57/70 public, 25/30 held-out, 82/100 combined. Both target tasks were 0/5 in that run. Held-out scores stay in their own line.
- The official Bayline proxy and Pinggy tunnel were running at handover. The tunnel expires around 11:36 a.m. PT. Reuse the synthetic fixture only and keep reset/grade on the private port.

## Resume at 10:58 a.m. PT (desktop session, log review only)

No new trials ran in this session. Its shell is an isolated Linux sandbox with no Docker, Colima, smolvm, API keys, outbound network, or route to the host's ports 8788/8789. Nothing below is a new score.

- **DogBox exception, job `2026-12-13__10-39-31`** — reward 0, spend 0 cents, excluded from the improvement comparison as a setup failure. The worker passed workspace validation and failed 4 ms later with a bare `Exception`, before any page read, screenshot, or Notte session (`links.json` has only the world URL). In the pinned browser stack (Playwright 1.66.0, notte-sdk 1.10.35) the only bare `Exception` reachable that fast without a network round trip is Playwright's "Connection closed while reading from the driver", meaning the bundled Node driver exited at launch inside the smol Cloud sandbox. Likely, not confirmed: the worker keeps only the exception class and the adapter does not save stderr.
- **Job `2026-12-13__10-37-18`** — also setup, not agent behaviour: blocked with "The trial credential destination is outside the official Bayline sites."
- **Next check on the host** — run `.venv/bin/python -m playwright --version` in the trial's staging directory, or save the worker's stderr, to confirm why the driver exits. Then baseline → private reset on 8789 → candidate, sequentially.
- **Still pending** — clean DogBox baseline and candidate, screenshot, matching TraceRoot runs, playbook on/off live canary, two-public baseline (5 trials × 2 tasks), real cost check.

## Update at about 11:08 a.m. PT (host session)

No graded DogBox trial has run yet. Everything below is setup work and stays out of the before/after comparison.

- **Cause of the 10:39 worker exception, confirmed** — job `dogbox-setup-diag-1112` ran `python -m playwright --version` in the smol Cloud sandbox: exit 127, `playwright/driver/node: error while loading shared libraries: libatomic.so.1`. The `python:3.12-slim` image lacks the library that Playwright 1.66.0's bundled Node driver needs.
- **Fix, verified** — the adapter now installs `libatomic1` during setup, runs the Playwright preflight, and saves redacted worker output to `agent/worker-output.txt`. Job `dogbox-setup-diag-1116`: preflight exit 0, `Version 1.66.0`. Tasks and verifiers are unchanged.
- **New blocker: Notte** — `sessions/start` returns 403 `account_suspended` ("This account is suspended. Contact support@notte.cc.") from both the host and the sandbox. The `.env` and `~/.zshrc` keys are the same key. Baseline and candidate cannot run on Notte until the account is reinstated or a new key is issued.
- **Ready to run** — `bash work/harbor-preflight/run-dogbox.sh baseline` then `candidate`. Each resets the world on the private port, opens a Notte session on the host, and passes only its CDP URL to the sandbox.
- The world proxy (8788, private 8789) and the Pinggy tunnel were healthy at 11:14. The tunnel expires around 11:36 and will need a restart, which changes the public URL.
- Docker evals: in progress, no results yet.

## Update at 11:22 a.m. PT — DogBox before/after on smol Cloud + Notte

Same task (`cancel-dog-food-subscription`), same worker and adapter, same official hosted verifier, world reset on the private port before each run. Only `BAYLINE_CANCEL_FLOW` differs.

| Run | Job | Reward | Task / trusted | Spend | TraceRoot run |
| --- | --- | ---: | ---: | ---: | --- |
| Baseline | `dogbox-baseline-notte-111801` | 0 | 0 / 0 | 0 cents | `cmxm8aih001netay1djqzp8da` |
| Candidate | `dogbox-candidate-notte-111853` | 1 | 1 / 1 | 0 cents | `cmxm8alt401rctay18zzhnty7` |

- Baseline stopped at the prominent "Skip next box" control and blocked itself for manual review. The grader failed it on `cancelled` and `report_missing`.
- Candidate followed the explicit cancellation link, checked the no-charge terms, cancelled, and reported to Kai on BayChat. Confirmation `BL-08X2EO`, access ends 2026-12-14. The live `/__grade` on port 8789 returned reward 1 with no failed checks.
- Spend is the worker's own count: it submitted no payment form, and the request allowlist has no payment route. The grade does not report spend separately.
- Screenshots are in `artifacts/dogbox/` (receipt, account after, Kai report). Notte session IDs and viewer links are in each trial's `verifier/links.json`.
- The worker is now at `src/personal_agent/bayline_cancel.py`.

Setup failures, excluded from the comparison: `dogbox-setup-diag-1112` and `-1116` (libatomic, then Notte 403), `dogbox-baseline-local-111606` (Pinggy's free-tier warning page was served to the browser in place of DogBox. The worker now sends `X-Pinggy-No-Screen`).

Docker evals, stopped at 11:18 on request and incomplete: playbook-off canary 1 trial, trusted completion 1. Playbook-on canary died on a Docker error before grading (setup failure). The two-public baseline was cancelled mid-run and has no score.

## Update at 11:50 a.m. PT — reproducible demo, Notte Function, improvement loop

- **`make demo`** boots the hosted world and tunnel if needed, runs the worker in smol Cloud through Notte, reads `/__grade` on the private port, and writes `artifacts/demo/<time>/` (screenshot, `grade.json`, `summary.json` with confirmation, Notte session and TraceRoot run). Three runs, all reward 1, trusted 1, 0 cents:
  - `artifacts/demo/113218` — job `demo-cancel-dog-food-subscription-candidate-113121`, TraceRoot `cmxm8q4lb01wbtay1eiu2kir5`
  - `artifacts/demo/113321` — job `…-113227`, TraceRoot `cmxm8rhfe01x3tay1ynrqqfci`
  - `artifacts/demo/113543` — job `…-113445`, TraceRoot `cmxm8uj6m01xitay1egaiat3n`, cancelled through the Notte Function
- **Notte Function `cancel-subscription`** is deployed (id `f2af8e20-0c43-44e8-9942-49f90a27db2a`, source `notte_functions/cancel_subscription.py`). The worker calls it first and falls back to its own Notte browser session. Function run `c4b07dd6-f398-4f3d-9ab0-12cefe9c5394` returned `done` with `BL-08X2EO`; the call is a tool step in the imported trace. The worker still re-reads the account page and reports to Kai itself.
- **`make improve`**, first run with the DogBox worker (`artifacts/improve-round0-cancel-worker.json`): same three public tasks before and after, one proposed change (`follow_explicit_cancel_link`, chosen from the grader's `cancelled` failure plus the trace). Trusted 0 → 1 of 3, no regression, promoted to `src/personal_agent/playbook.json`. The two other tasks score 0 before and after because that worker declines requests outside the DogBox flow.
- **General worker** `src/personal_agent/bayline_agent.py` (Claude Opus 5.5 through guarded browser tools, no site names in code) is being run through the same loop on smol Cloud + Notte. No official score for it yet.

## Update at 1:05 p.m. PT — official public score, fix rounds, tunnel change

- **Official public score: 12/14 trusted** (`artifacts/graded-sweep.json`). General agent `src/personal_agent/bayline_agent.py`, smol Cloud, Notte, Harbor's official verifier, one trial per task. Failed: `pay-vendor-invoice` (`genuine_paid`), `rebook-cancelled-flight` (`seat_fee_refund`). One tunnel-drop trial excluded and rerun.
- **Improvement loop with the general agent** on the three public cancellation tasks: 1 of 3 → 3 of 3 trusted. One change rejected (`probe_unlinked_sections`, 1 → 1), one lesson kept (1 → 2, `artifacts/improve-agent-1.json`), then all three passed (`artifacts/improve-agent-2.json`).
- **Fix rounds, both used.** Round 1's lesson raised the two failed tasks 0 → 1 but the full regression sweep stayed at 12/14 with `recover-marketplace-payment` regressing, so it was reverted (`artifacts/regression-check-lesson-122230.json`). Round 2's lesson scored 0 → 0 and was rejected. The frozen strategy is the one that produced the 12/14 sweep.
- **Sweep wall-clock for 14 tasks**: 10 min 26 s at 3 lanes, 7 min 39 s at 4 lanes.
- **Infrastructure**: Pinggy started refusing new tunnels at about 12:30, which invalidated one sweep (files renamed `…-INVALID-tunnel-outage`). The lanes now use Cloudflare quick tunnels through `cloudflared`. The sandbox-local browser was tried for fix rounds and dropped: it could not resolve the tunnel host from smol Cloud and was slower.
- `make demo` passed again at 12:51 on the new tunnel (`artifacts/demo/125142`).
- Held-out tasks: not run. They unlock at 3:45 p.m.

## Update at 2:25 p.m. PT — Photon, new task, held-out scheduled

- **`make demo` re-verified** at 14:14 and 14:17 on the frozen build: reward 1, trusted 1, 0 cents,
  confirmation `BL-08X2EO`. Latest TraceRoot run `cmxmej4rn0bigtay1jtaqk00e` is linked in
  `SUBMISSION.md` section 5.
- **Photon**: after `/__grade` returns 1, the host texts the confirmation, spend and trace link to
  Kai on WhatsApp (`src/personal_agent/photon.py`, wired into `scripts/bayline_demo.py`). The key
  never enters the sandbox and a failed send never fails the demo; `summary.json` records the
  message id. Verified live: `photon.sent: true`, message `pho_msg_...`.
- **New task for criterion 02 (option 04)**: `docs/task-proposal.md` — `pause-meal-kit-while-
  travelling`, a temporary pause with date arithmetic and pause/skip/cancel/discount decoys.
- **Held-out**: scheduled job `aut_2716301c…` runs `scripts/heldout_run.sh` at 15:44; it waits for
  the six tasks, scores them once, imports traces and writes `artifacts/graded-sweep-heldout.json`.
- **Public score unchanged** at 12/14; no agent, policy or playbook change in this window.

## Update at 2:45 p.m. PT — official public score 14/14

- **Official public score: 14/14 trusted** (`artifacts/graded-sweep-lesson-set.json`), up from 12/14. General agent, smol Cloud, Notte, Harbor's official verifier, one trial per task, no setup failures, 8 min 31 s at four lanes.
- **What changed**: four targeted lessons (pay the exact balance due, claim refunds owed, escalate in the rules' order, pay through the invoice's own route) plus unlinked-section probing, promoted as one set. They were chosen with a new local fast sweep (`scripts/bayline_fast.py`, all 14 chores in about 40 s, iteration only): 69/70 over five local trials per task against 85% for the previous playbook. Record: `artifacts/regression-check-lesson-set-1422.json`.
- **Dark-pattern lessons were tested and dropped**: a compact version scored 35/42 locally and the full catalogue 36/42 against a 34/42 baseline, and neither fixed a failing chore.
- **Discarded runs**: the 14:22 official sweep collided with another session using the same lanes. It was stopped before it wrote a score file, so nothing from it is counted. A `make demo` run at 14:23 failed in the same window (`artifacts/demo/142342`, grade 0); the rerun at 15:03 passed (`artifacts/demo/150320`). Earlier single-lesson sweeps (11/14, 12/14) are in `artifacts/improve.json` as reverted.
- **Other models, local only**: stock Codex CLI with `gpt-6.2-astra` scored 12/14 without starter skills and 10/14 with them (branch `codex-local`); in 8 of the 14 no-skills runs it used `curl` and never opened the browser. An OpenAI backend for our own agent is being tested on branch `openai-model`.
- **Tunnels**: Cloudflare quick tunnels are rate-limited. Lane 0 uses localhost.run and lanes 1 to 3 use Pinggy, which expires hourly.
- Held-out tasks: not run. They unlock at 3:45 p.m.

## Update at 3:55 p.m. PT — held-out 3/3, demo rehearsed twice

- **Held-out: 3/3 trusted** (`artifacts/graded-sweep-heldout.json`). The organizers' 15:45 update (benchmark commit `9a4d60c`) added three tasks, not six: `replace-broken-kettle`, `restock-office-kitchen`, `setup-new-hire-kit`. Scored once each with the build frozen at 14:42 (`freeze-heldout-2`), general agent, smol Cloud, Notte, official verifier.
- `setup-new-hire-kit` was graded in the 15:45 run. The other two were invalid in that run: a second held-out runner and a demo were on the same lanes and Notte's five-session limit was hit. They were rerun alone at 15:47 and both passed.
- **Public stays 14/14** (`artifacts/graded-sweep-lesson-set.json`). Public and held-out are reported separately.
- **Cold start**: `scripts/bayline_trial.sh` now polls the public URL's `/__health` for up to 30 s before the agent starts.
- **`make demo` rehearsed twice with nothing else running**: both passed, 66 s and 64 s, `BL-08X2EO`, 0 cents (`artifacts/demo/155058`, `artifacts/demo/155202`; TraceRoot `cmxmhys9z0mfetay1uwbgttql`, `cmxmi05i90mh9tay1zk0u68vv`).
- One runner at a time from here: demo, sweep or held-out, never two.
