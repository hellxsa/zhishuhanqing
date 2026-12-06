"""涨停池 / 炸板池适配器。

数据源：东方财富 stock_zt_pool_em / stock_zt_pool_zbgc_em。
这两个接口走的是非 push2 节点，在本机限流环境下依然可用（见 T-201）。

单位：成交额、流通市值、封板资金均为「元」，换手率为百分比数值。
校验：常山北明 成交额 2.72 亿 / 流通市值 293.95 亿 = 0.926%，与接口换手率一致。
"""

from __future__ import annotations

import pandas as pd

from .base import LIMITUP_COLUMNS

__all__ = ["LimitUpAdapter"]

_MAP: tuple[tuple[str, str], ...] = (
    ("代码", "code"),
    ("名称", "name"),
    ("最新价", "price"),
    ("涨跌幅", "pct_chg"),
    ("成交额", "amount"),
    ("流通市值", "circ_mv"),
    ("换手率", "turnover_rate"),
    ("封板资金", "seal_amount"),
    ("首次封板时间", "first_seal_time"),
    ("最后封板时间", "last_seal_time"),
    ("炸板次数", "break_count"),
    ("连板数", "boards"),
    ("涨停统计", "stat"),
    ("所属行业", "industry"),
)

_NUMERIC = {"price", "amount", "circ_mv", "turnover_rate", "seal_amount", "break_count", "boards"}


class LimitUpAdapter:
    name = "em_zt"
    label = "东财涨停池"
    priority = 10

    def fetch_limit_up(self, date: str) -> pd.DataFrame:
        import akshare as ak

        raw = ak.stock_zt_pool_em(date=date)
        return self.transform(raw)

    def fetch_broken(self, date: str) -> pd.DataFrame:
        import akshare as ak

        raw = ak.stock_zt_pool_zbgc_em(date=date)
        return self.transform(raw)

    def transform(self, raw: pd.DataFrame) -> pd.DataFrame:
        if raw is None or raw.empty:
            return pd.DataFrame(columns=list(LIMITUP_COLUMNS))

        out = pd.DataFrame(index=raw.index)
        for src, dst in _MAP:
            if src not in raw.columns:
                out[dst] = pd.NA
                continue
            if dst in _NUMERIC:
                out[dst] = pd.to_numeric(raw[src], errors="coerce")
            else:
                out[dst] = raw[src].astype(str).str.strip()

        # 代码补齐 6 位并统一为字符串
        out["code"] = out["code"].astype(str).str.zfill(6)

        # 封板时间 092500 -> 09:25:00，便于前端直接展示
        for col in ("first_seal_time", "last_seal_time"):
            if col in out.columns:
                out[col] = out[col].astype(str).str.extract(r"^(\d{2})(\d{2})(\d{2})$") \
                    .apply(lambda s: f"{s[0]}:{s[1]}:{s[2]}" if s.notna().all() else None, axis=1)

        for col in LIMITUP_COLUMNS:
            if col not in out.columns:
                out[col] = pd.NA

        return out.loc[:, list(LIMITUP_COLUMNS)].reset_index(drop=True)
