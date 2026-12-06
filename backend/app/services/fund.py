"""场外基金服务。

数据源：fund_open_fund_info_em(symbol, indicator="单位净值走势")
返回 净值日期 / 单位净值 / 日增长率，单只约 1900~2400 行。

指标全部本地计算，无外部依赖。几个口径说明：
    年化波动率 = 日收益标准差 × √252
    年化收益率 = (期末/期初)^(252/交易日数) − 1
    最大回撤   = min(净值 / 历史峰值 − 1)
    夏普比率   = (年化收益 − 2%) / 年化波动，无风险利率取 2%

C 类基金注意：持有 7 天内赎回费 1.5%，短期波动会直接吃掉收益，
所以这里同时给近 1 周与近 1 月收益，让短期风险可见。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import numpy as np
import pandas as pd

from ..core.cache import cache

__all__ = ["get_fund", "get_fund_rank", "FUND_TYPES"]

TTL_FUND = 3600.0
TRADING_DAYS = 252
RISK_FREE = 0.02

# 东财支持的基金类型（ETF联接 会 KeyError，不列入）
FUND_TYPES: tuple[str, ...] = ("全部", "股票型", "混合型", "债券型", "指数型", "QDII")

_RANK_MAP: dict[str, str] = {
    "基金代码": "code",
    "基金简称": "name",
    "日期": "date",
    "单位净值": "nav",
    "累计净值": "acc_nav",
    "日增长率": "daily",
    "近1周": "w1",
    "近1月": "m1",
    "近3月": "m3",
    "近6月": "m6",
    "近1年": "y1",
    "近2年": "y2",
    "近3年": "y3",
    "今年来": "ytd",
    "成立来": "since",
    "手续费": "fee",
}

_RANK_NUMERIC = {"nav", "acc_nav", "daily", "w1", "m1", "m3", "m6", "y1", "y2", "y3", "ytd", "since"}
_RANK_SORTABLE = {"daily", "w1", "m1", "m3", "m6", "y1", "y2", "y3", "ytd", "since", "nav"}


def _records(df: pd.DataFrame) -> list[dict]:
    if df.empty:
        return []
    return df.astype(object).where(pd.notna(df), None).to_dict(orient="records")


def _stage_return(nav: pd.Series, days: int) -> float | None:
    if len(nav) <= days:
        return None
    start, end = nav.iloc[-days - 1], nav.iloc[-1]
    if start == 0:
        return None
    return round((end / start - 1) * 100, 2)


def _metrics(nav: pd.Series) -> dict:
    if len(nav) < 30:
        return {}

    daily = nav.pct_change().dropna()
    total_days = len(nav)

    annual_return = (nav.iloc[-1] / nav.iloc[0]) ** (TRADING_DAYS / max(total_days, 1)) - 1
    volatility = float(daily.std() * np.sqrt(TRADING_DAYS))
    running_max = nav.cummax()
    drawdown = nav / running_max - 1
    max_dd = float(drawdown.min())
    sharpe = (annual_return - RISK_FREE) / volatility if volatility > 0 else None

    return {
        "annual_return": round(annual_return * 100, 2),
        "volatility": round(volatility * 100, 2),
        "max_drawdown": round(max_dd * 100, 2),
        "sharpe": round(sharpe, 2) if sharpe is not None else None,
        "trading_days": total_days,
        "start_date": str(nav.index[0]),
        "end_date": str(nav.index[-1]),
    }


def get_fund(code: str, days: int = 365, force: bool = False) -> dict[str, Any]:
    code = str(code).strip()[-6:]
    if not code.isdigit() or len(code) != 6:
        raise ValueError(f"基金代码应为 6 位数字，收到 {code!r}")

    days = max(30, min(int(days), 5000))
    key = f"fund:nav:{code}"

    def _fetch() -> dict:
        import akshare as ak

        df = ak.fund_open_fund_info_em(symbol=code, indicator="单位净值走势")
        if df is None or df.empty:
            raise ValueError(f"基金 {code} 无净值数据")
        view = df.copy()
        view["净值日期"] = pd.to_datetime(view["净值日期"], errors="coerce")
        view["单位净值"] = pd.to_numeric(view["单位净值"], errors="coerce")
        view = view.dropna(subset=["净值日期", "单位净值"]).sort_values("净值日期")
        return {"df": view}

    try:
        payload, cached = cache.get_or_set(key, TTL_FUND, _fetch, force=force)
    except ValueError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"基金 {code} 净值获取失败: {exc}") from exc

    df = payload["df"]
    nav_all = df.set_index("净值日期")["单位净值"]
    metrics = _metrics(nav_all)

    recent = df.tail(days)
    nav_recent = recent.set_index("净值日期")["单位净值"]

    stages = {
        "1w": _stage_return(nav_all, 5),
        "1m": _stage_return(nav_all, 21),
        "3m": _stage_return(nav_all, 63),
        "6m": _stage_return(nav_all, 126),
        "1y": _stage_return(nav_all, 252),
        "ytd": None,
    }
    try:
        year_start = nav_all[nav_all.index >= f"{datetime.now().year}-01-01"]
        if len(year_start) > 1 and year_start.iloc[0]:
            stages["ytd"] = round((nav_all.iloc[-1] / year_start.iloc[0] - 1) * 100, 2)
    except Exception:  # noqa: BLE001
        pass

    return {
        "meta": {
            "code": code,
            "cached": cached,
            "points": len(df),
            "fetched_at": datetime.now().isoformat(timespec="seconds"),
            "note": "年化收益/波动按 252 交易日折算；夏普无风险利率 2%",
        },
        "latest": {
            "date": nav_recent.index[-1].strftime("%Y-%m-%d"),
            "nav": round(float(nav_recent.iloc[-1]), 4),
            "daily_chg": round(float(nav_recent.pct_change().iloc[-1] * 100), 2)
            if len(nav_recent) > 1 else None,
        },
        "stages": stages,
        "metrics": metrics,
        "series": [
            {"date": idx.strftime("%Y-%m-%d"), "nav": round(float(val), 4)}
            for idx, val in nav_recent.items()
        ],
    }


def get_fund_rank(
    fund_type: str = "全部",
    sort: str = "y1",
    order: str = "desc",
    q: str | None = None,
    share: str = "全部",
    limit: int = 100,
    offset: int = 0,
    force: bool = False,
    export_all: bool = False,
) -> dict[str, Any]:
    """场外基金排行。

    注意：东财这个接口**不提供基金规模**，所以做不了「规模 > 1 亿」这类筛选；
    也没有经理信息。可用的维度只有：类型、阶段收益、份额类别（A/C）、关键词。
    """
    if fund_type not in FUND_TYPES:
        fund_type = "全部"

    def _fetch() -> pd.DataFrame:
        import akshare as ak

        raw = ak.fund_open_fund_rank_em(symbol=fund_type)
        if raw is None or raw.empty:
            return pd.DataFrame()
        out = pd.DataFrame(index=raw.index)
        for src, dst in _RANK_MAP.items():
            if src not in raw.columns:
                out[dst] = pd.NA
            elif dst in _RANK_NUMERIC:
                out[dst] = pd.to_numeric(raw[src], errors="coerce")
            else:
                out[dst] = raw[src].astype(str).str.strip()
        out["code"] = out["code"].astype(str).str.zfill(6)
        out["fee"] = raw["手续费"].astype(str).str.strip() if "手续费" in raw.columns else pd.NA
        return out

    df, cached = cache.get_or_set(f"fund:rank:{fund_type}", TTL_FUND, _fetch, force=force)
    total = len(df)
    view = df

    if share and share.upper() in ("A", "C", "E"):
        letter = share.upper()
        view = view[view["name"].astype(str).str.rstrip().str.endswith(letter)]
    if q:
        needle = str(q).strip()
        if needle:
            view = view[
                view["code"].astype(str).str.contains(needle, na=False)
                | view["name"].astype(str).str.contains(needle, na=False)
            ]

    matched = len(view)
    sort = sort if sort in _RANK_SORTABLE else "y1"
    view = view.sort_values(sort, ascending=(order == "asc"), na_position="last")

    limit = 30000 if export_all else max(1, min(int(limit), 500))
    offset = max(0, int(offset))
    page = view.iloc[offset: offset + limit]

    cols = ["code", "name", "date", "nav", "acc_nav", "daily", "w1", "m1",
            "m3", "m6", "y1", "y2", "y3", "ytd", "since", "fee"]
    keep = [c for c in cols if c in page.columns]
    rows = page.loc[:, keep].astype(object).where(pd.notna(page.loc[:, keep]), None).to_dict(orient="records")

    return {
        "meta": {
            "type": fund_type,
            "sort": sort,
            "order": order,
            "share": share,
            "total": total,
            "matched": matched,
            "returned": len(rows),
            "cached": cached,
            "note": "该数据源不提供基金规模与经理信息，无法按规模筛选",
            "fetched_at": datetime.now().isoformat(timespec="seconds"),
        },
        "rows": rows,
    }
