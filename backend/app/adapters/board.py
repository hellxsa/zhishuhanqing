"""板块（概念 / 行业）适配器。

数据源：同花顺。

选择原因（见 T-201 探测）：东财的 stock_board_concept_name_em /
stock_board_industry_cons_em 全部走 push2 节点，本机出口 IP 被长期限流；
同花顺的资金流接口返回 387 个概念、90 个行业，且同时带有涨跌幅、
资金流、公司家数与领涨股，一个接口即可支撑热力图。

单位：流入/流出/净额实测为「亿元」，统一换算成元。
    （校验：90 个行业净额合计 -962.6 亿，与全市场主力净流出量级吻合）
"""

from __future__ import annotations

import pandas as pd

from .base import BOARD_COLUMNS

__all__ = ["ThsBoardAdapter"]

# (同花顺列名, 统一字段, 缩放系数)
_MAP: tuple[tuple[str, str, float], ...] = (
    ("行业", "name", 1.0),
    ("行业-涨跌幅", "pct_chg", 1.0),
    ("行业指数", "index_value", 1.0),
    ("流入资金", "inflow", 1e8),
    ("流出资金", "outflow", 1e8),
    ("净额", "net_inflow", 1e8),
    ("公司家数", "company_count", 1.0),
    ("领涨股", "leader", 1.0),
    ("领涨股-涨跌幅", "leader_pct", 1.0),
    ("当前价", "leader_price", 1.0),
)

_NUMERIC = {"pct_chg", "index_value", "inflow", "outflow", "net_inflow",
            "company_count", "leader_pct", "leader_price"}

_KINDS = {"concept": "stock_fund_flow_concept_ths", "industry": "stock_fund_flow_industry_ths"}


class ThsBoardAdapter:
    name = "ths"
    label = "同花顺"
    priority = 10

    def fetch_board(self, kind: str = "concept") -> pd.DataFrame:
        if kind not in _KINDS:
            raise ValueError(f"未知板块类型: {kind}，可选 {list(_KINDS)}")

        import akshare as ak

        fn = getattr(ak, _KINDS[kind])
        raw = fn(symbol="即时")
        if raw is None or raw.empty:
            raise ValueError(f"同花顺 {kind} 板块返回空")
        return self.transform(raw, kind)

    def transform(self, raw: pd.DataFrame, kind: str = "concept") -> pd.DataFrame:
        out = pd.DataFrame(index=raw.index)

        for src, dst, scale in _MAP:
            if src not in raw.columns:
                out[dst] = pd.NA
                continue
            if dst in _NUMERIC:
                series = pd.to_numeric(raw[src], errors="coerce")
                out[dst] = series * scale if scale != 1.0 else series
            else:
                out[dst] = raw[src].astype(str).str.strip()

        out["kind"] = kind
        out = out.dropna(subset=["name"])
        out = out[out["name"] != ""]
        out = out.drop_duplicates(subset="name", keep="first")

        for col in BOARD_COLUMNS:
            if col not in out.columns:
                out[col] = pd.NA

        return out.loc[:, list(BOARD_COLUMNS)].reset_index(drop=True)
