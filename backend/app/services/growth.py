"""成长性分析：营收与净利润的同比、环比。

最容易踩的坑是**把累计值当单季值用**：
    利润表给的是累计数（2026Q3 = 前三季度合计），
    同比可以直接用累计对比去年同期（口径一致）；
    但环比不能——Q3 累计必然大于 Q2 累计，任何公司算出来都是"正增长"。

所以环比的算法是：先还原单季 = 当期累计 - 上期累计（Q1 单季即累计 Q1），
再用单季对比上一单季。数据缺季（相邻期月份差不为 3）时环比置空，不硬算。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from ..core.code import normalize

__all__ = ["get_growth"]


def _period_key(period: str) -> tuple[int, int]:
    return int(period[:4]), int(period[5:7])


def _prev_year(period: str) -> str:
    """2026-03-31 -> 2025-03-31，日期部分原样保留（各季度末日期不同）。"""
    return f"{int(period[:4]) - 1}{period[4:]}"


def _is_prev_quarter(prev: str, cur: str) -> bool:
    """cur 的上一季度是否为 prev（只看季度序，不看具体日）。"""
    py, pm = _period_key(prev)
    cy, cm = _period_key(cur)
    return (cy * 4 + cm // 3) - (py * 4 + pm // 3) == 1


def _pct_change(cur, prev) -> float | None:
    if cur is None or prev is None or prev == 0:
        return None
    return round((cur - prev) / abs(prev) * 100, 2)


def get_growth(raw_code: str, periods: int = 8, force: bool = False) -> dict[str, Any]:
    from .report import get_financials

    sec = normalize(raw_code)
    periods = max(1, min(int(periods), 20))

    # 多取几期，保证最早一期也能找到去年同期
    fin = get_financials(raw_code, periods=periods + 4, force=force)
    income = sorted(fin["income"], key=lambda r: r["period"])  # 升序便于算单季

    by_period = {r["period"]: r for r in income}

    single: dict[str, dict] = {}
    prev_period: str | None = None
    for row in income:
        period = row["period"]
        revenue = row.get("revenue")
        net_profit = row.get("net_profit")
        month = _period_key(period)[1]

        if month == 3:
            # 一季报的累计值就是单季值——年初累计为 0，
            # 若按「累计Q1 - 上年年报」算会得到负数。
            single[period] = {"revenue": revenue, "net_profit": net_profit}
        elif prev_period and _is_prev_quarter(prev_period, period) and prev_period in by_period:
            base = by_period[prev_period]
            single[period] = {
                "revenue": None if revenue is None or base.get("revenue") is None else revenue - base["revenue"],
                "net_profit": None if net_profit is None or base.get("net_profit") is None else net_profit - base["net_profit"],
            }
        else:
            # 数据缺季，单季无法可靠还原，宁可留空也不要拿累计值冒充
            single[period] = {"revenue": None, "net_profit": None}
        prev_period = period

    rows: list[dict] = []
    for row in reversed(income[-periods:]):
        period = row["period"]
        rev = row.get("revenue")
        np_ = row.get("net_profit")
        prev_year = by_period.get(_prev_year(period))

        cur_single = single.get(period, {})
        # 找到上一期用于单季环比
        idx = [r["period"] for r in income].index(period)
        prev_quarter = income[idx - 1]["period"] if idx > 0 else None
        prev_single = single.get(prev_quarter, {}) if prev_quarter and _is_prev_quarter(prev_quarter, period) else {}

        rows.append({
            "period": period,
            "revenue": rev,
            "revenue_yoy": _pct_change(rev, prev_year.get("revenue") if prev_year else None),
            "single_revenue": cur_single.get("revenue"),
            "revenue_qoq": _pct_change(cur_single.get("revenue"), prev_single.get("revenue")),
            "net_profit": np_,
            "net_profit_yoy": _pct_change(np_, prev_year.get("net_profit") if prev_year else None),
            "single_net_profit": cur_single.get("net_profit"),
            "net_profit_qoq": _pct_change(cur_single.get("net_profit"), prev_single.get("net_profit")),
        })

    latest = rows[0] if rows else {}
    return {
        "meta": {
            "key": sec.key,
            "periods": len(rows),
            "cached": fin["meta"].get("cached"),
            "source": fin["meta"].get("source"),
            "fetched_at": datetime.now().isoformat(timespec="seconds"),
            "note": "同比用累计值对比去年同期；环比用还原后的单季值对比上一单季",
        },
        "latest": latest,
        "rows": rows,
    }
