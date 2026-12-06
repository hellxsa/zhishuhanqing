"""带单飞的 TTL 缓存。

自选盯盘每 3 秒刷新一次，多个前端/多个请求会同时打进来。
普通的 TTL 缓存挡不住「缓存刚好过期时 N 个请求一起穿透」，
所以这里对同一个 key 加锁，只让第一个请求去取数，其余等待复用结果。
"""

from __future__ import annotations

import threading
import time
from typing import Any, Callable

__all__ = ["TTLCache", "cache"]


class TTLCache:
    def __init__(self) -> None:
        self._data: dict[str, tuple[float, Any]] = {}
        self._locks: dict[str, threading.Lock] = {}
        self._guard = threading.Lock()

    def _lock_for(self, key: str) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(key, threading.Lock())

    def get(self, key: str) -> Any | None:
        entry = self._data.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if time.time() >= expires_at:
            return None
        return value

    def set(self, key: str, value: Any, ttl: float) -> None:
        self._data[key] = (time.time() + ttl, value)

    def get_or_set(self, key: str, ttl: float, producer: Callable[[], Any],
                   force: bool = False) -> tuple[Any, bool]:
        """返回 (值, 是否命中缓存)。"""
        if not force:
            hit = self.get(key)
            if hit is not None:
                return hit, True

        lock = self._lock_for(key)
        with lock:
            if not force:
                hit = self.get(key)
                if hit is not None:
                    return hit, True
            value = producer()
            self.set(key, value, ttl)
            return value, False

    def invalidate(self, prefix: str = "") -> int:
        with self._guard:
            keys = [k for k in self._data if k.startswith(prefix)]
            for k in keys:
                self._data.pop(k, None)
        return len(keys)

    def stats(self) -> dict:
        now = time.time()
        return {
            "entries": len(self._data),
            "alive": sum(1 for exp, _ in self._data.values() if exp > now),
            "keys": sorted(self._data.keys()),
        }


cache = TTLCache()
