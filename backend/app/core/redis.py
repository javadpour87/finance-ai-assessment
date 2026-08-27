"""Redis access with a deterministic in-memory fallback for tests/local smoke runs.

Production/staging still require redis-py and a real Redis service. The fallback
is deliberately limited to development/test so CI and assessment demos do not
need an external daemon merely to exercise auth and agent flows.
"""
from __future__ import annotations

import asyncio
import os
from collections import defaultdict
from datetime import timedelta
from typing import Any

from app.core.config import settings

try:
    import redis.asyncio as redis_async
except ImportError:  # local/test environments may intentionally omit redis-py
    redis_async = None


class _MemoryPipeline:
    def __init__(self, client: "_MemoryRedis"):
        self.client = client
        self.ops: list[tuple[str, tuple[Any, ...]]] = []

    def rpop(self, key: str):
        self.ops.append(("rpop", (key,)))
        return self

    async def execute(self):
        out = []
        for name, args in self.ops:
            out.append(await getattr(self.client, name)(*args))
        self.ops.clear()
        return out


class _MemoryRedis:
    _is_memory_fallback = True

    def __init__(self):
        self._kv: dict[str, str] = {}
        self._lists: dict[str, list[str]] = defaultdict(list)
        self._lock = asyncio.Lock()

    async def ping(self): return True
    async def close(self): return None

    async def get(self, key: str):
        return self._kv.get(key)

    async def set(self, key: str, value: Any, ex: Any = None, **_: Any):
        self._kv[key] = str(value)
        return True

    async def setex(self, key: str, time: int | float | timedelta, value: Any):
        self._kv[key] = str(value)
        return True

    async def incr(self, key: str):
        async with self._lock:
            value = int(self._kv.get(key, "0")) + 1
            self._kv[key] = str(value)
            return value

    async def expire(self, key: str, seconds: int):
        # TTL is intentionally not simulated; smoke tests are short-lived.
        return key in self._kv or key in self._lists

    async def delete(self, *keys: str):
        removed = 0
        for key in keys:
            removed += int(self._kv.pop(key, None) is not None)
            removed += int(self._lists.pop(key, None) is not None)
        return removed

    async def lpush(self, key: str, value: Any):
        self._lists[key].insert(0, str(value)); return len(self._lists[key])

    async def rpush(self, key: str, value: Any):
        self._lists[key].append(str(value)); return len(self._lists[key])

    async def rpop(self, key: str):
        return self._lists[key].pop() if self._lists.get(key) else None

    async def llen(self, key: str):
        return len(self._lists.get(key, []))

    async def lrange(self, key: str, start: int, end: int):
        values = self._lists.get(key, [])
        if end == -1:
            return list(values[start:])
        return list(values[start:end + 1])

    async def ltrim(self, key: str, start: int, end: int):
        values = self._lists.get(key, [])
        if end == -1:
            self._lists[key] = values[start:]
        else:
            self._lists[key] = values[start:end + 1]
        return True

    def pipeline(self):
        return _MemoryPipeline(self)


_memory_client = _MemoryRedis()
_redis_pool = None


def _use_memory() -> bool:
    explicit = os.getenv("FINPILOT_IN_MEMORY_REDIS", "") == "1"
    local_env = settings.ENVIRONMENT in {"test", "development"}
    return explicit or (redis_async is None and local_env) or settings.ENVIRONMENT == "test"


def is_in_memory_redis() -> bool:
    return _use_memory()


def get_redis_client():
    global _redis_pool
    if _use_memory():
        return _memory_client
    if redis_async is None:
        raise RuntimeError("redis-py is required outside development/test environments")
    if _redis_pool is None:
        _redis_pool = redis_async.ConnectionPool.from_url(
            settings.REDIS_URL,
            max_connections=10,
            decode_responses=True,
        )
    return redis_async.Redis(connection_pool=_redis_pool)
