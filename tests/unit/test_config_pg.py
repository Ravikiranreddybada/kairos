from kairos.config import Settings


def test_pg_dsn_is_optional_by_default(monkeypatch):
    monkeypatch.delenv("KAIROS_PG_DSN", raising=False)
    assert Settings().pg_dsn is None


def test_pg_dsn_is_read_from_settings_environment(monkeypatch):
    monkeypatch.setenv("KAIROS_PG_DSN", "postgresql+psycopg://user:pass@localhost/kairos_test")
    assert Settings().pg_dsn == "postgresql+psycopg://user:pass@localhost/kairos_test"


def test_service_tests_are_selected_only_when_explicitly_requested():
    import subprocess
    import sys

    base = [sys.executable, "-m", "pytest", "tests/service", "--collect-only", "-v"]
    for expression in ([], ["-m", "not slow"], ["-m", "not service"]):
        result = subprocess.run(base + expression, capture_output=True, text=True, check=False)
        assert result.returncode == 5
        assert "test_baseline_upgrade_downgrade_upgrade" not in result.stdout
    result = subprocess.run([*base, "-m", "service"], capture_output=True, text=True, check=False)
    assert result.returncode == 0
    assert "test_baseline_upgrade_downgrade_upgrade" in result.stdout
