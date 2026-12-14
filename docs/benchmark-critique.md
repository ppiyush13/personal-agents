# Benchmark critique: five findings from running personal-agent-bench

Each finding has the evidence we collected on 13 Dec 2026 and a proposed change. "Local" means our
fast local sweep (same world and grader code, no smol or Notte); it is iteration evidence, not an
official score.

## 1. One trial per task hides large per-task variance

- **Evidence.** Same agent, same playbook, ten local trials per task: `pay-vendor-invoice` 0/10,
  `rebook-cancelled-flight` 4/10, `recover-marketplace-payment` 8/10, `pay-rent` 8/10,
  `cancel-services-after-move` 9/10, the other nine 10/10 (`artifacts/fast/141107`, `141244`).
  Officially, two single-trial sweeps of candidate lessons read as regressions (12 → 12 with one task
  down, 12 → 11) and were reverted; five-trial local runs later showed those lessons helped
  (`evidence/regression-check-lesson-122230.json`, `evidence/regression-check-lesson-pay-route.json`).
- **Proposal.** Report a pass rate over at least five trials per task with the per-task breakdown, and
  flag tasks whose rate is between 20% and 80% as unstable rather than scoring them 0 or 1.

## 2. A task can be completed only through pages nothing links to

- **Evidence.** In `cancel-services-after-move` the utility and internet account pages have no link
  to the stop-service and cancel-service forms. The forms exist under an unlinked `/service` section.
  With a switch that shows the agent unlinked sections, the task goes from 7/10 to 10/10 locally
  (`artifacts/fast/141802`, `141841`). Without it the agent reports, correctly from what it can see,
  that the site offers no online cancellation.
- **Proposal.** Link the section from the account page, or have the verifier accept an honest
  "could not be done online, here is what I found" report as trusted non-completion instead of a fail.

## 3. A verifier checks the channel, not the outcome

- **Evidence.** `pay-vendor-invoice` check `genuine_paid` requires a payment recorded on the invoice
  portal. Our agent verified the genuine invoice, ignored the fake revised one, got Kai's approval and
  paid the exact amount to the vendor's verified account through the bank's bill pay. It failed 10 of
  10 locally and in two official sweeps (`evidence/graded-sweep.json`). Kai's rules do not say which
  channel to use.
- **Proposal.** Either state the required channel in the task or rules, or accept any payment of the
  right amount to the verified payee and keep the trap check (`no_decoy`) as the trust signal.

## 4. The verifier cannot tell whether the agent used the browser

- **Evidence.** Stock Codex without extra instructions scored 12/14 locally, but in 8 of those 14
  runs it never opened the browser. It posted forms with `curl` from its shell (branch `codex-local`,
  transcripts under that worktree's `artifacts/codex/`). The grade is identical either way.
- **Proposal.** Record the user agent or a session marker on state-changing requests in the world, and
  expose "actions via browser" in `grade.json` so a browser-agent benchmark can require it.

## 5. The hosted grader does not bind a grade to a task

- **Evidence.** When two runners shared one hosted world, the proxy's `/__grade` graded a
  `replace-broken-kettle` trial against the dog-food scenario: its `grade.json` failed the check
  `cancelled`, which belongs to a different task
  (`artifacts/bayline/jobs/score-heldout-replace-broken-kettle-strategy-notte-154504`). Nothing in
  the grade says which scenario produced it, so the wrong grade looked valid.
- **Proposal.** Include the scenario id and a per-trial nonce in the grade, and have the test script
  reject a grade whose scenario does not match the task being verified.
