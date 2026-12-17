# API contracts

OpenAPI is served at `/docs` and `/openapi.json`, except when `KAIROS_ENV=prod` (the committed snapshot is
`openapi.json` beside this file). Request bodies are strict: an unknown field returns `422`. A connector location
must be an `s3://` URL, or for CSV a relative path without `..`. All `/v1/*` routes need
`X-API-Key`, `Authorization: KairosKey <key>` or an OIDC bearer token (including a Neon Auth account token, ADR-0041); the credential decides the tenant (ADR-0029) and every
answer is limited to that tenant's data. Every response carries `x-trace-id` (send your own to
correlate: 1-64 of `A-Z a-z 0-9 _ -`, otherwise it is replaced).

## Idempotency

Mutation endpoints accept
`Idempotency-Key` (1-255 characters), scoped to the tenant and principal.

| Case | Result |
|---|---|
| Same key, same request, first one succeeded | Stored status and body, with `Idempotency-Replayed: true` (24 h) |
| Same key, different method, path or body | 422 |
| Same key while the first is running | 409 `request in progress` |
| First one was refused (4xx, ledger conflict, not ready) | Key released; the retry runs |
| First one crashed unexpectedly | Key stays reserved for 300 s, then the retry runs |
| Key store unavailable | 503; nothing is executed |

Without the header the route behaves as before.

## Limits and browsers

Ordinary request bodies are capped at 64 KiB (413) and headers at 16 KiB (431). CSV upload allows up to `KAIROS_MAX_UPLOAD_BYTES` (10 MiB by default). `kairos serve` also caps headers
in the server; another ASGI server needs its own limit. Browser access is limited to
`KAIROS_CORS_ORIGINS`, methods GET, POST and PUT, headers `Authorization`, `Content-Type`,
`Idempotency-Key`, `X-API-Key`, `X-Trace-Id`, without cookies.

| Method | Path | Purpose | Notes |
|---|---|---|---|
| GET | `/healthz` | Liveness | No auth, no dependencies |
| GET | `/readyz` | Readiness: the champion and its manifest are reachable | 503 until then; `llm` (breaker state, spend) is informational |
| GET | `/metrics` | Prometheus exposition | Scrape-only; restrict at ingress |
| GET | `/v1/model` | Model card: spec, metrics, gates, data fingerprint, feature importance | |
| GET | `/v1/forecast/{store}/{sku}?horizon_days=1..28` | Daily forecast + interval + run_id | 404 unknown series |
| GET | `/v1/forecast/{store}/{sku}/explain?horizon_days` | Baseline + % effect per driver (TreeSHAP) | 503 if champion has no usable GBM |
| POST | `/v1/inventory/policy` | Reorder decision + service-level curve; omit `service_level` to use the ABC/XYZ class target | 422 on invalid ids / CSL |
| GET | `/v1/forecasts/{store}?sku_id&horizon_days` | Daily published forecasts in one response. Repeat `sku_id` for up to 24 products. SKUs without forecasts are omitted. | 422 invalid query |
| GET | `/v1/inventory/worklist/{store}?service_level&top_k&budget&offset&view&category` | SKUs ranked by stockout risk. The API applies filters before taking a page and returns store-wide totals independently. `budget` funds the highest-value orders. | 404 unknown store |
| GET | `/v1/inventory/status/{store}/{sku}?include_cover` | Latest on-hand and on-order quantities with the snapshot date. Includes days of cover on request when a policy is available. | 404 no inventory |
| POST | `/v1/whatif/promo` | Promotion scenario | |
| POST | `/v1/inventory/stress-test` | Monte-Carlo policy stress test: as-is vs supplier delay / demand shock | Seeded, repeatable (ADR-0019) |
| GET | `/v1/inventory/network/{sku}?service_level&dc_to_store_days` | Store-direct vs DC pooled safety stock, verdict | 404 if < 2 stores (ADR-0020) |
| GET | `/v1/model/health?top_k` | Drift (PSI vs noise floor), level shift, retrain advice | ADR-0022 |
| POST | `/v1/decisions/proposals` | Freeze a policy recommendation as a PO proposal | 201; 409 if no order is recommended |
| GET | `/v1/decisions/proposals?store_id&sku_id&status&limit` | List proposals with hindsight scores | |
| GET | `/v1/decisions/proposals/{id}` | One proposal + its audit events | 404 unknown |
| POST | `/v1/decisions/proposals/{id}/approve` | Approve, optionally override `qty` (needs `reason`) (**approver key**) | 403 non-approver; 404 unknown id; 409 own proposal / already decided |
| POST | `/v1/decisions/proposals/{id}/reject` | Reject with reason (**approver key**) | as above |
| POST | `/v1/decisions/proposals/{id}/outcome` | Record realised demand → lessons | 404 unknown id; 409 unless approved, once only |
| GET | `/v1/decisions/lessons?store_id&sku_id` | Evidence-backed override lessons + value-add | ADR-0021 |
| GET | `/v1/decisions/audit/verify` | Recompute the SHA-256 hash chain | `ok:false` + `broken_at_seq` on tampering |
| GET | `/v1/anomalies?store_id&sku_id&limit&threshold` | Scored anomalies with explanations | |
| GET | `/v1/sales/{store}/{sku}?days` | Recent daily sales (units, price, promo, stockout flag) for one series; the web UI draws it behind the forecast | 404 unknown series; `days` 7–730, default 90 |
| GET | `/v1/catalog` | Store and SKU master data with each SKU's supplier terms (lead time, MOQ, on-time rate) | Read-only |
| POST | `/v1/agent/chat` | Copilot turn | Rate-limit weight 5 |
| POST | `/v1/agent/chat/stream` | SSE: `node` events then `result` (or `error`) | Same concurrency limit as chat (429); `X-Accel-Buffering: no` for nginx |
| POST | `/v1/admin/train` | Start training in background (**admin key**) | 202; 403 planner key; 409 if already running |
| POST | `/v1/admin/rollback` | Previous champion + re-serve its forecasts (**admin key**) | 403 planner key; 409 no history / training running |

