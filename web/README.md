# Kairos web

React + Vite + TypeScript + Tailwind v4. The landing page is at `/`; the read-only demo starts at `/#/`. One app shell (top bar with tabs, icon rail, store picker, light/dark toggle)
and these pages on a hash router (`src/shell/router.ts`, no router dependency). Every tab, rail icon, KPI tile, card
row and chart opens the page with the detail behind it:

- `#/` **Overview** (`src/dashboard/`): KPIs from the reorder worklist, a hatched demand-forecast chart (one bar per day
  at the forecast, weekend caps marked, the 80% band in the tooltip; any worklist SKU), forecast-coverage gauge from the champion model card, recent activity (model promotion,
  demand spikes, data snapshot, decision proposals), alerts (stockout risk, covered SKUs, unexplained spikes, drift) and
  the top reorder recommendations. Every figure is read from the read-only `/v1` GETs; a card whose endpoint fails
  shows an empty state, never placeholder numbers.
- `#/forecasts` **Forecasts** (`src/pages/ForecastsPage.tsx`): backtest metrics, a 28-day forecast tile per SKU,
  drift watch, release gates and feature importance. `?focus=drift|gates` scrolls to that card.
- `#/inventory?view=all|order|risk|healthy` **Inventory** (`src/pages/InventoryPage.tsx`): the full sortable worklist,
  filtered by status and category before pagination, at saved policy targets or one trial service level.
- `#/decisions` **Decisions** (`src/pages/DecisionsPage.tsx`): proposals by status, audit-chain check, lessons, override scores, approval, rejection, CSV export, receipt tracking and outcomes.
- `#/sku/{store}/{sku}` **SKU detail** (`src/pages/SkuPage.tsx`): sales history (`/v1/sales`) with the forecast fan,
  forecast drivers, service-level trade-off, a supply-risk simulator and promotion what-if (sliders call the API),
  the SKU across stores, anomalies, its decisions, and "Propose this order" (planner write; approval stays with a
  different key).
- `#/copilot?q=...` **Copilot** (`src/chat/`): the grounded chat; `q` starts a new conversation with that question. It renders inside the shell and has no brand bar or avatar
  of its own; the only logo is `src/shell/Logo.tsx`.

Look: the UVentra inventory dashboard reference (`design/references/dashboard/`), tokens in `src/theme.css`
(shared by every page, light and dark; chat-only surfaces in `src/chat/chat.css` have dark values too). The chat's empty
state follows the SayHalo reference and its answer view the dark side-panel reference (`design/references/copilot-chat/`),
both in Kairos colours. Type is Figtree: its zero is narrower than O, so SKU and store codes read correctly. Guests enter with a server-side read credential. Users create an account, log in, continue with Google or reset a password through Neon Auth (`src/auth.ts`, ADR-0041); that session survives a reload. A planner, approver or administrator API key or a workspace OIDC access token still works, and is held only in memory. The Docker/nginx image has no `/neon-auth` route, so accounts work on Vercel and `npm run dev`/`preview`. For local account sign-in the API also needs `KAIROS_OIDC_ISSUER`, `_AUDIENCE` and `_JWKS_URL` (see `.env.example`). The store defaults to S01 and is remembered in `localStorage`.

## Run

```bash
# 1. API (from the repo root)
.venv/bin/kairos serve            # or: .venv/bin/uvicorn kairos.api.main:app --port 8000

# 2. Web
cd web
npm install
npm run dev                       # http://localhost:5188
```

The dev proxy forwards `/v1` to the API and adds the `X-API-Key` header, and uses a read-only key for the guest. It forwards the private session’s authorization header to FastAPI.

CSV uploads accept store and SKU IDs outside the demo format, such as `NORTH1` and `DRINK-7`.
When typing IDs in offline Copilot, label them as `store: NORTH1` and `SKU: DRINK-7`.

| Env var | Default | Use |
|---|---|---|
| `KAIROS_API_URL` | `http://localhost:8000` | Where the API runs |
| `KAIROS_WEB_API_KEY` | `dev-read-key` | Key the proxy sends (must be in `KAIROS_API_KEYS`) |

`npm run build` type-checks and writes `dist/`. Do not put a key in the client bundle.

## Deploy

`web/Dockerfile` builds the app and serves `dist/` with nginx (`nginx.conf.template`), which proxies `/v1` to
`KAIROS_API_URL` and adds `X-API-Key: $KAIROS_WEB_API_KEY` server-side, with response buffering off so the copilot's
server-sent events stream through. `make up` runs it as the `web` service on :8080 (`KAIROS_WEB_PORT` to move it).

The public proxy (`api/proxy.ts`) is read-only: it forwards GETs and the calculation and chat POSTs,
and answers 403 to anything else.

## Browser checks

From the repository root create or reuse a temporary seeded and trained data directory, then run
`cd web && npx playwright install chromium && KAIROS_DATA_DIR=/path/to/temp-state npm test`.
The suite starts both servers, uses test credentials and writes only to that temporary workspace.
It builds and serves the production bundle through Vite preview. Screenshots and failure traces are saved
in `test-results/`. The test API uses a higher request allowance because all runs share one demo credential.
Set `KAIROS_UI_TEST_RATE_LIMIT=120` to run a selected case with the default API allowance.
The hosted Vercel demo remains read-only.
