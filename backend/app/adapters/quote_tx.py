"""腾讯财经全市场快照适配器。

腾讯接口 ``stock_zh_a_spot_tx`` 一次返回 5581 只 A 股 / 28 个字段，
是当前环境下唯一稳定的全市场实时源（东财 push2 长期限流）。

单位为实测反推结果，勿随意改动：
    turnover 万元、volume 手、ltsz/zsz 亿元、zljlr/zllr/zllc 万元
验证方式：turnover*1e4/(volume*100) 与 price 的中位比值 = 1.005
"""

from __future__ import annotations

import pandas as pd

from ..core.code import normalize
from .base import BOARD_BY_TYPE, SPOT_COLUMNS

__all__ = ["TxQuoteAdapter"]


# (腾讯字段, 统一字段, 缩放系数)
_NUMERIC_MAP: tuple[tuple[str, str, float], ...] = (
    ("zxj", "price", 1.0),
    ("zd", "change", 1.0),
    ("zdf", "pct_chg", 1.0),
    ("zf", "amplitude", 1.0),
    ("speed", "speed", 1.0),
    ("volume", "volume", 1.0),
    ("turnover", "amount", 1e4),
    ("hsl", "turnover_rate", 1.0),
    ("lb", "volume_ratio", 1.0),
    ("pe_ttm", "pe_ttm", 1.0),
    ("pn", "pb", 1.0),
    ("zsz", "total_mv", 1e8),
    ("ltsz", "circ_mv", 1e8),
    ("zljlr", "main_net_inflow", 1e4),
    ("zllr", "main_inflow", 1e4),
    ("zllc", "main_outflow", 1e4),
    ("zdf_d5", "pct_chg_5d", 1.0),
    ("zdf_d10", "pct_chg_10d", 1.0),
    ("zdf_d20", "pct_chg_20d", 1.0),
    ("zdf_d60", "pct_chg_60d", 1.0),
    ("zdf_w52", "pct_chg_52w", 1.0),
    ("zdf_y", "pct_chg_ytd", 1.0),
)

_REQUIRED = ("code", "name", "zxj", "zdf")


class TxQuoteAdapter:
    """腾讯全市场快照。"""

    name = "tx"
    label = "腾讯财经"
    priority = 10  # 数字越小优先级越高

    def fetch_spot(self) -> pd.DataFrame:
        import akshare as ak

        raw = ak.stock_zh_a_spot_tx()
        return self.transform(raw)

    def transform(self, raw: pd.DataFrame) -> pd.DataFrame:
        missing = [c for c in _REQUIRED if c not in raw.columns]
        if missing:
            raise ValueError(f"腾讯快照缺少必需列: {missing}")

        out = pd.DataFrame(index=raw.index)

        # ---- 代码与市场 ----
        prefixed = raw["code"].astype(str).str.strip().str.lower()
        out["market"] = prefixed.str[:2].str.upper()
        out["code"] = prefixed.str[2:]

        # 剔除格式异常的行（长度非 6 或非纯数字）
        valid = out["code"].str.fullmatch(r"\d{6}").fillna(False) & out["market"].isin(["SH", "SZ", "BJ"])
        if not valid.all():
            out = out[valid]
            raw = raw[valid]

        out["key"] = out["code"] + "." + out["market"]
        out["name"] = raw["name"].astype(str).str.strip()

        # ---- 板块 ----
        board = raw.get("stock_type", pd.Series([""] * len(raw), index=raw.index)).map(BOARD_BY_TYPE)
        board = board.fillna("主板")
        out["board"] = board.where(out["market"] != "BJ", "北交所")
        out["status"] = raw.get("state", pd.Series([""] * len(raw), index=raw.index)).astype(str)

        # ---- 数值字段 ----
        for src, dst, scale in _NUMERIC_MAP:
            if src in raw.columns:
                series = pd.to_numeric(raw[src], errors="coerce")
                out[dst] = series * scale if scale != 1.0 else series
            else:
                out[dst] = pd.NA

        # 5 日主力净流入由流入-流出推得
        if "zllr_d5" in raw.columns and "zllc_d5" in raw.columns:
            inflow_5d = pd.to_numeric(raw["zllr_d5"], errors="coerce")
            outflow_5d = pd.to_numeric(raw["zllc_d5"], errors="coerce")
            out["main_net_inflow_5d"] = (inflow_5d - outflow_5d) * 1e4
        else:
            out["main_net_inflow_5d"] = pd.NA

        # 腾讯不提供昨收，用最新价-涨跌额还原
        out["prev_close"] = out["price"] - out["change"]

        out = out.drop_duplicates(subset="key", keep="first")

        for col in SPOT_COLUMNS:
            if col not in out.columns:
                out[col] = pd.NA

        return out.loc[:, list(SPOT_COLUMNS)].reset_index(drop=True)

    # 单只代码的格式化仍走统一入口，供服务层复用
    @staticmethod
    def normalize_code(raw: str):
        return normalize(raw)
