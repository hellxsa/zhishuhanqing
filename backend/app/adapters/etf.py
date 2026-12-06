"""ETF 适配器。

数据源选择（见 T-1101 探测）：
    列表  fund_etf_category_sina("ETF基金")  1744 行，实盘行情口径（最新价/涨跌幅/成交额）
    历史  fund_etf_hist_sina("sh510880")     全历史，需自己按天数截取

东财的 fund_etf_spot_em / fund_etf_hist_em 均走 push2，本机不可用。

与股票不同，ETF 代码本身已隐含交易所（5 开头沪市、1 开头深市），
新浪要求 sh/sz 前缀，因此这里不走 core.code 的股票规则。
"""

from __future__ import annotations

import pandas as pd

__all__ = ["EtfAdapter", "ETF_COLUMNS", "ETF_KLINE_COLUMNS"]

ETF_COLUMNS: tuple[str, ...] = (
    "code",
    "name",
    "price",
    "pct_chg",
    "change",
    "prev_close",
    "open",
    "high",
    "low",
    "volume",
    "amount",
)

ETF_KLINE_COLUMNS: tuple[str, ...] = (
    "date", "open", "high", "low", "close", "volume", "amount",
)

_LIST_MAP: dict[str, str] = {
    "代码": "raw_code",
    "名称": "name",
    "最新价": "price",
    "涨跌额": "change",
    "涨跌幅": "pct_chg",
    "昨收": "prev_close",
    "今开": "open",
    "最高": "high",
    "最低": "low",
    "成交量": "volume",
    "成交额": "amount",
}

_NUMERIC = {"price", "change", "pct_chg", "prev_close", "open", "high", "low", "volume", "amount"}


def etf_prefix(code: str) -> str:
    """ETF 代码前缀：5 开头沪市，1 开头深市。"""
    return "sh" if str(code).startswith("5") else "sz"


class EtfAdapter:
    name = "sina_etf"
    label = "新浪ETF"
    priority = 10

    def fetch_list(self) -> pd.DataFrame:
        import akshare as ak

        raw = ak.fund_etf_category_sina(symbol="ETF基金")
        return self.transform_list(raw)

    def transform_list(self, raw: pd.DataFrame) -> pd.DataFrame:
        if raw is None or raw.empty:
            return pd.DataFrame(columns=list(ETF_COLUMNS))

        out = pd.DataFrame(index=raw.index)
        for src, dst in _LIST_MAP.items():
            if src not in raw.columns:
                out[dst] = pd.NA
                continue
            if dst in _NUMERIC:
                out[dst] = pd.to_numeric(raw[src], errors="coerce")
            else:
                out[dst] = raw[src].astype(str).str.strip()

        # 新浪返回 sh510880 形式，统一成 6 位
        out["code"] = out["raw_code"].astype(str).str[-6:]
        out = out[out["code"].str.fullmatch(r"\d{6}").fillna(False)]

        for col in ETF_COLUMNS:
            if col not in out.columns:
                out[col] = pd.NA

        out = out.drop_duplicates(subset="code", keep="first")
        return out.loc[:, list(ETF_COLUMNS)].reset_index(drop=True)

    def fetch_kline(self, code: str, days: int = 250) -> pd.DataFrame:
        import akshare as ak

        raw = ak.fund_etf_hist_sina(symbol=f"{etf_prefix(code)}{code}")
        if raw is None or raw.empty:
            raise ValueError(f"ETF {code} 历史为空")

        view = raw.copy()
        view["date"] = pd.to_datetime(view["date"], errors="coerce").dt.strftime("%Y-%m-%d")
        for col in ("open", "high", "low", "close", "volume", "amount"):
            if col in view.columns:
                view[col] = pd.to_numeric(view[col], errors="coerce")
        view = view.dropna(subset=["date", "close"]).sort_values("date")
        view = view.tail(max(1, int(days)))

        for col in ETF_KLINE_COLUMNS:
            if col not in view.columns:
                view[col] = pd.NA

        return view.loc[:, list(ETF_KLINE_COLUMNS)].reset_index(drop=True)
