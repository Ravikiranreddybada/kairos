from __future__ import annotations

import pytest

from kairos.config import Settings


def test_pg_dsn_defaults_to_none(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("KAIROS_PG_DSN", raising=False)
    assert Settings(_env_file=None).pg_dsn is None


def test_pg_dsn_reads_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KAIROS_PG_DSN", "postgresql+psycopg://u:p@h/db")
    assert Settings(_env_file=None).pg_dsn == "postgresql+psycopg://u:p@h/db"
