"""条件选股引擎。

把「腾讯行情截面」与「东财业绩报表」按 key 关联成一张面板，
再按前端传来的条件做向量化筛选。

为什么用面板而不是逐条件查库：
全市场 5000+ 只、每只十几个因子，pandas 内存筛选是毫秒级；
若拆成 SQL 每次回表反而更慢，且行情本身就不在库里（在内存缓存中）。
"""

from __future__ import annotations

from datetime import date
from typing import Any

import pandas as pd

from ..adapters.registry import AllProvidersFailed, registry
from ..core.cache import cache
from ..store.duck import store

__all__ = ["build_panel", "screen", "FIELDS", "FIELD_MAP"]

TTL_PANEL = 60.0


def candidate_periods(today: date | None = None, n: int = 4) -> list[str]:
    """按披露节奏倒推最近几个报告期。

    今天 2026-12-01 应得到 2026-09-30（三季报）。
    """
    today = today or date.today()
    y, m = today.year, today.month
    if m >= 11:
        latest = (y, 9, 30)
    elif m >= 9:
        latest = (y, 6, 30)
    elif m >= 5:
        latest = (y, 3, 31)
    elif m >= 4:
        latest = (y - 1, 12, 31)
    else:
        latest = (y - 1, 9, 30)

    chain = [latest]
    yy, mm, _ = latest
    for _ in range(n - 1):
        if mm == 3:
            yy, mm = yy - 1, 12
        elif mm == 6:
            mm = 3
        elif mm == 9:
            mm = 6
        else:
            mm = 9
        day = 31 if (mm == 12 or mm == 3) else 30
        chain.append((yy, mm, day))
    return [f"{a}-{b:02d}-{c:02d}" for a, b, c in chain]


def resolve_period(period: str | None = None) -> str:
    if period:
        return period
    for p in candidate_periods():
        if store.has_finance(p):
            return p
    return candidate_periods()[0]

# (字段, 中文名, 单位, 分组)
FIELDS: tuple[tuple[str, str, str, str], ...] = (
    ("pct_chg", "今日涨幅", "%", "行情"),
    ("pct_chg_5d", "5日涨幅", "%", "行情"),
    ("pct_chg_20d", "20日涨幅", "%", "行情"),
    ("pct_chg_60d", "60日涨幅", "%", "行情"),
    ("pct_chg_ytd", "年初至今", "%", "行情"),
    ("turnover_rate", "换手率", "%", "行情"),
    ("volume_ratio", "量比", "", "行情"),
    ("avg_premium", "均价溢价", "%", "行情"),
    ("amount", "成交额", "元", "行情"),
    ("main_net_inflow", "主力净流入", "元", "行情"),
    ("pe_ttm", "市盈率TTM", "倍", "估值"),
    ("pb", "市净率", "倍", "估值"),
    ("total_mv", "总市值", "元", "估值"),
    ("circ_mv", "流通市值", "元", "估值"),
    ("roe", "ROE", "%", "财务"),
    ("eps", "每股收益", "元", "财务"),
    ("bps", "每股净资产", "元", "财务"),
    ("revenue", "营业总收入", "元", "财务"),
    ("revenue_yoy", "营收同比", "%", "财务"),
    ("net_profit", "净利润", "元", "财务"),
    ("net_profit_yoy", "净利同比", "%", "财务"),
    ("gross_margin", "毛利率", "%", "财务"),
    ("ocfps", "每股经营现金流", "元", "财务"),
)

FIELD_MAP = {f[0]: {"label": f[1], "unit": f[2], "group": f[3]} for f in FIELDS}
_FIN_FIELDS = {f[0] for f in FIELDS if f[3] == "财务"}


def _ensure_finance(period: str) -> pd.DataFrame:
    """财务数据优先读库，缺了才拉接口并落库。"""
    if store.has_finance(period):
        return store.load_finance(period)

    df, _ = registry.call("finance", period=period.replace("-", ""))
    store.save_finance(df, period)
    return store.load_finance(period)


