"""当日分时数据。

数据源：新浪 1 分钟线 stock_zh_a_hist_min_sina(symbol, period="1")。
盘中实测延迟不到 1 分钟（09:41 请求已包含 09:42 的分钟K），
今日约 12~240 根，是当前环境下唯一可用的盘中数据源：
    东财分钟线走 push2 不可用；stock_intraday_sina 在 1.20.70 报 KeyError。

口径：
    新浪分钟线 volume 单位是「股」。
    验证：茅台某分钟 volume=141100 / amount=1709001 = 12.11 元/股，与价格一致。
    均价线（分时黄线）= cumsum(amount) / cumsum(volume)。
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

import pandas as pd

from ..core.cache import cache
from ..core.calendar import is_trading_time
from ..core.code import normalize

__all__ = ["get_intraday"]

TTL_TRADING = 20.0
TTL_CLOSED = 300.0


def _records(df: pd.DataFrame) -> list[dict]:
    if df.empty:
        return []
    return df.astype(object).where(pd.notna(df), None).to_dict(orient="records")


def get_intraday(raw_code: str, force: bool = False) -> dict[str, Any]:
    sec = normalize(raw_code)

    def _fetch() -> dict:
        import akshare as ak

        raw = ak.stock_zh_a_hist_min_sina(symbol=sec.to_sina(), period="1")
        if raw is None or raw.empty:
            raise ValueError("分时数据为空")

        view = raw.copy()
        view["date"] = pd.to_datetime(view["day"], errors="coerce")
        today = pd.Timestamp(date.today())

        # 优先取当日；非交易时段（如周末）回退到最近一个有数据的交易日
        today_df = view[view["date"].dt.date == today.date()]
        if today_df.empty:
            last_day = view["date"].dt.date.max()
            today_df = view[view["date"].dt.date == last_day]
            trade_date = last_day.strftime("%Y-%m-%d")
        else:
            trade_date = today.strftime("%Y-%m-%d")

        for col in ("open", "high", "low", "close", "volume", "amount"):
            today_df[col] = pd.to_numeric(today_df[col], errors="coerce")
        today_df = today_df.dropna(subset=["close"]).sort_values("date")

        # 均价线 = 累计成交额 / 累计成交量（股）
        cum_amount = today_df["amount"].cumsum()
        cum_volume = today_df["volume"].cumsum()
        today_df["avg_price"] = (cum_amount / cum_volume.replace(0, pd.NA)).round(3)

        out = today_df.rename(columns={"date": "time", "close": "price"})
        out["time"] = out["time"].dt.strftime("%H:%M")
        keep = ["time", "price", "avg_price", "volume", "amount"]
        return {"df": out.loc[:, [c for c in keep if c in out.columns]], "trade_date": trade_date}

    ttl = TTL_TRADING if is_trading_time() else TTL_CLOSED
    payload, cached = cache.get_or_set(f"intraday:{sec.key}", ttl, _fetch, force=force)

    # 昨收用于基准线与涨跌幅着色
    prev_close = None
    try:
        from .spot import get_spot

        spot_df, _ = get_spot(force=force)
        hit = spot_df[spot_df["key"] == sec.key]
        if not hit.empty and pd.notna(hit.iloc[0].get("prev_close")):
            prev_close = float(hit.iloc[0]["prev_close"])
    except Exception:  # noqa: BLE001 - 昨收取不到时图表退化为无基准线
        prev_close = None

    return {
        "meta": {
            "key": sec.key,
            "trade_date": payload["trade_date"],
            "points": len(payload["df"]),
            "cached": cached,
            "ttl": ttl,
            "fetched_at": datetime.now().isoformat(timespec="seconds"),
        },
        "prev_close": prev_close,
        "rows": _records(payload["df"]),
    }
