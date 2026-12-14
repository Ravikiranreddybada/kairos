# Build prompt: finish everything left in Kairos

Finish Kairos end to end. Work through the whole list without stopping to ask me between phases.

**Read first:** `CLAUDE.md`, `docs/12-next-level/PLAN.md` (flaws F01-F33 and six phases),
`docs/12-next-level/AUDIT.md` if it exists, `DESIGN.md`, and
`docs/10-production-readiness/11-deferred.md`.

**Scope**
- Every flaw in PLAN.md, every FAIL in AUDIT.md, and any unfinished item you find in the docs or code.
  Add new findings to PLAN.md with the next ID, then fix them too.
- Order: phases 1 to 6 as written. Within a phase, S1 before S2 before S3.
- This is a portfolio project. Skip real deployment work: cloud accounts, a real cluster, KMS, paging,
  ERP connections, SOC 2. Do not buy anything or create a paid service.

**How to work**
- Keep the invariants in `CLAUDE.md`. Tools stay read-only: any write comes from a signed-in user's click.
- UI follows `DESIGN.md` and the UVentra reference. It must not look AI-generated: no invented numbers,
  fake greetings or decorative badges.
- Write and run tests for what you build, including web tests. The "no tests" rule in `CLAUDE.md` is for
  the production-readiness plan, not this work.
- Check each fix by using it: in a real browser at desktop and mobile width, and against the database for
  anything that writes. Chrome is not installed; use `playwright-core` with the Chromium in
  `~/.cache/ms-playwright/`.
- Use a temporary `KAIROS_DATA_DIR` so `var/` is not overwritten. Stop only containers and processes you started.
- Do not lower eval thresholds or skip tests to get a pass.
- Update every doc that describes something you change, in the same turn.

**If you are blocked**
- The real model is Gemini (`KAIROS_LLM_PROVIDER=gemini`, ADR-0039); Claude stays optional. Without
  `KAIROS_GEMINI_API_KEY`, test with a stub, mark the real-model eval NOT RUN, and carry on.
- Anything else that needs me (money, an account, a secret): record it, carry on, list it at the end.

**Git and live demo**
- Commit after each phase once `make check`, the service tests and the web build pass.
- Do not push or redeploy. Ask me when everything is finished.

**Finish with** a table of F01 onwards: FIXED (how you checked), NOT FIXED (why) or NOT RUN. Say "done" only
for what you checked.
