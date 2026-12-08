---
name: Kairos
description: A light operations console for store planners. White rounded cards on a flat grey canvas, one blue accent, every figure read from the API.
references:
  main: design/references/dashboard/uventra-inventory-dashboard.webp
  chat-empty: design/references/copilot-chat/sayhalo-empty-chat-start.webp
  chat-answer: design/references/copilot-chat/dark-ai-side-panel.webp
colors:
  canvas: "#f6f6f6"
  card: "#ffffff"
  card-2: "#f8f8f8"
  line: "#ececec"
  line-2: "#dedede"
  chip: "#f5f7fb"
  text: "#0b0c0d"
  text-2: "#45494c"
  text-3: "#8a8e93"
  blue: "#2f95dc"
  blue-deep: "#1a73bf"
  blue-soft: "#e5f2fc"
  violet: "#8b5cf0"
  cyan: "#26b0d4"
  amber: "#efb21a"
  green: "#13a83a"
  red: "#d93036"
  hatch: "#e6e6e6"
  chat-ink: "#2b2c30"
typography:
  family: "Figtree Variable, ui-sans-serif, system-ui, sans-serif"
  page-title: { fontSize: "28px", fontWeight: 500 }
  kpi-value: { fontSize: "28px", fontWeight: 500, fontFeature: "'tnum' 1" }
  gauge-value: { fontSize: "38px", fontWeight: 600, fontFeature: "'tnum' 1" }
  card-title: { fontSize: "18px", fontWeight: 500 }
  row-title: { fontSize: "14.5px", fontWeight: 500 }
  body: { fontSize: "14px", fontWeight: 400 }
  caption: { fontSize: "12px", fontWeight: 400 }
rounded:
  card: "26px"
  row: "16px"
  control: "999px"
---

# Kairos design

The source of truth for values is `web/src/theme.css` (shared tokens, light and dark) and `web/src/chat/chat.css`
(chat-only surfaces). This file explains the decisions; if a value here and in the CSS disagree, the CSS wins and this
file is stale. Code layout is in `web/README.md`.

## Direction

The owner chose the UVentra inventory dashboard (`design/references/dashboard/uventra-inventory-dashboard.webp`) as
the main look on 2026-12-07, and asked for a close copy of it. The orange OrbitFlow dashboard was considered and
rejected. The chat follows two further references: the SayHalo empty start screen for the first view and the dark
side panel for the answer view, both redrawn in Kairos colours. The brand is Kairos's own (blue disc "K" mark in
`web/src/shell/Logo.tsx`); no reference names, logos, people or photos are reused. This replaces the earlier
carbon-copy requisition-pad design.

The second rule, set by the same request: it must not read as an AI-generated site. A design audit on 2026-12-07
removed the usual tells. Keep them out:

- No fake personalisation. Nobody is signed in (the proxy holds the API key), so nothing greets a person. The page
  title is the store being planned for; the top-bar chip says "Planning for Store S01".
- No invented numbers. A card whose endpoint fails shows an empty state. No trend arrows until the API has history.
- No decoration that means nothing: no gradient blobs, sparkles, emoji, "AI" eyebrow chips or badge clusters. Colour
  marks state (red risk, green covered, amber anomaly, blue info), not mood.
- Copy is short and operational ("7 of 12 SKUs at S01 need an order today"), never marketing.
- Kept on purpose because the reference has them: the gradient icon discs on KPI cards and the dark icon tiles on
  the chat suggestion cards.

## Layout

- **Shell** (`web/src/shell/`): top bar in a white pill (logo, tab strip where the active tab is a notched white tab
  that merges into the page, settings, alerts bell with a red dot when any SKU is above 50% stockout risk, store
  chip). Slim left rail: light/dark toggle, page icons with the active one as a filled blue square, help and sign-out
  (disabled: sign-in lives in the proxy). Hash routes `#/`, `#/forecasts`, `#/inventory`, `#/decisions`,
  `#/sku/{store}/{sku}` and `#/copilot`. Every card and row links to the page with its detail (`web/src/pages/`):
  same cards, stat tiles, pills and segmented controls, no new colours.
- **Overview** (`web/src/dashboard/`): store heading and worklist sentence, three KPI cards, the demand chart, the
  coverage gauge, then Recent Activities, Alerts & Notifications and Top Reorder Recommendations.
- **Copilot** (`web/src/chat/`): a large rounded panel with a faint wash. Empty state: logo, two-line heading, one
  sentence, three suggestion cards, composer (dark settings button, white pill input, blue Send). Answer view:
  centred timestamp, user question in a grey bubble, answer as plain text, Copy and Try again, "N sources found"
  (each source expands to the data re-read from its REST endpoint), and a Details disclosure with grounding, tokens,
  cost, latency and trace id.
- Below 1024px the rail hides, the tabs scroll and cards stack; the chat composer stays in the first viewport.

## Signature details

- **Demand chart:** each day is a column of thin vertical hairlines up to the forecast with one coloured cap (blue
  weekday, violet weekend). The hovered or keyboard-focused day fills blue and shows a tooltip with units and the 80%
  band. A screen-reader table carries the numbers.
- **Coverage gauge:** a half ring of thin radial ticks, blue up to the model's empirical coverage, fading after it.
- **Rows:** alert rows sit on a soft wash of their state colour; activity and reorder rows on `card-2`.

## Type and numbers

Figtree everywhere. It is geometric like the reference, and its zero is narrower than its O, so "SKU011" and "S01"
read correctly (DM Sans and Urbanist both draw 0 and O alike and were dropped for that). Numbers use tabular figures,
thousands separators and full units ("6.1 days cover", not "6.1d"); a number and its unit never wrap apart.

## States, motion, access

Loading shows skeletons in the card's shape; errors are one calm sentence inside the card or answer. Motion is under
200ms with `cubic-bezier(0.2, 0, 0, 1)` and is switched off under `prefers-reduced-motion`. Every icon button has a
label, focus shows a blue ring, the chat's working line is an `aria-live` region, Enter sends and Shift+Enter adds a
line. Dark mode uses the same structure with cards one step above the canvas; both pages support it.
