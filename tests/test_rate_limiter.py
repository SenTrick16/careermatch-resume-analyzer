import time

import pytest

from rate_limiter import SlidingWindowRateLimiter


def test_rate_limiter_invalid_config():
    with pytest.raises(ValueError):
        SlidingWindowRateLimiter(max_requests=0)
    with pytest.raises(ValueError):
        SlidingWindowRateLimiter(window_seconds=0)


def test_rate_limiter_enforces_window_and_recovers(monkeypatch):
    now = 1000.0
    monkeypatch.setattr(time, "monotonic", lambda: now)

    limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=10)
    assert limiter.allow("10.0.0.1") == (True, 0)
    assert limiter.allow("10.0.0.1") == (True, 0)

    allowed, retry_after = limiter.allow("10.0.0.1")
    assert allowed is False
    assert retry_after == 10

    # Other clients remain unaffected
    assert limiter.allow("10.0.0.2") == (True, 0)

    now = 1010.1
    assert limiter.allow("10.0.0.1") == (True, 0)


def test_rate_limiter_prunes_stale_keys(monkeypatch):
    now = 100.0
    monkeypatch.setattr(time, "monotonic", lambda: now)

    limiter = SlidingWindowRateLimiter(max_requests=1, window_seconds=5, max_keys=2)
    assert limiter.allow("ip-1") == (True, 0)
    assert limiter.allow("ip-2") == (True, 0)

    now = 110.0
    assert limiter.allow("ip-3") == (True, 0)
    assert "ip-1" not in limiter._buckets
    assert "ip-2" not in limiter._buckets
