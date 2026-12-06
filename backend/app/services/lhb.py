"""龙虎榜服务。

同一只股票在一段时间内可能多次上榜，榜单按「股票」聚合：
保留最近一次的上榜信息用于展示，同时给出上榜次数——
一次上榜和连续三天上榜，含义完全不同。
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

import pandas as pd

from ..adapters.registry import AllProvidersFailed, registry
from ..core.cache import cache

__all__ = ["get_lhb"]

TTL_LHB_LIST = 1800.0


def _records(df: pd.DataFrame) -> list[dict]:
    if df.empty:
        return []
    return df.astype(object).where(pd.notna(df), None).to_dict(orient="records")


def get_lhb(days: int = 7, force: bool = False, limit: int = 200) -> dict[str, Any]:
    days = max(1, min(int(days), 90))
    end = date.today()
    start = end - timedelta(days=days)
    key = f"lhb:list:{start.isoformat()}:{end.isoformat()}"

    def _fetch() -> dict:
        df, provider = registry.call(
            "lhb", start=start.strftime("%Y%m%d"), end=end.strftime("%Y%m%d")
        )
        return {"df": df, "provider": provider}

    try:
        payload, cached = cache.get_or_set(key, TTL_LHB_LIST, _fetch, force=force)
    except AllProvidersFailed as exc:
        raise RuntimeError(f"龙虎榜数据源不可用: {exc.details}") from exc

    df = payload["df"]
    if df.empty:
        return {
            "meta": {"days": days, "range": [start.isoformat(), end.isoformat()],
                     "provider": payload["provider"], "cached": cached, "count": 0},
            "stats": {"stocks": 0, "records": 0, "net_buy_total": 0.0,
                      "buy_total": 0.0, "sell_total": 0.0},
            "rows": [],
        }

    # 按股票聚合：取最近一次上榜信息 + 上榜次数
    ordered = df.sort_values(["code", "date"], ascending=[True, False])
    latest = ordered.drop_duplicates(subset="code", keep="first").copy()
    times = ordered.groupby("code").size().rename("times")
    latest = latest.merge(times, left_on="code", right_index=True, how="left")

    latest = latest.sort_values("net_buy", ascending=False, na_position="last")
    stats = {
        "stocks": int(len(latest)),
        "records": int(len(df)),
        "net_buy_total": float(pd.to_numeric(df["net_buy"], errors="coerce").sum()),
        "buy_total": float(pd.to_numeric(df["buy"], errors="coerce").sum()),
        "sell_total": float(pd.to_numeric(df["sell"], errors="coerce").sum()),
    }

    cols = ["code", "name", "date", "close", "pct_chg", "net_buy", "buy", "sell",
            "turnover", "reason", "comment", "times"]
    view = latest[[c for c in cols if c in latest.columns]].head(max(1, min(limit, 500)))

    return {
        "meta": {
            "days": days,
            "range": [start.isoformat(), end.isoformat()],
            "provider": payload["provider"],
            "cached": cached,
            "count": len(view),
            "fetched_at": datetime.now().isoformat(timespec="seconds"),
        },
        "stats": stats,
        "rows": _records(view),
    }
