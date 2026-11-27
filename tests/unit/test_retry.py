import pytest

from kairos.agent.sql_guard import UnsafeSQL
from kairos.infra.retry import retry


def test_retry_success_and_jitter(monkeypatch):
    sleeps = []
    monkeypatch.setattr('kairos.infra.retry.time.sleep', sleeps.append)
    monkeypatch.setattr('kairos.infra.retry.random.uniform', lambda low, high: high / 2)
    calls = []
    def operation():
        calls.append(1)
        if len(calls) == 1:
            raise ConnectionError('temporary')
        return 42
    assert retry(operation, transient=(ConnectionError,), attempts=3, base_delay=0.2) == 42
    assert len(calls) == 2
    assert sleeps == [0.1]


@pytest.mark.parametrize(('error', 'expected'), [(ConnectionError('temporary'), 3),
                                               (UnsafeSQL('unsafe'), 1), (ValueError('bad'), 1)])
def test_retry_gives_up_and_never_retries_nontransient(monkeypatch, error, expected):
    monkeypatch.setattr('kairos.infra.retry.time.sleep', lambda _: None)
    calls = []
    def operation():
        calls.append(1)
        raise error
    with pytest.raises(type(error)):
        retry(operation, transient=(ConnectionError,), attempts=3)
    assert len(calls) == expected


def test_warehouse_retries_serialization_only_for_reads(monkeypatch):
    from contextlib import contextmanager

    import duckdb

    from kairos.data.warehouse import Warehouse

    warehouse = Warehouse()
    original = warehouse.cursor
    calls = []

    @contextmanager
    def cursor():
        calls.append(1)
        if len(calls) == 1:
            raise duckdb.SerializationException('transient')
        with original() as connection:
            yield connection

    monkeypatch.setattr(warehouse, 'cursor', cursor)
    monkeypatch.setattr('kairos.infra.retry.time.sleep', lambda _: None)
    assert warehouse.query('SELECT 42 AS n').iloc[0, 0] == 42
    assert len(calls) == 2
    calls.clear()
    with pytest.raises(duckdb.SerializationException):
        warehouse.query('CREATE TABLE example (n INTEGER)')
    assert len(calls) == 1
    warehouse.close()
