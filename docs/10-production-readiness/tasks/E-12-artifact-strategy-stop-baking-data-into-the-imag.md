---
id: E-12
title: Artifact strategy: stop baking data into the image
priority: P1
phase: 1
source: MD §7 (extra)
status: DONE
depends_on: [P0-02, P0-08]
adr: none
files:
  - Dockerfile
  - render.yaml
  - .github/workflows/ci.yml
---

# E-12 - Artifact strategy: stop baking data into the image

> Priority P1 · Phase 1 · Source: MD §7 (extra)  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
The Dockerfile seeds data and trains at image build. Every deploy ships synthetic data and a fresh model.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `Dockerfile:19-21` `ARG BAKE_DATA=1` then `kairos seed && kairos train`. Render demo relies on it (`render.yaml` comment).
- `docker-compose.yml` uses a named volume and `BAKE_DATA: "0"`.

## Goal
Production images build with `BAKE_DATA=0` by default. The demo image is a separate build target (`--target demo`) that bakes data. Models are loaded from the artifact store (P0-02) at start. Readiness stays false until a champion is reachable.

## Build steps
1. Add a `demo` stage to the `Dockerfile`; make `runtime` not bake.
2. Point `render.yaml` at the `demo` target.
3. CI `publish` job builds the runtime target.

## Constraints
- Do not break the Render free-tier demo.

## Done when
- `Dockerfile` has a `runtime` target that bakes no data and a `demo` target that does.
- `render.yaml` points at `demo`; the CI publish job builds `runtime`.

## Deferred (not required to finish this task)
- Test that parses the Dockerfile.
- Deploying the new targets to a real host.

## Notes
Built 2026-11-29.
- Dockerfile stages `runtime` (no data, default) and `demo`; `ARG BUILD_TARGET` selects the default stage because Render has no target field (QUESTIONS.md). `BAKE_DATA` removed. `--extra prod`, migrations in the image.
- compose and CI use `target: runtime`; render.yaml sets `BUILD_TARGET=demo`.
- Local `docker build` of both targets passed; the demo build seeded and promoted a champion.
- NOT RUN: CI publish, Render deploy.
