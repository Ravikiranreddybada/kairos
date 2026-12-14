# Audit prompt: test everything in Kairos, end to end

Audit the whole of Kairos: web UI, API, copilot, models and every data store. This is test and report only.
**Do not fix code.** Write findings to `docs/12-next-level/AUDIT.md`.

**Read first:** `CLAUDE.md`, `README.md`, `PRODUCT.md`, `DESIGN.md`, `docs/12-next-level/PLAN.md`.
Do not assume PLAN.md is complete or correct: confirm each item yourself and look for what it missed.

**Setup**
- Run the full stack locally with Postgres, Redis and MinIO, with a temporary `KAIROS_DATA_DIR`. Do all
  write tests here.
- On the live demo (https://kairos-web-mu.vercel.app) make read-only requests only.
- Chrome is not installed; use `playwright-core` with the Chromium in `~/.cache/ms-playwright/`.
- Stop only containers and processes you started.

**1. Inventory first.** List every page, button, link, tab, filter, input, chart, card, table and number in
`web/src/`, every API route, every agent tool, every CLI command and every database table. That list is the
checklist; nothing leaves it untested or unmarked.

**2. UI.** Exercise every item at 1440px and 390px width, in each theme. For each page also check loading,
empty, error (API stopped) and slow states, browser console errors, failed requests, back/forward, reload,
direct links, keyboard use and contrast. Screenshot every page and every failure.

**3. Numbers.** For every number on screen, trace it: screen, then API response, then database query.
Record any mismatch, wrong label, wrong unit, stale date or value with no source.

**4. Copilot.** Click every suggestion and ask at least 50 questions: normal, comparisons, follow-ups,
unknown SKU or store, out of scope, requests to write data, and prompt injection. Check each answer against
a query you write yourself. A fluent but wrong answer is the worst failure.

**5. API.** Call every route with valid input, bad input, no key, wrong role and a repeated idempotency key.

**6. Data.** DuckDB: row counts, nulls, duplicates, date gaps, forecasts against the data end date, champion
registry. Postgres: migrations, row-level security across two tenants, decision ledger, audit chain, approver
cannot be proposer. Redis: cache, memory, rate limit, behaviour when it is down. MinIO: artifacts, and a
backup followed by a restore. Check each UI action changes the rows it should and nothing else.

**7. Models and checks.** Run `make check`, the service tests, the web build, train, backtest and the eval
gate. Compare the figures with those in README and docs.

**Report** (`AUDIT.md`):
- A summary first: can a stranger use this end to end, and what breaks?
- One row per checklist item: PASS, FAIL or NOT TESTED, with evidence (command, query or screenshot path).
- Failures ranked S1 (wrong or unsafe), S2 (does not work as claimed), S3 (polish), with steps to reproduce.
- Never mark PASS for something you only read in code.
