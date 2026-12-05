# Data dictionary

All data is synthetic unless ingested. In Postgres, tenant-scoped tables also carry `tenant_id`
(row-level security). `v_sales` is a view of `fact_sales`. "Owner" is the component that writes the table.

## dim_store

Owner: planning. Source: `kairos seed` or ingest.

| Column | Type | Unit | Meaning | PII |
|---|---|---|---|---|
| store_id | text | - | key, `S01` | no |
| region | text | - | sales region | no |
| size_factor | double | ratio | relative store size (generator scale) | no |

## dim_sku

Owner: planning. Source: `kairos seed` or ingest.

| Column | Type | Unit | Meaning | PII |
|---|---|---|---|---|
| sku_id | text | - | key, `SKU001` | no |
| category | text | - | product category | no |
| supplier_id | text | - | supplier of the SKU | no |
| base_price | double | currency | list price per unit | no |
| unit_cost | double | currency | purchase cost per unit | no |
| holding_cost_rate_annual | double | fraction/year | holding cost as a share of unit cost | no |
| base_demand | double | units/day | generator label; never used as a feature | no |
| is_intermittent | boolean | - | generator label; never used | no |

## dim_supplier

Owner: planning. Source: `kairos seed` or ingest.

| Column | Type | Unit | Meaning | PII |
|---|---|---|---|---|
| supplier_id | text | - | key | no |
| name | text | - | company name | no |
| lead_time_mean_days | double | days | master-data lead time | no |
| lead_time_std_days | double | days | master-data spread | no |
| moq_units | bigint | units | minimum order quantity | no |
| on_time_rate | double | fraction | share of orders on time | no |

## fact_sales

Owner: planning. Source: `kairos seed` or ingest.

| Column | Type | Unit | Meaning | PII |
|---|---|---|---|---|
| date | date | day | sales day | no |
| store_id | text | - | store | no |
| sku_id | text | - | SKU | no |
| units_sold | bigint | units | units sold | no |
| price | double | currency | selling price | no |
| on_promo | boolean | - | on promotion | no |
| stockout | boolean | - | sold out: demand is censored | no |

## fact_inventory

Owner: planning. Source: `kairos seed` or ingest.

| Column | Type | Unit | Meaning | PII |
|---|---|---|---|---|
| store_id | text | - | store | no |
| sku_id | text | - | SKU | no |
| as_of | date | day | snapshot day | no |
| on_hand_units | bigint | units | stock on hand | no |
| on_order_units | bigint | units | stock on order | no |

## fact_receipts

Owner: procurement. Source: `kairos seed` or ingest.

| Column | Type | Unit | Meaning | PII |
|---|---|---|---|---|
| po_id | text | - | purchase order, key | no |
| supplier_id | text | - | supplier | no |
| po_date | date | day | order placed | no |
| receipt_date | date | day | goods received | no |

## fact_forecast

Owner: forecasting. Source: `pipeline._publish` only.

| Column | Type | Unit | Meaning | PII |
|---|---|---|---|---|
| date | date | day | forecast day | no |
| store_id | text | - | store | no |
| sku_id | text | - | SKU | no |
| yhat | double | units | point forecast | no |
| lo | double | units | 80% interval low | no |
| hi | double | units | 80% interval high | no |
| model | text | - | model that produced it | no |
| run_id | text | - | training run | no |

## fact_forecast_hierarchy

Owner: forecasting. Source: `pipeline._publish` only.

| Column | Type | Unit | Meaning | PII |
|---|---|---|---|---|
| date | date | day | forecast day | no |
| node | text | - | `total`, `store:S01` or `S01\|SKU001` | no |
| yhat | double | units | reconciled forecast | no |
| run_id | text | - | training run | no |

## fact_forecast_history

Owner: forecasting. Source: copied before each publish.

| Column | Type | Unit | Meaning | PII |
|---|---|---|---|---|
| date, store_id, sku_id, yhat, lo, hi, model, run_id | as `fact_forecast` | - | previously served rows | no |
| made_at | double / timestamptz | seconds | when it was replaced | no |

## forecast_accuracy

Owner: forecasting. Source: `kairos accuracy-refresh`.

