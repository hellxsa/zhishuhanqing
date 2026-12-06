"""财务报表服务。

三张表一次拉取（新浪合计约 2.6 秒），缓存 6 小时——
报表按季度披露，没有必要一小时刷一次。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from ..adapters.report import fetch_sheets
from ..core.cache import cache
from ..core.code import normalize

__all__ = ["get_financials"]

TTL_SHEETS = 21600.0


def get_financials(raw_code: str, periods: int = 8, force: bool = False) -> dict[str, Any]:
    sec = normalize(raw_code)
    periods = max(1, min(int(periods), 40))
    key = f"financials:{sec.key}:{periods}"

    def _fetch() -> dict:
        return fetch_sheets(sec, periods=periods)

    data, cached = cache.get_or_set(key, TTL_SHEETS, _fetch, force=force)

    available = [k for k, v in data.items() if v]
    return {
        "meta": {
            "key": sec.key,
            "periods": periods,
            "cached": cached,
            "source": "sina",
            "available": available,
            "fetched_at": datetime.now().isoformat(timespec="seconds"),
        },
        "balance": data.get("balance", []),
        "income": data.get("income", []),
        "cashflow": data.get("cashflow", []),
    }
