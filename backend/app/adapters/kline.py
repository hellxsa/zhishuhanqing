"""K 线适配器（腾讯 / 新浪 / 东财）。

三家返回的列名和成交量单位不同，统一成 KLINE_COLUMNS：
    腾讯 volume 单位「股」，新浪 volume 单位「股」，东财 volume 单位「手」
    本层统一输出「手」，因此腾讯/新浪需要除以 100。
"""

from __future__ import annotations

import pandas as pd

from ..core.code import Security
from .base import KLINE_COLUMNS

__all__ = ["TxKlineAdapter", "SinaKlineAdapter", "EmKlineAdapter"]


def _finalize(df: pd.DataFrame, sec: Security) -> pd.DataFrame:
    out = df.copy()
    out["code"] = sec.code
    out["market"] = sec.market.value
    out["key"] = sec.key
    out["date"] = pd.to_datetime(out["date"]).dt.strftime("%Y-%m-%d")
    for col in ("open", "high", "low", "close", "volume", "amount"):
        out[col] = pd.to_numeric(out.get(col), errors="coerce")
    out = out.dropna(subset=["close"])
    out = out.sort_values("date").drop_duplicates(subset="date", keep="last")
    return out.loc[:, list(KLINE_COLUMNS)].reset_index(drop=True)


class TxKlineAdapter:
    name = "tx"
    label = "腾讯财经"
    priority = 10

    def fetch_kline(self, sec: Security, start: str, end: str, adjust: str = "qfq") -> pd.DataFrame:
        import akshare as ak

        raw = ak.stock_zh_a_hist_tx(
            symbol=sec.to_tx(), start_date=start, end_date=end, adjust=adjust
        )
        if raw is None or raw.empty:
            raise ValueError("腾讯日K返回空")
        raw = raw.rename(columns={"turnover": "turnover_rate"})
        raw["volume"] = pd.to_numeric(raw["volume"], errors="coerce") / 100
        return _finalize(raw, sec)


class SinaKlineAdapter:
    name = "sina"
    label = "新浪财经"
    priority = 20

    def fetch_kline(self, sec: Security, start: str, end: str, adjust: str = "qfq") -> pd.DataFrame:
        import akshare as ak

        raw = ak.stock_zh_a_hist_sina(
            symbol=sec.to_sina(), period="daily", start_date=start, end_date=end
        )
        if raw is None or raw.empty:
            raise ValueError("新浪日K返回空")
        raw = raw.copy()
        raw["volume"] = pd.to_numeric(raw["volume"], errors="coerce") / 100
        return _finalize(raw, sec)


class EmKlineAdapter:
    """东财日K。本机环境长期限流，作为最后兜底保留。"""

    name = "em"
    label = "东方财富"
    priority = 90

    def fetch_kline(self, sec: Security, start: str, end: str, adjust: str = "qfq") -> pd.DataFrame:
        import akshare as ak

        raw = ak.stock_zh_a_hist_em(
            symbol=sec.to_em(), period="daily", start_date=start, end_date=end, adjust=adjust
        )
        if raw is None or raw.empty:
            raise ValueError("东财日K返回空")
        raw = raw.rename(
            columns={
                "日期": "date",
                "开盘": "open",
                "收盘": "close",
                "最高": "high",
                "最低": "low",
                "成交量": "volume",
                "成交额": "amount",
            }
        )
        return _finalize(raw, sec)
