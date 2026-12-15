<<<<<<< HEAD
import hashlib
import json
import logging
import threading
import time
from collections import OrderedDict
from typing import Any, Dict, Optional

logger = logging.getLogger("careermatch.cache")


class AnalysisCache:
    """Thread-safe bounded LRU + TTL cache with O(1) operations and optional Redis backing."""

    def __init__(
        self,
        max_size: int = 256,
        ttl_seconds: int = 3600,
        redis_url: Optional[str] = None,
    ):
        if max_size <= 0:
            raise ValueError("max_size must be positive")
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive")

        self.max_size = max_size
        self.ttl_seconds = ttl_seconds
        self._cache: OrderedDict[str, tuple[float, Any]] = OrderedDict()
        self._lock = threading.Lock()
        self._hits = 0
        self._misses = 0
        self._evictions = 0
        self._redis = None
        self._redis_enabled = False

        if redis_url:
            self._init_redis(redis_url)

    def _init_redis(self, redis_url: str) -> None:
        try:
            import redis

            client = redis.Redis.from_url(
                redis_url,
                decode_responses=True,
                socket_connect_timeout=1.5,
                socket_timeout=1.5,
            )
            client.ping()
            self._redis = client
            self._redis_enabled = True
            logger.info("Connected to Redis distributed cache")
        except Exception as exc:
            logger.warning("Redis unavailable (%s); falling back to in-memory LRU cache", exc)
            self._redis = None
            self._redis_enabled = False

    def generate_key(self, resume: str, job_desc: str) -> str:
        """Generate a deterministic SHA-256 cache key from resume and job description."""
        combined = f"{resume}\x00{job_desc}"
        return hashlib.sha256(combined.encode("utf-8")).hexdigest()

    def get(self, key: str) -> Optional[Any]:
        """Return cached value if present and unexpired, updating LRU recency in O(1)."""
        if self._redis is not None:
            try:
                raw = self._redis.get(f"careermatch:{key}")
                if raw is not None:
                    with self._lock:
                        self._hits += 1
                    return json.loads(raw)
                with self._lock:
                    self._misses += 1
                return None
            except Exception as exc:
                logger.warning("Redis get failed (%s); falling back to memory", exc)

        now = time.monotonic()
        with self._lock:
            entry = self._cache.get(key)
            if entry is None:
                self._misses += 1
                return None

            expires_at, value = entry
            if now >= expires_at:
                del self._cache[key]
                self._misses += 1
                return None

            self._cache.move_to_end(key)
            self._hits += 1
            return value

    def set(self, key: str, value: Any) -> None:
        """Store value with TTL expiration and evict least-recently-used entry if full."""
        if self._redis is not None:
            try:
                self._redis.setex(
                    f"careermatch:{key}",
                    self.ttl_seconds,
                    json.dumps(value),
                )
            except Exception as exc:
                logger.warning("Redis set failed (%s); storing in memory fallback", exc)

        expires_at = time.monotonic() + self.ttl_seconds
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
            self._cache[key] = (expires_at, value)

            while len(self._cache) > self.max_size:
                self._cache.popitem(last=False)
                self._evictions += 1

    def clear(self) -> None:
        """Clear all cached results and reset counters."""
        if self._redis is not None:
            try:
                keys = list(self._redis.scan_iter(match="careermatch:*"))
                if keys:
                    self._redis.delete(*keys)
            except Exception as exc:
                logger.warning("Redis clear failed (%s)", exc)

        with self._lock:
            self._cache.clear()
            self._hits = 0
            self._misses = 0
            self._evictions = 0

    def size(self) -> int:
        """Return number of currently stored in-memory entries (pruning expired items first)."""
        now = time.monotonic()
        with self._lock:
            expired_keys = [k for k, (exp, _) in self._cache.items() if now >= exp]
            for k in expired_keys:
                del self._cache[k]
            return len(self._cache)

    def stats(self) -> Dict[str, Any]:
        """Return cache utilization and hit-rate metrics."""
        now = time.monotonic()
        with self._lock:
            expired_keys = [k for k, (exp, _) in self._cache.items() if now >= exp]
            for k in expired_keys:
                del self._cache[k]
            total = self._hits + self._misses
            hit_rate = round((self._hits / total) * 100, 2) if total > 0 else 0.0
            return {
                "backend": "redis" if self._redis_enabled else "memory",
                "size": len(self._cache),
                "max_size": self.max_size,
                "ttl_seconds": self.ttl_seconds,
                "hits": self._hits,
                "misses": self._misses,
                "evictions": self._evictions,
                "hit_rate_pct": hit_rate,
            }
=======
from datetime import datetime, timedelta
import hashlib


class AnalysisCache:
    def __init__(self):
        self.cache = {}

    def generate_key(self, resume: str, job_desc: str) -> str:
        """
        Generate unique cache key from resume and job description
        """
        combined = f"{resume}|{job_desc}"
        return hashlib.md5(combined.encode()).hexdigest()

    def get(self, key: str):
        """
        Get cached result if it exists and is not expired
        """
        if key in self.cache:
            timestamp, result = self.cache[key]

            # Cache valid for 1 hour
            if datetime.now() - timestamp < timedelta(hours=1):
                return result

            # Remove expired cache
            del self.cache[key]

        return None

    def set(self, key: str, value):
        """
        Store result in cache
        """
        self.cache[key] = (
            datetime.now(),
            value
        )

    def clear(self):
        """
        Clear all cached results
        """
        self.cache.clear()

    def size(self):
        """
        Return number of cached items
        """
        return len(self.cache)
>>>>>>> b0ac677b10a67d498e2a4952613532606600aaf9
