"""东方财富全市场快照适配器。

属性：字段最全（含五档之外的大部分衍生指标），但本机出口 IP 被 push2
长期限流，因此仅作为兜底，实际调用大概率抛 Push2RateLimitError。
"""

from __future__ import annotations

import pandas as pd

from ..core.code import normalize
from .base import SPOT_COLUMNS

__all__ = ["EmQuoteAdapter"]


_COLUMN_MAP: dict[str, str] = {
    "代码": "code",
    "名称": "name",
    "最新价": "price",
    "涨跌额": "change",
    "涨跌幅": "pct_chg",
    "振幅": "amplitude",
    "涨速": "speed",
    "成交量": "volume",
    "成交额": "amount",
    "换手率": "turnover_rate",
    "量比": "volume_ratio",
    "市盈率-动态": "pe_ttm",
    "市净率": "pb",
    "总市值": "total_mv",
    "流通市值": "circ_mv",
    "昨收": "prev_close",
    "60日涨跌幅": "pct_chg_60d",
    "年初至今涨跌幅": "pct_chg_ytd",
}


class EmQuoteAdapter:
    name = "em"
    label = "东方财富"
    priority = 90

    def fetch_spot(self) -> pd.DataFrame:
        import akshare as ak

        raw = ak.stock_zh_a_spot_em()
        return self.transform(raw)

    def transform(self, raw: pd.DataFrame) -> pd.DataFrame:
        present = {k: v for k, v in _COLUMN_MAP.items() if k in raw.columns}
        out = raw.rename(columns=present).copy()

        out["code"] = out["code"].astype(str).str.zfill(6)
        out["market"] = [normalize(c).market.value for c in out["code"]]
        out["key"] = out["code"] + "." + out["market"]
        out["board"] = [
            "北交所" if m == "BJ" else ("科创板" if c.startswith("688") else
                                   ("创业板" if c.startswith("30") else "主板"))
            for c, m in zip(out["code"], out["market"])
        ]
        out["status"] = ""

        for col, scale in (("total_mv", 1.0), ("circ_mv", 1.0), ("amount", 1.0), ("volume", 1.0)):
            if col in out.columns:
                out[col] = pd.to_numeric(out[col], errors="coerce") * scale

        for col in SPOT_COLUMNS:
            if col not in out.columns:
                out[col] = pd.NA

        return out.loc[:, list(SPOT_COLUMNS)].drop_duplicates(subset="key").reset_index(drop=True)
