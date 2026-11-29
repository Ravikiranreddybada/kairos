---
id: E-08
title: API versioning and deprecation policy
priority: P2
phase: 2
source: MD §8 (extra)
status: TODO
depends_on: [P1-10]
adr: none
files:
  - src/kairos/api/main.py
  - NEW src/kairos/api/versioning.py
  - NEW docs/03-system-design/api-versioning.md
---

# E-08 - API versioning and deprecation policy

> Priority P2 · Phase 2 · Source: MD §8 (extra)  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
Routes are `/v1/...` but there is no way to run v1 and v2 or to warn clients.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- All routes are declared on one `app` with `/v1` in each path (`api/main.py:120-290`).

## Goal
Routes live on `APIRouter(prefix='/v1')` so `/v2` can be mounted beside it. A `deprecated(...)` helper adds `Deprecation`, `Sunset` and `Link` headers. Policy doc: how long a version lives, how changes are announced.

## Build steps
1. Move routes to a router (no path changes).
2. Add the `deprecated(...)` helper.
3. Write `docs/03-system-design/api-versioning.md` (NEW).

## Constraints
- Do not change any existing path.

## Done when
- Routes sit on a `/v1` router; deprecation helper and policy doc exist.

## Deferred (not required to finish this task)
- OpenAPI snapshot and header tests.

## Notes
_Decisions taken, files touched, anything NOT RUN._
