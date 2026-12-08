# Kairos web

React + Vite + TypeScript + Tailwind v4. One app shell (top bar with tabs, icon rail, store picker, light/dark toggle)
and two pages on a hash router (`src/shell/router.ts`, no router dependency):

- `#/` **Overview** (`src/dashboard/`): KPIs from the reorder worklist, a hatched demand-forecast chart (one bar per day
  at the forecast, weekend caps marked, the 80% band in the tooltip; any worklist SKU), forecast-coverage gauge from the champion model card, recent activity (model promotion,
  demand spikes, data snapshot, decision proposals), alerts (stockout risk, covered SKUs, unexplained spikes, drift) and
  the top reorder recommendations. Every figure is read from the read-only `/v1` GETs; a card whose endpoint fails
  shows an empty state, never placeholder numbers.
- `#/copilot` **Copilot** (`src/chat/`): the grounded chat. It renders inside the shell and has no brand bar or avatar
  of its own; the only logo is `src/shell/Logo.tsx`.

Look: the UVentra inventory dashboard reference (`design/references/dashboard/`), tokens in `src/theme.css`
(shared by both pages, light and dark; chat-only surfaces in `src/chat/chat.css` have dark values too). The chat's empty
state follows the SayHalo reference and its answer view the dark side-panel reference (`design/references/copilot-chat/`),
both in Kairos colours. Type is Figtree: its zero is narrower than O, so SKU and store codes read correctly. Nobody is signed in (the proxy holds the key), so the UI greets no one: the top bar shows
the store being planned for. The store defaults to S01 and is remembered in `localStorage`.

## Run

```bash
# 1. API (from the repo root)
.venv/bin/kairos serve            # or: .venv/bin/uvicorn kairos.api.main:app --port 8000

# 2. Web
cd web
npm install
npm run dev                       # http://localhost:5188
```

The dev proxy forwards `/v1` to the API and adds the `X-API-Key` header, so the browser never holds a key.

| Env var | Default | Use |
|---|---|---|
| `KAIROS_API_URL` | `http://localhost:8000` | Where the API runs |
| `KAIROS_WEB_API_KEY` | `dev-key` | Key the proxy sends (must be in `KAIROS_API_KEYS`) |

`npm run build` type-checks and writes `dist/`. Do not put a key in the client bundle.

## Deploy

`web/Dockerfile` builds the app and serves `dist/` with nginx (`nginx.conf.template`), which proxies `/v1` to
`KAIROS_API_URL` and adds `X-API-Key: $KAIROS_WEB_API_KEY` server-side, with response buffering off so the copilot's
server-sent events stream through. `make up` runs it as the `web` service on :8080 (`KAIROS_WEB_PORT` to move it).
