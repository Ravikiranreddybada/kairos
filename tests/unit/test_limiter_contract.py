from kairos.api.security import Limiter, TokenBucket


def test_memory_limiter_cost_refill_and_retry_after(monkeypatch):
    now = [100.0]
    monkeypatch.setattr("kairos.api.security.time.monotonic", lambda: now[0])
    limiter = TokenBucket(60)
    assert isinstance(limiter, Limiter)
    assert limiter.allow("key-a", cost=40) == (True, 0.0)
    allowed, retry = limiter.allow("key-a", cost=30)
    assert allowed is False
    assert retry == 10.0
    now[0] += 10
    assert limiter.allow("key-a", cost=30) == (True, 0.0)
    assert limiter.allow("key-b", cost=60) == (True, 0.0)
