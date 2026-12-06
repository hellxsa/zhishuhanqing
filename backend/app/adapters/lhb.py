"""龙虎榜适配器。

数据源：stock_lhb_detail_em(start_date, end_date)，按日期区间返回全市场。
字段为中文，单位：净买额 / 买入额 / 卖出额 / 成交额均为元。

``解读`` 是东财给出的文字判断（如「机构净买」「游资抢筹」），
比单纯的净买额更有信息量，保留。
"""

from __future__ import annotations

import pandas as pd

__all__ = ["LhbAdapter", "LHB_COLUMNS"]

LHB_COLUMNS: tuple[str, ...] = (
    "code",
    "name",
    "date",
    "close",
    "pct_chg",
    "net_buy",
    "buy",
    "sell",
    "turnover",
    "reason",
    "comment",
)

_MAP: dict[str, str] = {
    "代码": "code",
    "名称": "name",
    "上榜日": "date",
    "收盘价": "close",
    "涨跌幅": "pct_chg",
    "龙虎榜净买额": "net_buy",
    "龙虎榜买入额": "buy",
    "龙虎榜卖出额": "sell",
    "龙虎榜成交额": "turnover",
    "上榜原因": "reason",
    "解读": "comment",
}

_NUMERIC = {"close", "pct_chg", "net_buy", "buy", "sell", "turnover"}


class LhbAdapter:
    name = "em_lhb"
    label = "东财龙虎榜"
    priority = 10

    def fetch_lhb(self, start: str, end: str) -> pd.DataFrame:
        import akshare as ak

        raw = ak.stock_lhb_detail_em(start_date=start, end_date=end)
        return self.transform(raw)

    def transform(self, raw: pd.DataFrame) -> pd.DataFrame:
        if raw is None or raw.empty:
            return pd.DataFrame(columns=list(LHB_COLUMNS))

        out = pd.DataFrame(index=raw.index)
        for src, dst in _MAP.items():
            if src not in raw.columns:
                out[dst] = pd.NA
                continue
            if dst in _NUMERIC:
                out[dst] = pd.to_numeric(raw[src], errors="coerce")
            else:
                out[dst] = raw[src].astype(str).str.strip()

        out["code"] = out["code"].astype(str).str.zfill(6)
        out["date"] = pd.to_datetime(out["date"], errors="coerce").dt.strftime("%Y-%m-%d")

        for col in LHB_COLUMNS:
            if col not in out.columns:
                out[col] = pd.NA

        out = out.dropna(subset=["code", "date"])
        return out.loc[:, list(LHB_COLUMNS)].reset_index(drop=True)
