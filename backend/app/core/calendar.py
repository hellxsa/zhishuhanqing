"""交易日历与交易时段判断。

非交易时段的数据不再变化，可以放心拉长缓存时间，避免空转请求。
"""

from __future__ import annotations

from datetime import date, datetime, time as dtime

from .cache import cache
from .config import AFTERNOON, MORNING

__all__ = ["is_trading_time", "is_trade_date", "trade_dates", "market_phase"]

_TTL_CALENDAR = 86400 * 7


def trade_dates() -> list[date]:
    def _fetch() -> list[date]:
        import akshare as ak

        df = ak.calendar_trade_date_hist_sina()
        return [d.date() if hasattr(d, "date") else d for d in df["trade_date"].tolist()]

    dates, _ = cache.get_or_set("calendar:trade_dates", _TTL_CALENDAR, _fetch)
    return dates


def is_trade_date(d: date | None = None) -> bool:
    d = d or date.today()
    if d.weekday() >= 5:
        return False
    try:
        return d in set(trade_dates())
    except Exception:  # noqa: BLE001 - 日历拉取失败时退回工作日判断
        return True


def _in_window(now: dtime, window: tuple[str, str]) -> bool:
    start = datetime.strptime(window[0], "%H:%M").time()
    end = datetime.strptime(window[1], "%H:%M").time()
    return start <= now <= end


def market_phase(now: datetime | None = None) -> str:
    """返回 closed / pre_open / trading / lunch_break / post_close"""
    now = now or datetime.now()
    if not is_trade_date(now.date()):
        return "closed"
    t = now.time()
    if t < datetime.strptime("09:15", "%H:%M").time():
        return "pre_open"
    if _in_window(t, MORNING) or _in_window(t, AFTERNOON):
        return "trading"
    if datetime.strptime(MORNING[1], "%H:%M").time() < t < datetime.strptime(AFTERNOON[0], "%H:%M").time():
        return "lunch_break"
    return "post_close"


def is_trading_time(now: datetime | None = None) -> bool:
    return market_phase(now) == "trading"