## Examples

```bash
curl -s -H 'X-API-Key: dev-key' 'localhost:8000/v1/forecast/S01/SKU002?horizon_days=7'
```
```json
{"store_id":"S01","sku_id":"SKU002","horizon_days":7,"total_units":279.3,
 "total_bounds_method":"sum_of_daily_endpoints","total_lo":118.4,"total_hi":440.1,"interval":"80%","model":"lightgbm",
 "run_id":"20261018T045047200368Z","daily":[{"date":"2026-10-01","yhat":38.57,"lo":15.59,"hi":61.55}, "..."]}
```

```bash
curl -s -H 'X-API-Key: dev-key' -H 'content-type: application/json' \
  -d '{"message":"Should we reorder SKU002 at S01?","session_id":"planner-7"}' \
  localhost:8000/v1/agent/chat
```
```json
{"answer":"For S01/SKU002 at 0.95 service level: reorder point 431.94, safety stock 152.68, inventory position 371.0 → order 520.0 units. Stockout probability 0.16.",
 "status":"ok","tier":"strong",
 "tool_calls":[{"name":"inventory_policy","input":{"store_id":"S01","sku_id":"SKU002"},"is_error":false,"latency_ms":9.8}],
 "citations":[],"grounding":{"score":1.0,"checked":4,"ungrounded":[],"passed":true},
 "usage":{"input_tokens":1543,"output_tokens":34,"cache_read_tokens":0,"cache_write_tokens":0},
 "cost_usd":0.0,"latency_ms":"…","trace_id":"…","data_version":"20261018T045047200368Z"}
```

`status` ∈ `ok | blocked | cached | degraded | budget_exhausted`. Clients
should show a subtle badge for `degraded` and `cached`.

## Error model

| Code | When |
|---|---|
| 400 | Malformed `Content-Length` |
| 401 | Missing/invalid credentials |
| 403 | Scope missing, or the credential's tenant id is invalid |
| 404 | Unknown store/SKU/proposal |
| 409 | Training already running; ledger conflict; idempotent request in progress |
| 413 | Body too large |
| 422 | Validation (pydantic) – body lists every bad field; idempotency key reused for another request |
| 429 | Rate limit (key or tenant) or chat concurrency limit – `Retry-After` header |
| 431 | Headers too large |
| 503 | No champion yet; worker pool full (`Retry-After`); idempotency store down; tenant limit reached |
| 504 | Chat deadline exceeded |
| 500 | Unhandled – body has `trace_id`; never a stack trace |

## Versioning

Additive changes (new fields, new endpoints) ship in `/v1`. Removing or
renaming a field, or changing meaning (e.g. interval width default) is a new
`/v2`; `/v1` stays for one deprecation cycle with a `Sunset` header.

### Planning and data additions

- `GET /v1/session` returns the authenticated principal's tenant, scopes and configured account links.
- `GET /v1/sales/totals` supports unit or revenue totals with category, store, SKU, month or year grouping.
  Relative months are based on the latest loaded sales date. Inventory quantities come from the latest
  inventory snapshot.
- `GET` and `PUT /v1/inventory/settings/{store}/{sku}` read and replace series settings. Writes need
  `plan`. Null means inherit. A dated expiring quantity is excluded from available stock if it
  expires within the supplier lead time.
- `GET /v1/inventory/cost-comparison/{store}/{sku}` estimates holding cost, lost margin and ordering cost
  on matched simulated scenarios for the current policy and a simple historical-rate reorder rule.
  Values are denominated in the dataset's configured currency.
- `POST /v1/decisions/proposals/{id}/ordered` and `/received` record manual fulfillment events with
  `plan` scope. Approval requires a separate approver. Proposal and outcome routes also require `plan`.
- `POST /v1/admin/ingest/csv` accepts JSON `{"files":[{"name":"sales.csv","text":"…"}]}` from an
  administrator and returns per-file load and quarantine results alongside the tenant data-quality report.
- The percentage in a forecast payload is nominal daily interval coverage. The compatibility
  fields `total_lo` and `total_hi` are summed daily endpoints. There is no calibrated interval for
  the full-horizon total in this payload.
- Promotion estimates use the same historical regression and 95% confidence interval in the API, UI
  and copilot. Sparse or unidentifiable histories return an unavailable estimate.
