from __future__ import annotations

import duckdb
import pytest

from kairos.agent.sql_guard import UnsafeSQL
from kairos.infra.retry import retry


def test_retry_succeeds_on_second_attempt_with_jittered_backoff():
    calls = 0
    delays: list[float] = []

    def operation() -> str:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise duckdb.IOException("temporary read failure")
        return "ok"

    result = retry(
        operation,
        transient_exceptions=(duckdb.IOException,),
        attempts=3,
        base_delay_s=0.1,
        sleep=delays.append,
        random=lambda: 0.5,
    )

    assert result == "ok"
    assert calls == 2
    assert delays == [0.05]


def test_retry_gives_up_after_configured_attempts():
    calls = 0

    def operation() -> None:
        nonlocal calls
        calls += 1
        raise duckdb.ConnectionException("database restarting")

    with pytest.raises(duckdb.ConnectionException, match="restarting"):
        retry(
            operation,
            transient_exceptions=(duckdb.ConnectionException,),
            attempts=3,
            sleep=lambda _delay: None,
        )

    assert calls == 3


@pytest.mark.parametrize("error", [UnsafeSQL("unsafe"), ValueError("invalid")])
def test_retry_never_retries_non_transient_errors(error):
    calls = 0

    def operation() -> None:
        nonlocal calls
        calls += 1
        raise error

    with pytest.raises(type(error)):
        retry(
            operation,
            transient_exceptions=(duckdb.IOException,),
            attempts=3,
            sleep=lambda _delay: None,
        )

    assert calls == 1