def build_panel(period: str | None = None, force: bool = False) -> tuple[pd.DataFrame, dict]:
    period = resolve_period(period)
    def _build() -> dict:
        spot_df, spot_meta = _get_spot(force)
        fin_df = _ensure_finance(period)
        cols = ["key", "roe", "eps", "bps", "revenue", "revenue_yoy", "revenue_qoq",
                "net_profit", "net_profit_yoy", "net_profit_qoq", "gross_margin", "ocfps", "industry"]
        merged = spot_df.merge(fin_df[[c for c in cols if c in fin_df.columns]], on="key", how="left")
        # 全天均价溢价：现价相对成交均价(VWAP)的偏离。
        # avg_price = amount(元) / (volume(手)×100)；>0 = 全天买盘占优，
        # 是尾盘买入法的核心判据（现价站上分时均价线）。停牌 volume=0 时置空。
        try:
            px = pd.to_numeric(merged["price"], errors="coerce")
            vol = pd.to_numeric(merged["volume"], errors="coerce")
            amt = pd.to_numeric(merged["amount"], errors="coerce")
            avg_price = amt / (vol * 100)
            merged["avg_premium"] = ((px / avg_price - 1) * 100).where(avg_price > 0)
        except (KeyError, ZeroDivisionError):
            merged["avg_premium"] = pd.NA
        return {"panel": merged, "spot_meta": spot_meta, "fin_rows": len(fin_df)}

    payload, cached = cache.get_or_set(f"screen:panel:{period}", TTL_PANEL, _build, force=force)
    panel = payload["panel"]
    meta = {
        "period": period,
        "universe": len(panel),
        "with_finance": int(panel["roe"].notna().sum()) if "roe" in panel.columns else 0,
        "provider": payload["spot_meta"].get("provider"),
        "cached": cached,
    }
    return panel, meta


def _get_spot(force: bool):
    from .spot import get_spot

    return get_spot(force=force)


def _apply(panel: pd.DataFrame, flt: dict) -> pd.Series:
    field = flt.get("field")
    op = flt.get("op", "gte")
    value = flt.get("value")

    if field not in FIELD_MAP:
        raise ValueError(f"不支持的字段: {field}")
    if field not in panel.columns:
        return pd.Series(False, index=panel.index)

    series = pd.to_numeric(panel[field], errors="coerce")

    if op == "between":
        if not isinstance(value, (list, tuple)) or len(value) != 2:
            raise ValueError("between 需要两个值 [min, max]")
        low, high = float(value[0]), float(value[1])
        return series.between(low, high, inclusive="both")

    if value is None:
        raise ValueError(f"{op} 需要 value")
    v = float(value)
    if op == "gte":
        return series >= v
    if op == "lte":
        return series <= v
    if op == "gt":
        return series > v
    if op == "lt":
        return series < v
    if op == "eq":
        return series == v
    raise ValueError(f"不支持的操作符: {op}")


def screen(
    filters: list[dict] | None = None,
    sort: str = "roe",
    order: str = "desc",
    limit: int = 50,
    offset: int = 0,
    period: str | None = None,
    force: bool = False,
) -> dict[str, Any]:
    panel, meta = build_panel(period=period, force=force)

    mask = pd.Series(True, index=panel.index)
    applied: list[str] = []
    for flt in filters or []:
        mask &= _apply(panel, flt)
        applied.append(f"{flt.get('field')} {flt.get('op')} {flt.get('value')}")

    view = panel[mask].copy()
    matched = len(view)

    sort = sort if sort in FIELD_MAP else "roe"
    view = view.sort_values(sort, ascending=(order == "asc"), na_position="last")

    limit = max(1, min(int(limit), 500))
    offset = max(0, int(offset))
    page = view.iloc[offset: offset + limit]

    keep = ["key", "code", "name", "board", "price", "industry"] + [f[0] for f in FIELDS]
    keep = [c for c in dict.fromkeys(keep) if c in page.columns]

    rows = page.loc[:, keep].astype(object).where(pd.notna(page.loc[:, keep]), None).to_dict(orient="records")
    return {
        "meta": {**meta, "matched": matched, "applied": applied, "sort": sort, "order": order,
                 "returned": len(rows)},
        "rows": rows,
    }
