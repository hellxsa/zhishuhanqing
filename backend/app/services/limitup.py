"""涨停池与连板梯队服务。

涨停池每天只有一个版本，缓存时间可以设置得较长；
但盘中会持续有股票封板，交易时段需缩短到 30 秒。
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

import pandas as pd

from ..adapters.registry import AllProvidersFailed, registry
from ..core.cache import cache
from ..core.calendar import is_trading_time, trade_dates

__all__ = ["get_limitup", "resolve_trade_date"]

TTL_TRADING = 30.0
TTL_CLOSED = 300.0


def _records(df: pd.DataFrame) -> list[dict]:
    if df.empty:
        return []
    return df.astype(object).where(pd.notna(df), None).to_dict(orient="records")


def resolve_trade_date(day: date | None = None) -> date:
    """非交易日回退到最近的交易日，避免接口返回空。"""
    day = day or date.today()
    try:
        candidates = [d for d in trade_dates() if d <= day]
        return max(candidates) if candidates else day
    except Exception:  # noqa: BLE001 - 日历不可用时直接用当天
        return day


def _ladder(df: pd.DataFrame) -> list[dict]:
    if df.empty or "boards" not in df.columns:
        return []
    view = df.dropna(subset=["boards"]).copy()
    view["boards"] = view["boards"].astype(int)
    out = []
    for board in sorted(view["boards"].unique(), reverse=True):
        group = view[view["boards"] == board].sort_values("seal_amount", ascending=False)
        out.append({
            "board": int(board),
            "label": f"{int(board)}板",
            "count": int(len(group)),
            "stocks": _records(group.loc[:, ["code", "name", "pct_chg", "industry", "stat", "seal_amount"]]),
        })
    return out


def get_limitup(day: date | None = None, force: bool = False) -> dict[str, Any]:
    target = resolve_trade_date(day)
    key = f"limitup:{target.isoformat()}"
    ttl = TTL_TRADING if is_trading_time() else TTL_CLOSED

    def _fetch() -> dict:
        errors: list[str] = []
        up: pd.DataFrame | None = None
        broken: pd.DataFrame | None = None
        provider = "em_zt"
        try:
            up, provider = registry.call("limitup", date=target.strftime("%Y%m%d"))
        except AllProvidersFailed as exc:
            errors.append(str(exc)[:160])
        try:
            broken, _ = registry.call("broken", date=target.strftime("%Y%m%d"))
        except AllProvidersFailed as exc:
            errors.append(str(exc)[:160])

        if up is None and broken is None:
            raise AllProvidersFailed("limitup", errors)

        return {
            "up": up if up is not None else pd.DataFrame(),
            "broken": broken if broken is not None else pd.DataFrame(),
            "provider": provider,
            "errors": errors,
        }

    payload, cached = cache.get_or_set(key, ttl, _fetch, force=force)
    up, broken = payload["up"], payload["broken"]

    stats = {
        "limit_up_count": int(len(up)),
        "broken_count": int(len(broken)),
        "max_board": int(up["boards"].max()) if not up.empty and up["boards"].notna().any() else 0,
        "sealed_amount": float(up["seal_amount"].sum()) if not up.empty else 0.0,
    }

    return {
        "meta": {
            "date": target.isoformat(),
            "provider": payload["provider"],
            "cached": cached,
            "ttl": ttl,
            "requested": (day or date.today()).isoformat(),
            "errors": payload["errors"],
            "fetched_at": datetime.now().isoformat(timespec="seconds"),
        },
        "stats": stats,
        "limit_up": _records(up),
        "broken": _records(broken),
        "ladder": _ladder(up),
    }
