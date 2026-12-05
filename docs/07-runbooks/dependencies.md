# Dependency lock

The project uses uv to resolve runtime and optional development dependencies into one cross-platform lock.
Install uv 0.13.10, then run `make lock` using Python 3.12 when changing dependencies.
Commit `uv.lock` with `pyproject.toml`; CI checks freshness with `uv lock --check`.
Run `uv sync --frozen --extra dev --extra mcp --extra llm` to install the locked development environment.
The image installs the locked runtime with the llm, mcp and prod extras (Postgres, Redis, S3,
Parquet).
