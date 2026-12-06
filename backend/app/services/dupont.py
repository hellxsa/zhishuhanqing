"""杜邦分析。

ROE = 净利率 × 资产周转率 × 权益乘数

口径要点（容易算错的地方）：
    利润表是**累计值**（三季报即前三季度），资产负债表是**时点值**。
    所以：
      净利率    = 净利润 / 营业收入            两者同期累计，不用年化
      资产周转率 = 年化营业收入 / 期末总资产    必须年化，否则 Q3 数值天然偏低
      权益乘数  = 总资产 / 所有者权益           时点值即可

    年化系数：Q1×4、Q2×2、Q3×4/3、Q4×1。

    同时输出年化 ROE 与累计 ROE：行情里显示的 ROE（如茅台 24.47%）
    是累计口径，而杜邦算出来的是年化口径，两者都给出避免误解。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from ..core.code import normalize

__all__ = ["get_dupont"]

_ANNUALIZE = {3: 4.0, 6: 2.0, 9: 4 / 3, 12: 1.0}


def _annualize_factor(period: str) -> float:
    try:
        month = int(str(period)[5:7])
    except (ValueError, TypeError):
        return 1.0
    return _ANNUALIZE.get(month, 1.0)


def _safe_div(a, b) -> float | None:
    if a is None or b is None or b == 0:
        return None
    return a / b


def _build_row(income: dict, balance: dict) -> dict | None:
    period = income.get("period") or balance.get("period")
    revenue = income.get("revenue") or income.get("operating_revenue")
    net_profit = income.get("net_profit")
    assets = balance.get("total_assets")
    equity = balance.get("equity")

    if not period or revenue in (None, 0) or assets in (None, 0):
        return None

    factor = _annualize_factor(period)
    net_margin = _safe_div(net_profit, revenue)
    turnover = _safe_div(revenue * factor, assets)
    multiplier = _safe_div(assets, equity)
    roe_cumulative = _safe_div(net_profit, equity)

    roe = None
    if None not in (net_margin, turnover, multiplier):
        roe = net_margin * turnover * multiplier

    return {
        "period": period,
        "revenue": revenue,
        "net_profit": net_profit,
        "total_assets": assets,
        "equity": equity,
        "annualize": round(factor, 4),
        "net_margin": round(net_margin * 100, 2) if net_margin is not None else None,
        "asset_turnover": round(turnover, 3) if turnover is not None else None,
        "equity_multiplier": round(multiplier, 3) if multiplier is not None else None,
        "roe": round(roe * 100, 2) if roe is not None else None,
        "roe_cumulative": round(roe_cumulative * 100, 2) if roe_cumulative is not None else None,
    }


def get_dupont(raw_code: str, periods: int = 8, force: bool = False) -> dict[str, Any]:
    from .report import get_financials

    sec = normalize(raw_code)
    periods = max(1, min(int(periods), 20))

    # 复用报表服务，杜邦不产生额外请求
    fin = get_financials(raw_code, periods=periods, force=force)

    income_by_period = {r["period"]: r for r in fin["income"]}
    balance_by_period = {r["period"]: r for r in fin["balance"]}

    rows: list[dict] = []
    for period in sorted(set(income_by_period) & set(balance_by_period), reverse=True):
        row = _build_row(income_by_period[period], balance_by_period[period])
        if row:
            rows.append(row)

    current = rows[0] if rows else {}
    derived_roe = None
    if current:
        factors = (current.get("net_margin"), current.get("asset_turnover"), current.get("equity_multiplier"))
        if None not in factors:
            # net_margin 已是百分数（如 50.06），三者相乘直接得到百分数形式的 ROE
            derived_roe = round(factors[0] * factors[1] * factors[2], 2)

    return {
        "meta": {
            "key": sec.key,
            "period": current.get("period"),
            "periods": len(rows),
            "cached": fin["meta"].get("cached"),
            "source": fin["meta"].get("source"),
            "fetched_at": datetime.now().isoformat(timespec="seconds"),
            "note": "roe 为年化口径，roe_cumulative 为累计口径（与行情 ROE 可比）",
        },
        "current": current,
        "check": {"factors_product": derived_roe, "reported_roe": current.get("roe"),
                  "diff": round((derived_roe or 0) - (current.get("roe") or 0), 2)},
        "history": rows,
    }