| Column | Type | Unit | Meaning | PII |
|---|---|---|---|---|
| run_id, store_id, sku_id | text | - | series and run | no |
| actual | double | units | realised sales | no |
| abs_error | double | units | sum of absolute error | no |
| bias | double | units | mean actual minus forecast | no |
| coverage | double | fraction | share inside the interval | no |
| observations | integer | days | days scored | no |
| wape | double | fraction | abs_error / actual | no |

## ingest_runs

Owner: ingestion. Source: ingest pipeline.

| Column | Type | Unit | Meaning | PII |
|---|---|---|---|---|
| run_id | text | - | key | no |
| connector, source, table_name, file_hash | text | - | what was loaded | no |
| status | text | - | succeeded, rejected or superseded | no |
| rows_read, rows_loaded, rows_quarantined | bigint | rows | counts | no |
| started_at, finished_at | double | unix seconds | timing | no |
| error | text | - | why a load was blocked | no |

## quarantine

Owner: ingestion. Source: ingest pipeline.

| Column | Type | Unit | Meaning | PII |
|---|---|---|---|---|
| run_id, table_name, source_file | text | - | origin | no |
| row_number | bigint | - | row in the file | no |
| reasons | json text | - | reason codes | no |
| payload | json text | - | original row | possible: raw source values |
| created_at | double | unix seconds | when | no |

## proposals

Owner: decisions. Source: `/v1/decisions/*` only.

| Column | Type | Unit | Meaning | PII |
|---|---|---|---|---|
| id | text | - | key | no |
| created_at, decided_at, outcome_at | double | unix seconds | timeline | no |
| store_id, sku_id, run_id | text | - | what was decided | no |
| proposed_by, decided_by | text | - | actor identity | yes: user identity |
| recommended_qty, final_qty, actual_demand | double | units | quantities | no |
| snapshot | json text | - | policy at proposal time | no |
| status | text | - | state | no |
| reason | text | - | approver's free text | possible |

## audit

Owner: decisions. Source: ledger, append-only.

| Column | Type | Unit | Meaning | PII |
|---|---|---|---|---|
| seq | integer | - | order | no |
| ts | double | unix seconds | when | no |
| proposal_id, action | text | - | event | no |
| actor | text | - | who | yes: user identity |
| data | json text | - | event body | possible |
| prev_hash, hash | text | - | hash chain | no |

## turns

Owner: copilot. Source: chat.

| Column | Type | Unit | Meaning | PII |
|---|---|---|---|---|
| session_id | text | - | conversation | no |
| ts | double | unix seconds | when | no |
| question, answer | text | - | chat text (redacted for PII) | possible |

## prefs

Owner: copilot. Source: chat.

| Column | Type | Unit | Meaning | PII |
|---|---|---|---|---|
| session_id, key | text | - | preference key | no |
| value | text | - | stated preference | no |

## api_keys

Owner: platform. Source: `kairos keys`.

| Column | Type | Unit | Meaning | PII |
|---|---|---|---|---|
| id, prefix | text | - | key identity | no |
| hash | text | - | hash of the secret | no |
| scopes, tenant_id | text | - | rights | no |
| created_at, expires_at, revoked_at, last_used_at | text | ISO time | lifecycle | no |

## tenants

Owner: platform. Source: tenant registration.

| Column | Type | Unit | Meaning | PII |
|---|---|---|---|---|
| id, name | text | - | tenant | no |
| created_at | double | unix seconds | when | no |

## idempotency_keys

Owner: platform. Source: mutating routes.

| Column | Type | Unit | Meaning | PII |
|---|---|---|---|---|
| tenant_id, key_hash | text | - | key | no |
| fingerprint, token | text | - | request identity | no |
| status_code, body | integer, text | - | stored reply | possible |
| expires_at | double | unix seconds | expiry | no |

## rag_chunks

Owner: copilot. Source: `kairos index-docs`.

| Column | Type | Unit | Meaning | PII |
|---|---|---|---|---|
| tenant_id, doc, chunk_id, section | text | - | location | no |
| text | text | - | policy text | no |
| embedding | vector(1024) | - | retrieval vector | no |
| tsv | tsvector | - | keyword index | no |
| untrusted | boolean | - | not from the bundled corpus | no |
