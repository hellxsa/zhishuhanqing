"""全市场快照服务。

职责：调用适配器拿数、按交易时段决定缓存时长、做排序过滤分页、
以及自选股与市场概览的派生计算。
"""

from __future__ import annotations

import time
from datetime import datetime
from typing import Any

import pandas as pd

from ..adapters.registry import AllProvidersFailed, registry
from ..core.cache import cache
from ..core.calendar import is_trading_time, market_phase
from ..core.code import InvalidCodeError, normalize
from ..core.config import TTL_SPOT, TTL_SPOT_OFFHOURS
from ..store.duck import store

__all__ = [
    "get_spot", "query_spot", "watchlist_quotes", "market_summary", "add_watch", "remove_watch",
]

_SORTABLE = {
    "price", "pct_chg", "amount", "volume", "turnover_rate", "volume_ratio",
    "pe_ttm", "pb", "total_mv", "circ_mv", "main_net_inflow", "pct_chg_5d",
    "pct_chg_20d", "pct_chg_60d", "pct_chg_ytd", "amplitude", "speed",
    # 关联财务后才可排序
    "roe", "eps", "revenue_yoy", "net_profit_yoy", "gross_margin",
}

# 需要从财务表 join 的字段
_FIN_FIELDS = ("roe", "eps", "revenue_yoy", "net_profit_yoy", "gross_margin", "industry")

# 各板块涨停阈值（百分点）
_LIMIT_BY_BOARD = {"主板": 9.8, "创业板": 19.8, "科创板": 19.8, "北交所": 29.8}


def _ttl() -> float:
    return TTL_SPOT if is_trading_time() else TTL_SPOT_OFFHOURS


def get_spot(force: bool = False) -> tuple[pd.DataFrame, dict[str, Any]]:
    """取全市场快照，返回 (DataFrame, meta)。"""
    ttl = _ttl()

    def _fetch() -> dict[str, Any]:
        df, provider = registry.call("spot")
        return {"df": df, "provider": provider, "fetched_at": datetime.now().isoformat(timespec="seconds")}

    payload, cached = cache.get_or_set("spot:all", ttl, _fetch, force=force)
    meta = {
        "provider": payload["provider"],
        "fetched_at": payload["fetched_at"],
        "cached": cached,
        "ttl": ttl,
        "phase": market_phase(),
    }
    return payload["df"], meta


def _records(df: pd.DataFrame) -> list[dict]:
    """转 JSON 安全的记录列表（NaN -> None）。"""
    if df.empty:
        return []
    safe = df.astype(object).where(pd.notna(df), None)
    return safe.to_dict(orient="records")


def _attach_finance(df: pd.DataFrame) -> pd.DataFrame:
    """关联财务字段（ROE / 行业等），用于表格列自定义与按 ROE 排序。"""
    from .screener import _ensure_finance, resolve_period

    try:
        fin = _ensure_finance(resolve_period())
    except Exception:  # noqa: BLE001 - 财务不可用时不影响行情展示
        return df
    if fin.empty:
        return df

    cols = ["key"] + [c for c in _FIN_FIELDS if c in fin.columns]
    merged = df.merge(fin[cols], on="key", how="left", suffixes=("", "_fin"))
    # 名称已被行情占用，避免 finance 的 name 覆盖
    if "name_fin" in merged.columns:
        merged = merged.drop(columns=["name_fin"])
    return merged


def query_spot(
    sort: str = "amount",
    order: str = "desc",
    limit: int = 50,
    offset: int = 0,
    market: str | None = None,
    board: str | None = None,
    q: str | None = None,
    force: bool = False,
    with_finance: bool = False,
    export_all: bool = False,
) -> dict[str, Any]:
    df, meta = get_spot(force=force)
    if with_finance:
        df = _attach_finance(df)
    view = df

    if market:
        view = view[view["market"] == market.upper()]
    if board:
        view = view[view["board"] == board]
    if q:
        needle = q.strip()
        if needle:
            mask = (
                view["code"].astype(str).str.contains(needle, na=False)
                | view["name"].astype(str).str.contains(needle, na=False)
            )
            view = view[mask]

    total = len(view)

    if sort not in _SORTABLE:
        sort = "amount"
    ascending = order.lower() == "asc"
    view = view.sort_values(sort, ascending=ascending, na_position="last")

    limit = 20000 if export_all else max(1, min(int(limit), 500))
    offset = max(0, int(offset))
    page = view.iloc[offset: offset + limit]

    meta.update({"total": total, "sort": sort, "order": "asc" if ascending else "desc"})
    return {"meta": meta, "rows": _records(page)}


