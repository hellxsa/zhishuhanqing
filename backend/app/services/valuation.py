"""估值服务。

两条路线，因为数据可得性差别很大：

1. 指数：stock_index_pe_lg 提供**月频、20 年**历史的 PE，
   可以直接算时间序列分位，这是长线仓位决策最可靠的锚。
   注意：只支持沪深300 / 上证50 / 中证500，创业板指与科创50 会 KeyError。

2. 个股：没有全市场 PE 历史（个股估值接口只有百度单只、且走 push2 受限），
   退化为**横向对比**——当前 PE 在全市场与同行业中的百分位排名，
   以及相对行业中位数的溢价。这不是时间分位，解读时要区分。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pandas as pd

from ..core.cache import cache
from ..core.code import normalize

__all__ = ["get_index_valuation", "get_industry_valuation", "get_stock_valuation",
           "get_pe_distribution", "get_history_dates", "SUPPORTED_INDEXES"]


def get_history_dates(limit: int = 60) -> list[str]:
    """fact_spot 已积累的快照日期（供前端回放选择器）。"""
    from ..store.duck import store

    return [str(d) for d in store.spot_dates(limit=limit)]

TTL_INDEX = 21600.0   # 月频数据，6 小时足够
TTL_INDUSTRY = 600.0

# 常用指数代码 -> 乐咕接口接受的名称
SUPPORTED_INDEXES: dict[str, str] = {
    "沪深300": "沪深300", "000300": "沪深300", "sh000300": "沪深300",
    "上证50": "上证50", "000016": "上证50", "sh000016": "上证50",
    "中证500": "中证500", "000905": "中证500", "sh000905": "中证500",
}


def _percentile(series: pd.Series, value: float) -> float | None:
    clean = series.dropna()
    if clean.empty or value is None:
        return None
    return round(float((clean <= value).mean() * 100), 2)


def _zone(pe_pct: float | None) -> str:
    if pe_pct is None:
        return "未知"
    if pe_pct < 20:
        return "低估"
    if pe_pct < 40:
        return "偏低"
    if pe_pct <= 60:
        return "合理"
    if pe_pct < 80:
        return "偏高"
    return "高估"


def get_index_valuation(symbol: str = "沪深300", force: bool = False) -> dict[str, Any]:
    key_raw = str(symbol).strip()
    target = SUPPORTED_INDEXES.get(key_raw) or SUPPORTED_INDEXES.get(key_raw.lower())
    if not target:
        raise ValueError(
            f"不支持的指数: {symbol}，可选 {sorted(set(SUPPORTED_INDEXES.values()))}"
        )

    def _fetch() -> dict:
        import akshare as ak

        df = ak.stock_index_pe_lg(symbol=target)
        if df is None or df.empty:
            raise ValueError(f"{target} 估值数据为空")
        view = df.copy()
        view["date"] = pd.to_datetime(view["日期"], errors="coerce")
        for col in ("滚动市盈率", "静态市盈率", "等权滚动市盈率", "滚动市盈率中位数"):
            if col in view.columns:
                view[col] = pd.to_numeric(view[col], errors="coerce")
        view = view.dropna(subset=["date"]).sort_values("date")
        return {"df": view}

    payload, cached = cache.get_or_set(f"valuation:index:{target}", TTL_INDEX, _fetch, force=force)
    df = payload["df"]

    latest = df.iloc[-1]
    pe_col = "滚动市盈率" if "滚动市盈率" in df.columns else "静态市盈率"
    current_pe = float(latest[pe_col]) if pd.notna(latest[pe_col]) else None

    last_date = latest["date"]
    windows = {
        "all": df,
        "y10": df[df["date"] >= last_date - pd.Timedelta(days=365 * 10)],
        "y5": df[df["date"] >= last_date - pd.Timedelta(days=365 * 5)],
    }
    percentiles = {k: _percentile(v[pe_col], current_pe) for k, v in windows.items()}

    series = [
        {"date": r["date"].strftime("%Y-%m-%d"), "pe": None if pd.isna(r[pe_col]) else round(float(r[pe_col]), 2)}
        for _, r in df.iterrows()
    ]

    return {
        "meta": {
            "index": target,
            "cached": cached,
            "points": len(df),
            "range": [df["date"].iloc[0].strftime("%Y-%m-%d"), last_date.strftime("%Y-%m-%d")],
            "frequency": "monthly",
            "fetched_at": datetime.now().isoformat(timespec="seconds"),
        },
        "current": {
            "date": last_date.strftime("%Y-%m-%d"),
            "pe_ttm": current_pe,
            "pe_static": float(latest["静态市盈率"]) if "静态市盈率" in df.columns and pd.notna(latest["静态市盈率"]) else None,
            "pe_equal_weight": float(latest["等权滚动市盈率"]) if "等权滚动市盈率" in df.columns and pd.notna(latest["等权滚动市盈率"]) else None,
            "pe_median": float(latest["滚动市盈率中位数"]) if "滚动市盈率中位数" in df.columns and pd.notna(latest["滚动市盈率中位数"]) else None,
        },
        "percentiles": percentiles,
        "zone": _zone(percentiles.get("all")),
        "series": series,
    }


def _panel_df(trade_date=None) -> pd.DataFrame:
    """回放模式：给 trade_date 时用 fact_spot 历史截面 + 最新财务 join；
    实时模式（默认）走 screener 面板。

    口径注意：历史截面的 pe_ttm/pb 是**当时**的估值（快照落库时的行情快照），
    industry/roe 是最新报告期财务——行业分类变化慢，回放场景可接受。
    """
    if trade_date is None:
        from .screener import build_panel

        panel, _ = build_panel()
        return panel

    from ..store.duck import store

    spot = store.load_spot(trade_date)
    if spot.empty:
        return pd.DataFrame()
    # 历史快照缺 industry/roe，从财务表补
    try:
        fin = store.load_finance()
        fin_cols = fin[["key", "industry", "roe"]] if not fin.empty else pd.DataFrame(columns=["key", "industry", "roe"])
        spot = spot.merge(fin_cols, on="key", how="left")
    except Exception:  # noqa: BLE001 - 财务缺失时行业为空，PE 分布仍可用
        if "industry" not in spot.columns:
            spot["industry"] = None
    return spot


def get_industry_valuation(min_count: int = 5, force: bool = False, trade_date=None) -> dict[str, Any]:
    """行业估值排行。剔除 PE<=0（亏损）样本后再取中位数，否则中位数失真。

    trade_date 给定时进入回放模式：用当日快照的估值算当时的中位数。
    """

    def _fetch() -> list[dict]:
        panel = _panel_df(trade_date)
        df = panel.dropna(subset=["industry", "pe_ttm"])
        df = df[df["pe_ttm"] > 0]
        if df.empty:
            return []

        rows: list[dict] = []
        for name, group in df.groupby("industry"):
            if len(group) < min_count:
                continue
            pb = group["pb"].dropna()
            pb = pb[pb > 0]
            rows.append({
                "industry": name,
                "count": int(len(group)),
                "pe_median": round(float(group["pe_ttm"].median()), 2),
                "pb_median": round(float(pb.median()), 2) if not pb.empty else None,
                "total_mv": float(group["total_mv"].sum()),
                "pct_chg_median": round(float(group["pct_chg"].median()), 2)
                if "pct_chg" in group.columns and group["pct_chg"].notna().any() else None,
            })
        rows.sort(key=lambda r: r["pe_median"])
        return rows

    cache_key = "valuation:industry" if trade_date is None else f"valuation:industry:{trade_date}"
    data, cached = cache.get_or_set(cache_key, TTL_INDUSTRY, _fetch, force=force)
    return {
        "meta": {
            "cached": cached,
            "industries": len(data),
            "min_count": min_count,
            "trade_date": str(trade_date) if trade_date else None,
            "note": "已剔除 PE<=0 的亏损样本；个股无历史时间分位，此为横向对比",
            "fetched_at": datetime.now().isoformat(timespec="seconds"),
        },
        "rows": data,
    }


def get_stock_valuation(raw_code: str, force: bool = False) -> dict[str, Any]:
    from ..store.duck import store

    sec = normalize(raw_code)

    def _fetch() -> dict:
        panel = _panel_df()
        hit = panel[panel["key"] == sec.key]
        if hit.empty:
            return {}
        row = hit.iloc[0]
        pe = row.get("pe_ttm")
        pb = row.get("pb")
        industry = row.get("industry")

        valid = panel.dropna(subset=["pe_ttm"])
        valid = valid[valid["pe_ttm"] > 0]

        market_pct = None
        if pe is not None and pd.notna(pe) and pe > 0 and not valid.empty:
            market_pct = _percentile(valid["pe_ttm"], float(pe))

        industry_pct = None
        industry_median = None
        premium = None
        industry_count = 0
        if industry and pd.notna(industry):
            sub = valid[valid["industry"] == industry]
            industry_count = int(len(sub))
            if not sub.empty:
                industry_median = round(float(sub["pe_ttm"].median()), 2)
                if pe is not None and pd.notna(pe) and pe > 0:
                    industry_pct = _percentile(sub["pe_ttm"], float(pe))
                    if industry_median:
                        premium = round(float(pe) / industry_median - 1, 4)

        return {
            "pe_ttm": None if pe is None or pd.isna(pe) else round(float(pe), 2),
            "pb": None if pb is None or pd.isna(pb) else round(float(pb), 2),
            "industry": str(industry) if industry and pd.notna(industry) else None,
            "market_percentile": market_pct,
            "industry_percentile": industry_pct,
            "industry_median_pe": industry_median,
            "industry_count": industry_count,
            "premium_vs_industry": premium,
            "zone": _zone(market_pct),
        }

    data, cached = cache.get_or_set(f"valuation:stock:{sec.key}", TTL_INDUSTRY, _fetch, force=force)
    return {
        "meta": {
            "key": sec.key,
            "name": store.stock_name(sec.key),
            "cached": cached,
            "note": "分位为横向（全市场/同行业当前 PE 排名），非时间序列分位",
            "fetched_at": datetime.now().isoformat(timespec="seconds"),
        },
        **data,
    }


# (标签, 下界, 上界)；None 表示无下界/无上界
_PE_BUCKETS: tuple[tuple[str, float | None, float | None], ...] = (
    ("亏损", None, 0),
    ("0-10", 0, 10),
    ("10-20", 10, 20),
    ("20-30", 20, 30),
    ("30-40", 30, 40),
    ("40-50", 40, 50),
    ("50-70", 50, 70),
    ("70-100", 70, 100),
    ("100+", 100, None),
)


def get_pe_distribution(min_count: int = 0, force: bool = False, trade_date=None) -> dict[str, Any]:
    """全市场 PE 分布。

    亏损（PE <= 0 或缺失）单独成桶：它不代表"极度低估"，
    用同样的绿色会误导，所以桶标签与颜色都单独处理。
    trade_date 给定时用当日快照回放。
    """

    def _fetch() -> dict:
        panel = _panel_df(trade_date)
        if panel.empty or "pe_ttm" not in panel.columns:
            return {}

        pe = pd.to_numeric(panel["pe_ttm"], errors="coerce")
        loss = int((pe <= 0).sum() + pe.isna().sum())
        valid = pe[pe > 0]

        buckets: list[dict] = []
        for label, low, high in _PE_BUCKETS:
            if low is None:
                count = loss
            elif high is None:
                count = int((valid >= low).sum())
            else:
                count = int(((valid >= low) & (valid < high)).sum())
            buckets.append({"label": label, "count": count})

        total = sum(b["count"] for b in buckets) or 1
        for b in buckets:
            b["pct"] = round(b["count"] / total * 100, 2)

        stats = {
            "universe": int(len(panel)),
            "valid": int(valid.count()),
            "loss_making": loss,
            "median": round(float(valid.median()), 2) if not valid.empty else None,
            "mean": round(float(valid.mean()), 2) if not valid.empty else None,
            "p25": round(float(valid.quantile(0.25)), 2) if not valid.empty else None,
            "p75": round(float(valid.quantile(0.75)), 2) if not valid.empty else None,
            "p90": round(float(valid.quantile(0.90)), 2) if not valid.empty else None,
        }
        return {"buckets": buckets, "stats": stats}

    cache_key = "valuation:pe_dist" if trade_date is None else f"valuation:pe_dist:{trade_date}"
    data, cached = cache.get_or_set(cache_key, TTL_INDUSTRY, _fetch, force=force)
    return {
        "meta": {
            "cached": cached,
            "note": "亏损股（PE<=0 或缺失）单独成桶，不计入低估",
            "fetched_at": datetime.now().isoformat(timespec="seconds"),
        },
        **data,
    }
