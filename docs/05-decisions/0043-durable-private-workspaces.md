# ADR-0043 — Durable private workspaces on hosted Kairos

**Status:** Accepted  
**Date:** 2026-12-21

Private workspaces on Render use the existing Postgres warehouse when a DSN is configured.
Workspace names and registry objects also live in tenant-scoped Postgres tables with forced
row-level security. The serving role cannot bypass those policies. DuckDB remains the
sandbox for Copilot SQL and can rebuild its local snapshot after a restart. Local installations
without a DSN keep their current file-backed workspace, warehouse, and registry.

The packaged demo still uses a separate read-only DuckDB warehouse. Hosting remains on the
existing Render and Neon plans. The API runs training as an in-process job, so after an interrupted
run users can start training again from the persisted import.