def watchlist_quotes(force: bool = False, group: str | None = None) -> dict[str, Any]:
    """自选股行情：拉一次全市场截面再取交集，与自选数量的多少无关。

    group 为 None 时返回全部分组，rows 里带 grp 字段。
    """
    watches = store.watchlist(group)
    keys = [w["key"] for w in watches]
    grp_map = {w["key"]: w.get("grp") or "观察池" for w in watches}
    df, meta = get_spot(force=force)
    if not keys:
        return {"meta": {**meta, "total": 0}, "rows": []}

    view = df[df["key"].isin(keys)].copy()
    order_map = {k: i for i, k in enumerate(keys)}
    view["_order"] = view["key"].map(order_map)
    view = view.sort_values("_order").drop(columns="_order")
    view["grp"] = view["key"].map(grp_map)

    missing = [k for k in keys if k not in set(view["key"])]
    meta.update({"total": len(view), "missing": missing,
                 "group": group or "全部", "groups": ["红利池", "动量池", "观察池"]})
    return {"meta": meta, "rows": _records(view)}


def market_summary(force: bool = False) -> dict[str, Any]:
    df, meta = get_spot(force=force)
    if df.empty:
        return {"meta": meta, "summary": {}}

    pct = pd.to_numeric(df["pct_chg"], errors="coerce")
    threshold = df["board"].map(_LIMIT_BY_BOARD).fillna(9.8)

    limit_up = int(((pct >= threshold) & (pct > 0)).sum())
    limit_down = int(((pct <= -threshold) & (pct < 0)).sum())

    by_board = (
        df.assign(pct=pct)
        .groupby("board")
        .agg(count=("key", "size"), pct_median=("pct", "median"), amount=("amount", "sum"))
        .reset_index()
    )

    summary = {
        "count": int(len(df)),
        "up": int((pct > 0).sum()),
        "down": int((pct < 0).sum()),
        "flat": int((pct == 0).sum()),
        "limit_up": limit_up,
        "limit_down": limit_down,
        "amount_total": float(pd.to_numeric(df["amount"], errors="coerce").sum()),
        "pct_median": float(pct.median()) if pct.notna().any() else None,
        "main_net_inflow_total": float(pd.to_numeric(df["main_net_inflow"], errors="coerce").sum()),
        "by_board": _records(by_board),
    }
    return {"meta": meta, "summary": summary}


_RANK_COLS = ("key", "code", "name", "board", "price", "pct_chg", "main_net_inflow", "amount")


def rankings(limit: int = 20, force: bool = False) -> dict[str, Any]:
    """四类榜单基于全市场排序，而不是成交额前 N 名再排序。"""
    df, meta = get_spot(force=force)
    limit = max(1, min(int(limit), 100))

    def top(col: str, ascending: bool) -> list[dict]:
        view = df.dropna(subset=[col]).sort_values(col, ascending=ascending).head(limit)
        return _records(view.loc[:, [c for c in _RANK_COLS if c in view.columns]])

    return {
        "meta": {**meta, "limit": limit},
        "gain": top("pct_chg", False),
        "lose": top("pct_chg", True),
        "flow": top("main_net_inflow", False),
        "turnover": top("amount", False),
    }


def add_watch(raw_code: str, group: str = "观察池") -> dict:
    sec = normalize(raw_code)
    df, _ = get_spot()
    hit = df[df["key"] == sec.key]
    name = str(hit["name"].iloc[0]) if not hit.empty else ""
    store.add_watch(sec.key, name, group)
    cache.invalidate("watchlist")
    return {"key": sec.key, "name": name, "group": group}


def remove_watch(raw_key: str) -> dict:
    key = raw_key if "." in raw_key else normalize(raw_key).key
    store.remove_watch(key)
    cache.invalidate("watchlist")
    return {"key": key, "removed": True}


WATCH_GROUPS = ("红利池", "动量池", "观察池")


def set_watch_group(raw_key: str, group: str) -> dict:
    if group not in WATCH_GROUPS:
        raise ValueError(f"group 必须是 {list(WATCH_GROUPS)}")
    key = raw_key if "." in raw_key else normalize(raw_key).key
    if not store.set_watch_group(key, group):
        raise ValueError(f"{key} 不在自选列表中，请先添加")
    cache.invalidate("watchlist")
    return {"key": key, "group": group}
