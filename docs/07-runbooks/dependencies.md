# Dependency locking and reproducible installs

Kairos uses `uv` because one lock covers the base project and every optional extra, resolves against the
same Python 3.12 version used by the container, and supports frozen installs without maintaining parallel
requirements files. The repository pins the `uv` release used by Docker and CI.

## Update dependencies

1. Edit dependency ranges in `pyproject.toml` only as part of an approved dependency change.
2. Run `make lock`. This resolves `uv.lock` with Python 3.12.
3. Run `python3 -m uv lock --check` and `make check`.
4. Commit `pyproject.toml` and `uv.lock` together.

`uv sync --frozen` is the supported install path. It fails instead of changing the lock. CI runs
`uv lock --check` before quality checks, and the Docker build installs the `llm` and `mcp` extras from
the frozen lock. Header-only infrastructure tools and optional model stacks remain opt-in extras.
