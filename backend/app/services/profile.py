"""个股概况服务。

把「概况」维度的三个外接口与本地已有的行情/财务合并成一个响应，
前端一次请求即可渲染个股页头部。

概况类数据变化极慢（主营、上市日期不会变），缓存 1 小时。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pandas as pd

from ..adapters.profile import fetch_business, fetch_listing, fetch_segments
from ..core.cache import cache
from ..core.code import normalize
from ..store.duck import store

__all__ = ["get_profile"]

TTL_PROFILE = 3600.0

_BASIC_FIELDS = ("name", "price", "prev_close", "change", "pct_chg", "amplitude",
                 "volume", "amount", "turnover_rate", "volume_ratio", "pe_ttm", "pb",
                 "total_mv", "circ_mv", "main_net_inflow", "board", "market")


def _spot_row(key: str) -> dict:
    from .spot import get_spot

    df, _ = get_spot()
    hit = df[df["key"] == key]
    if hit.empty:
        return {}
    row = hit.iloc[0]
    return {f: (None if pd.isna(row.get(f)) else row.get(f)) for f in _BASIC_FIELDS}


def _finance_row(key: str) -> dict:
    from .screener import resolve_period

    period = resolve_period()
    df = store.load_finance(period)
    if df.empty:
        return {}
    hit = df[df["key"] == key]
    if hit.empty:
        return {}
    row = hit.iloc[0]
    return {
        "industry": None if pd.isna(row.get("industry")) else row.get("industry"),
        "roe": None if pd.isna(row.get("roe")) else float(row.get("roe")),
        "eps": None if pd.isna(row.get("eps")) else float(row.get("eps")),
        "revenue_yoy": None if pd.isna(row.get("revenue_yoy")) else float(row.get("revenue_yoy")),
        "net_profit_yoy": None if pd.isna(row.get("net_profit_yoy")) else float(row.get("net_profit_yoy")),
        "gross_margin": None if pd.isna(row.get("gross_margin")) else float(row.get("gross_margin")),
        "report_period": str(row.get("report_period"))[:10] if pd.notna(row.get("report_period")) else None,
    }


def get_profile(raw_code: str, force: bool = False) -> dict[str, Any]:
    sec = normalize(raw_code)

    def _fetch() -> dict:
        business = fetch_business(sec)
        listing = fetch_listing(sec)
        segments = fetch_segments(sec)
        return {"profile": business, "listing": listing, "segments": segments}

    payload, cached = cache.get_or_set(f"profile:{sec.key}", TTL_PROFILE, _fetch, force=force)

    basic = _spot_row(sec.key)
    finance = _finance_row(sec.key)

    basic.update(finance)
    basic["key"] = sec.key
    basic["code"] = sec.code
    basic.setdefault("name", None)

    return {
        "meta": {
            "key": sec.key,
            "name": basic.get("name"),
            "cached": cached,
            "fetched_at": datetime.now().isoformat(timespec="seconds"),
        },
        "basic": basic,
        "profile": payload["profile"],
        "listing": payload["listing"],
        "segments": payload["segments"],
    }
