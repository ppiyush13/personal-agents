# Submission — fill this in and paste into BuilderBase before 17:00

**Project name**
> _the agent's name, as it appears on the awards board_

**One line on what it does**
> _e.g. "Pays, cancels and disputes money chores in a real browser, inside a sandbox, with a hard
> spending cap — and gets better each run from its own traces."_

**Tools used**
> Notte · smol machines · traceroot · OpenAI · (Photon / Primitive if used)

**GitHub repo**
> https://github.com/<you>/personal-agents

**Demo video or live URL** (a link is required; a video is not)
> <live url or recording>

**Bench result** (optional — public and held-out separately)
> public: __/14 · held-out: __/6
> or: bug report / proposed task / verifier fix — one paragraph

**How is your agent contained?**
> Runs inside a smol machine (isolated microVM, own kernel). The payment card is a virtual test
> card with a $1,500 hard per-charge limit enforced server-side. Payee allowlist and a $300
> approval threshold live in `policy.py`, not in the prompt. Credentials are substituted, so the
> VM can use keys it cannot read. Every step is traced in traceroot.

**Permissions**
> Agree to hosts sharing the project publicly with credit. / Adjust as you prefer.

---

## Final checks

- [ ] Repo pushed, `.env` not committed, no keys in git history or recording
- [ ] `uv run pa doctor` clean
- [ ] `make demo` passes on the machine you will demo from
- [ ] `make eval` numbers saved to `artifacts/eval-compare.json`
- [ ] Screenshot of a receipt saved
- [ ] traceroot trace link copied
- [ ] Laptop charged, charger packed, browser zoom set for the room
- [ ] One-sentence pitch rehearsed
