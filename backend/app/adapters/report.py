"""三大报表适配器（新浪）。

数据源选择理由：
    东财 stock_*_sheet_by_report_em 字段是英文标准名，但每张表约 10 秒
    （104 期 × 319 列），三张 30 秒，详情页无法接受；
    新浪 stock_financial_report_sina 三张表合计 2.6 秒，关键字段齐全。
    代价是中文列名，但只需映射核心 30 个字段。

单位：元。报告日为 '20260930' 字符串，统一改成 'YYYY-MM-DD'。
"""

from __future__ import annotations

import pandas as pd

from ..core.code import Security

__all__ = ["fetch_sheets", "BALANCE_MAP", "INCOME_MAP", "CASHFLOW_MAP"]

BALANCE_MAP: dict[str, str] = {
    "资产总计": "total_assets",
    "负债合计": "total_liab",
    "所有者权益(或股东权益)合计": "equity",
    "流动资产合计": "current_assets",
    "非流动资产合计": "non_current_assets",
    "流动负债合计": "current_liab",
    "非流动负债合计": "non_current_liab",
    "货币资金": "cash",
    "应收账款": "ar",
    "存货": "inventory",
    "固定资产": "fixed_assets",
    "短期借款": "short_loan",
    "长期借款": "long_loan",
}

INCOME_MAP: dict[str, str] = {
    "营业总收入": "revenue",
    "营业收入": "operating_revenue",
    "营业成本": "cost",
    "销售费用": "sell_expense",
    "管理费用": "admin_expense",
    "研发费用": "rd_expense",
    "财务费用": "fin_expense",
    "营业利润": "op_profit",
    "利润总额": "total_profit",
    "净利润": "net_profit",
    "归属于母公司所有者的净利润": "net_profit_attr",
}

CASHFLOW_MAP: dict[str, str] = {
    "经营活动产生的现金流量净额": "ocf",
    "投资活动产生的现金流量净额": "icf",
    "筹资活动产生的现金流量净额": "fcf",
    "现金及现金等价物净增加额": "cash_net_increase",
    "期末现金及现金等价物余额": "cash_end",
}

_SHEETS = {
    "balance": ("资产负债表", BALANCE_MAP),
    "income": ("利润表", INCOME_MAP),
    "cashflow": ("现金流量表", CASHFLOW_MAP),
}


def _normalize_period(value) -> str | None:
    text = str(value).strip()
    if len(text) == 8 and text.isdigit():
        return f"{text[:4]}-{text[4:6]}-{text[6:]}"
    return text or None


def _transform(df: pd.DataFrame, mapping: dict[str, str], periods: int) -> list[dict]:
    if df is None or df.empty or "报告日" not in df.columns:
        return []

    view = df.copy()
    view["period"] = view["报告日"].map(_normalize_period)
    view = view.sort_values("period", ascending=False).head(periods)

    rows: list[dict] = []
    for _, row in view.iterrows():
        item: dict = {"period": row["period"]}
        for src, dst in mapping.items():
            if src not in view.columns:
                item[dst] = None
                continue
            val = pd.to_numeric(row[src], errors="coerce")
            item[dst] = None if pd.isna(val) else float(val)
        rows.append(item)
    return rows


def _derive(sheet: str, rows: list[dict]) -> None:
    """补充派生指标，前端直接可用。"""
    for item in rows:
        if sheet == "balance":
            ta, tl = item.get("total_assets"), item.get("total_liab")
            item["debt_ratio"] = round(tl / ta * 100, 2) if ta and tl is not None else None
        elif sheet == "income":
            rev, cost = item.get("revenue"), item.get("cost")
            item["gross_margin"] = round((rev - cost) / rev * 100, 2) if rev and cost is not None else None


def fetch_sheets(sec: Security, periods: int = 8) -> dict[str, list[dict]]:
    import akshare as ak

    out: dict[str, list[dict]] = {}
    for key, (indicator, mapping) in _SHEETS.items():
        try:
            df = ak.stock_financial_report_sina(symbol=sec.to_sina(), indicator=indicator)
        except Exception:  # noqa: BLE001 - 单张表失败不影响其他两张
            out[key] = []
            continue
        rows = _transform(df, mapping, periods)
        _derive(key, rows)
        out[key] = rows
    return out
