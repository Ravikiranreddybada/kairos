# Contributing to Kairos

Use Python 3.12, uv, Make and Node 24. Follow the [quick start](README.md#quick-start)
with a temporary `KAIROS_DATA_DIR`. Run `make check` before opening a pull request.
For browser changes, run `npm ci`, `npx playwright install chromium firefox webkit`
and `npm test` from `web/` with a seeded and trained data directory.

Keep secrets out of commits. Use synthetic data and FakeLLM for local tests.
Postgres, Redis and MinIO checks use the optional Compose test services.
See [repository invariants](AGENTS.md) and the [development docs](docs/README.md).
