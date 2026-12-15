import time

import pytest

from cache import AnalysisCache


def test_cache_invalid_config():
    with pytest.raises(ValueError):
        AnalysisCache(max_size=0)
    with pytest.raises(ValueError):
        AnalysisCache(ttl_seconds=0)


def test_cache_lru_eviction_and_stats():
    cache = AnalysisCache(max_size=2, ttl_seconds=60)
    k1 = cache.generate_key("resume-1", "jd-1")
    k2 = cache.generate_key("resume-2", "jd-2")
    k3 = cache.generate_key("resume-3", "jd-3")

    cache.set(k1, {"score": 70})
    cache.set(k2, {"score": 80})

    # Access k1 so k2 becomes the least-recently-used key
    assert cache.get(k1) == {"score": 70}
    cache.set(k3, {"score": 90})

    assert cache.get(k2) is None
    assert cache.get(k3) == {"score": 90}
    assert cache.size() == 2

    stats = cache.stats()
    assert stats["evictions"] == 1
    assert stats["hits"] == 2
    assert stats["misses"] == 1
    assert stats["hit_rate_pct"] == 66.67


def test_cache_ttl_expiration(monkeypatch):
    now = 100.0
    monkeypatch.setattr(time, "monotonic", lambda: now)

    cache = AnalysisCache(max_size=10, ttl_seconds=5)
    key = cache.generate_key("resume", "jd")
    cache.set(key, {"score": 85})
    assert cache.get(key) == {"score": 85}

    now = 105.0
    assert cache.get(key) is None
    assert cache.size() == 0


def test_cache_clear_resets_state():
    cache = AnalysisCache(max_size=5, ttl_seconds=60)
    key = cache.generate_key("a", "b")
    cache.set(key, {"score": 50})
    cache.get(key)
    cache.clear()

    assert cache.size() == 0
    stats = cache.stats()
    assert stats["hits"] == 0
    assert stats["misses"] == 0
    assert stats["evictions"] == 0


def test_cache_falls_back_when_redis_unavailable():
    cache = AnalysisCache(
        max_size=5,
        ttl_seconds=60,
        redis_url="redis://127.0.0.1:6399/0",
    )
    assert cache.stats()["backend"] == "memory"

    key = cache.generate_key("resume", "jd")
    cache.set(key, {"score": 92})
    assert cache.get(key) == {"score": 92}


def test_cache_uses_redis_when_available(monkeypatch):
    store = {}

    class FakeRedis:
        def ping(self):
            return True

        def get(self, key):
            return store.get(key)

        def setex(self, key, ttl, value):
            store[key] = value

        def scan_iter(self, match=None):
            return list(store.keys())

        def delete(self, *keys):
            for k in keys:
                store.pop(k, None)

    import redis as redis_pkg

    monkeypatch.setattr(redis_pkg.Redis, "from_url", staticmethod(lambda *a, **kw: FakeRedis()))

    cache = AnalysisCache(max_size=5, ttl_seconds=60, redis_url="redis://fake:6379/0")
    assert cache.stats()["backend"] == "redis"

    key = cache.generate_key("r", "j")
    cache.set(key, {"score": 88})
    assert cache.get(key) == {"score": 88}
    cache.clear()
    assert store == {}

