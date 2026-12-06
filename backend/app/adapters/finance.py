"""财务数据适配器（业绩报表）。

数据源：东方财富 stock_yjbb_em(date)。
该接口走非 push2 节点，本机可用，一次返回全市场 5832 行 × 16 列，
是选股器财务因子的唯一批量来源（单只的 financial_abstract 需要循环 5000 次，不可行）。

单位：营业总收入/净利润/每股指标为元，同比环比与收益率为百分比。
样例校验：鑫巨宏 ROE 67.1%、毛利率 40.57%、营收 19.08 亿、净利 4.98 亿。

B 股（900xxx / 200xxx）会被剔除——本系统的代码归一化按首位推断市场，
9 开头会被误判为北交所，而选股范围本就只含 A 股。
"""

from __future__ import annotations

import pandas as pd

from ..core.code import InvalidCodeError, normalize
from .base import FINANCE_COLUMNS

__all__ = ["EmFinanceAdapter"]

_MAP: tuple[tuple[str, str], ...] = (
    ("股票代码", "code"),
    ("股票简称", "name"),
    ("每股收益", "eps"),
    ("营业总收入-营业总收入", "revenue"),
    ("营业总收入-同比增长", "revenue_yoy"),
    ("营业总收入-季度环比增长", "revenue_qoq"),
    ("净利润-净利润", "net_profit"),
    ("净利润-同比增长", "net_profit_yoy"),
    ("净利润-季度环比增长", "net_profit_qoq"),
    ("每股净资产", "bps"),
    ("净资产收益率", "roe"),
    ("每股经营现金流量", "ocfps"),
    ("销售毛利率", "gross_margin"),
    ("所处行业", "industry"),
    ("最新公告日期", "announce_date"),
)

_NUMERIC = {"eps", "revenue", "revenue_yoy", "revenue_qoq", "net_profit",
            "net_profit_yoy", "net_profit_qoq", "bps", "roe", "ocfps", "gross_margin"}

_B_SHARE_PREFIX = ("900", "200")


class EmFinanceAdapter:
    name = "em_yjbb"
    label = "东财业绩报表"
    priority = 10

    def fetch_finance(self, period: str) -> pd.DataFrame:
        """period 形如 20260930，即报告期。"""
        import akshare as ak

        raw = ak.stock_yjbb_em(date=period)
        if raw is None or raw.empty:
            raise ValueError(f"业绩报表 {period} 返回空")
        return self.transform(raw, period)

    def transform(self, raw: pd.DataFrame, period: str) -> pd.DataFrame:
        out = pd.DataFrame(index=raw.index)

        for src, dst in _MAP:
            if src not in raw.columns:
                out[dst] = pd.NA
            elif dst in _NUMERIC:
                out[dst] = pd.to_numeric(raw[src], errors="coerce")
            else:
                out[dst] = raw[src].astype(str).str.strip()

        out["code"] = out["code"].astype(str).str.replace(r"\.0$", "", regex=True).str.zfill(6)

        # 剔除 B 股与无法解析的代码
        keep = ~out["code"].str.startswith(_B_SHARE_PREFIX)
        out = out[keep]
        markets = []
        for code in out["code"]:
            try:
                markets.append(normalize(code).market.value)
            except InvalidCodeError:
                markets.append(None)
        out["market"] = markets
        out = out[out["market"].notna()]

        out["key"] = out["code"] + "." + out["market"]
        out["report_period"] = f"{period[:4]}-{period[4:6]}-{period[6:]}"

        out["industry"] = out["industry"].replace("nan", pd.NA)

        for col in FINANCE_COLUMNS:
            if col not in out.columns:
                out[col] = pd.NA

        out = out.drop_duplicates(subset="key", keep="first")
        return out.loc[:, list(FINANCE_COLUMNS)].reset_index(drop=True)
