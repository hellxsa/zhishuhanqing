"""多源路由与自动降级。

每个能力（spot / kline）维护一条按优先级排序的 provider 链。
调用时依次尝试，失败则记冷却时间并切下一个源，成功即返回。

冷却策略：失败次数越多冷却越久（60s 起，指数退避，封顶 30 分钟），
避免对被限流的接口反复重试而延长封禁。
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol

__all__ = ["Registry", "AllProvidersFailed", "registry", "build_default_registry"]

log = logging.getLogger(__name__)

BASE_COOLDOWN = 60.0
MAX_COOLDOWN = 1800.0


class AllProvidersFailed(RuntimeError):
    """所有 provider 都不��用。"""

    def __init__(self, capability: str, details: list[str]):
        self.capability = capability
        self.details = details
        super().__init__(f"{capability} 全部数据源失败: " + "; ".join(details))


class Provider(Protocol):
    name: str
    label: str
    priority: int


@dataclass
class Health:
    ok: int = 0
    fail_streak: int = 0
    last_ok_at: float | None = None
    last_error: str | None = None
    cooldown_until: float = 0.0
    total_ms: float = 0.0

    @property
    def available(self) -> bool:
        return time.time() >= self.cooldown_until

    def snapshot(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "fail_streak": self.fail_streak,
            "available": self.available,
            "cooldown_left_s": max(0.0, round(self.cooldown_until - time.time(), 1)),
            "last_error": self.last_error,
            "avg_ms": round(self.total_ms / self.ok, 1) if self.ok else None,
        }


@dataclass
class _Slot:
    provider: Any
    method: str
    health: Health = field(default_factory=Health)


class Registry:
    def __init__(self) -> None:
        self._chains: dict[str, list[_Slot]] = {}

    def register(self, capability: str, provider: Any, method: str) -> None:
        chain = self._chains.setdefault(capability, [])
        chain.append(_Slot(provider=provider, method=method))
        chain.sort(key=lambda s: s.provider.priority)

    def call(self, capability: str, **kwargs) -> tuple[Any, str]:
        chain = self._chains.get(capability)
        if not chain:
            raise KeyError(f"未注册能力: {capability}")

        details: list[str] = []
        for slot in chain:
            name = slot.provider.name
            if not slot.health.available:
                details.append(f"{name}(冷却中)")
                continue

            started = time.perf_counter()
            try:
                result = getattr(slot.provider, slot.method)(**kwargs)
            except Exception as exc:  # noqa: BLE001 - 需要兜住任何数据源异常
                elapsed = (time.perf_counter() - started) * 1000
                slot.health.fail_streak += 1
                slot.health.last_error = f"{type(exc).__name__}: {exc}"[:300]
                cooldown = min(BASE_COOLDOWN * 2 ** (slot.health.fail_streak - 1), MAX_COOLDOWN)
                slot.health.cooldown_until = time.time() + cooldown
                details.append(f"{name}(失败, 冷却{cooldown:.0f}s): {type(exc).__name__}")
                log.warning("provider %s 调用 %s 失败(%.0fms): %s", name, capability, elapsed, exc)
                continue

            slot.health.ok += 1
            slot.health.fail_streak = 0
            slot.health.last_ok_at = time.time()
            slot.health.total_ms += (time.perf_counter() - started) * 1000
            return result, name

        raise AllProvidersFailed(capability, details)

    def status(self) -> dict[str, list[dict[str, Any]]]:
        return {
            cap: [
                {
                    "name": s.provider.name,
                    "label": s.provider.label,
                    "priority": s.provider.priority,
                    **s.health.snapshot(),
                }
                for s in chain
            ]
            for cap, chain in self._chains.items()
        }


def build_default_registry() -> Registry:
    from .board import ThsBoardAdapter
    from .finance import EmFinanceAdapter
    from .kline import EmKlineAdapter, SinaKlineAdapter, TxKlineAdapter
    from .lhb import LhbAdapter
    from .limitup import LimitUpAdapter
    from .quote_em import EmQuoteAdapter
    from .quote_tx import TxQuoteAdapter

    reg = Registry()
    reg.register("spot", TxQuoteAdapter(), "fetch_spot")
    reg.register("spot", EmQuoteAdapter(), "fetch_spot")
    reg.register("kline", TxKlineAdapter(), "fetch_kline")
    reg.register("kline", SinaKlineAdapter(), "fetch_kline")
    reg.register("kline", EmKlineAdapter(), "fetch_kline")
    reg.register("board", ThsBoardAdapter(), "fetch_board")
    reg.register("limitup", LimitUpAdapter(), "fetch_limit_up")
    reg.register("broken", LimitUpAdapter(), "fetch_broken")
    reg.register("finance", EmFinanceAdapter(), "fetch_finance")
    reg.register("lhb", LhbAdapter(), "fetch_lhb")
    return reg


registry: Registry = build_default_registry()
