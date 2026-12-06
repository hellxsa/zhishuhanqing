"""股东数据服务。

滑块说明：股东户数接口按「报告期」返回全市场数据，单只股票需要过滤；
该接口同时给出「本次 / 上次 / 增减 / 增减比例」，一次请求即含变化，
不必循环拉多期（那样 4 期就要 14 秒）。

筹码集中度解读：户数减少 = 筹码集中（利好倾向），增加 = 分散。
前端着色沿用这条语义，而不是简单的涨跌色。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pandas as pd

from ..core.cache import cache
from ..core.code import normalize
from ..store.duck import store

__all__ = ["get_holders"]

TTL_COUNT = 86400.0   # 股东户数按季更新
TTL_TOP10 = 86400.0


def latest_period() -> str:
    """最近一个已披露的报告期，与选股模块保持同一套推断。"""
    from .screener import resolve_period

    return resolve_period().replace("-", "")


def _prev_period(period: str) -> str:
    """20260930 -> 20260630，用于当期数据缺失时回退。"""
    year, month = int(period[:4]), int(period[4:6])
    if month == 3:
        return f"{year - 1}1231"
    if month == 6:
        return f"{year}0331"
    if month == 9:
        return f"{year}0630"
    return f"{year}0930"


def _shareholder_count(sec, period: str) -> dict:
    def _fetch() -> dict:
        import akshare as ak

        try:
            df = ak.stock_zh_a_gdhs(symbol=period)
        except Exception:  # noqa: BLE001
            return {}
        if df is None or df.empty:
            return {}
        view = df[df["代码"].astype(str).str.zfill(6) == sec.code]
        if view.empty:
            return {}
        row = view.iloc[0]

        def _num(col: str):
            val = pd.to_numeric(row.get(col), errors="coerce")
            return None if pd.isna(val) else float(val)

        return {
            "current": _num("股东户数-本次"),
            "previous": _num("股东户数-上次"),
            "change": _num("股东户数-增减"),
            "change_pct": _num("股东户数-增减比例"),
            "stat_date": str(row.get("股东户数统计截止日-本次") or "") or None,
            "prev_date": str(row.get("股东户数统计截止日-上次") or "") or None,
            "avg_value": _num("户均持股市值"),
            "avg_shares": _num("户均持股数量"),
            "total_share": _num("总股本"),
            "announce_date": str(row.get("公告日期") or "") or None,
        }

    data, cached = cache.get_or_set(f"gdhs:{sec.key}:{period}", TTL_COUNT, _fetch)
    return {**data, "_cached": cached}


def _top10_free(sec, period: str) -> list[dict]:
    date = f"{period[:4]}-{period[4:6]}-{period[6:]}"
    key = f"top10:{sec.key}:{date}"

    def _fetch() -> list[dict]:
        import akshare as ak

        try:
            df = ak.stock_gdfx_free_top_10_em(symbol=sec.to_tx(), date=period)
        except Exception:  # noqa: BLE001
            return []
        if df is None or df.empty:
            return []

        rows: list[dict] = []
        for _, row in df.iterrows():
            holding = pd.to_numeric(row.get("持股数"), errors="coerce")
            ratio = pd.to_numeric(row.get("占总流通股本持股比例"), errors="coerce")
            rows.append({
                "rank": int(row.get("名次")) if pd.notna(row.get("名次")) else None,
                "name": str(row.get("股东名称") or "").strip(),
                "nature": str(row.get("股东性质") or "").strip() or None,
                "holding": None if pd.isna(holding) else float(holding),
                "ratio": None if pd.isna(ratio) else float(ratio),
                "change": str(row.get("增减") or "").strip() or None,
            })
        return rows

    data, _ = cache.get_or_set(key, TTL_TOP10, _fetch)
    return data


def get_holders(raw_code: str, period: str | None = None, force: bool = False) -> dict[str, Any]:
    sec = normalize(raw_code)
    period = (period or latest_period()).replace("-", "")

    if force:
        cache.invalidate(f"gdhs:{sec.key}")
        cache.invalidate(f"top10:{sec.key}")

    count = _shareholder_count(sec, period)
    used_period = period
    # 部分个股当期未披露股东户数（全市场缺 300+ 只），回退到上一期
    if not count.get("current"):
        prev = _prev_period(period)
        fallback = _shareholder_count(sec, prev)
        if fallback.get("current"):
            count, used_period = fallback, prev

    top10 = _top10_free(sec, used_period)

    date_text = f"{used_period[:4]}-{used_period[4:6]}-{used_period[6:]}"
    return {
        "meta": {
            "key": sec.key,
            "name": store.stock_name(sec.key),
            "period": date_text,
            "fetched_at": datetime.now().isoformat(timespec="seconds"),
        },
        "count": count,
        "top10": top10,
    }
