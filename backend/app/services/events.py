"""个股事件与资金服务。

聚合研报、公告、龙虎榜、分红、资金快照五个区块。
四类数据缓存时长不同（研报/公告 1 小时、龙虎榜 30 分钟、分红 1 天），
所以分别走缓存再拼装，而不是整体缓存——否则分红一变就要重拉研报。

资金维度只做快照：个股资金流历史 stock_fund_flow_individual_hist_em 走 push2，
本机不可用，改用行情截面的当日与 5 日主力净流入。
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

import pandas as pd

from ..core.cache import cache
from ..core.code import normalize

__all__ = ["get_events"]

TTL_RESEARCH = 3600.0
TTL_NOTICE = 3600.0
TTL_LHB = 1800.0
TTL_DIVIDEND = 86400.0


def _records(df: pd.DataFrame, limit: int, mapping: dict[str, str] | None = None) -> list[dict]:
    if df is None or df.empty:
        return []
    view = df.copy()
    if mapping:
        view = view.rename(columns={k: v for k, v in mapping.items() if k in view.columns})
    view = view.head(limit)
    return view.astype(object).where(pd.notna(view), None).to_dict(orient="records")


def _research(sec) -> list[dict]:
    def _fetch() -> list[dict]:
        import akshare as ak

        df = ak.stock_research_report_em(symbol=sec.to_em())
        cols = ["报告名称", "东财评级", "机构", "日期", "行业", "报告PDF链接"]
        view = df[[c for c in cols if c in df.columns]].copy() if df is not None and not df.empty else pd.DataFrame()
        if not view.empty and "日期" in view.columns:
            view = view.sort_values("日期", ascending=False)
        return _records(view, 20, {"报告名称": "title", "东财评级": "rating", "机构": "org",
                                   "日期": "date", "行业": "industry", "报告PDF链接": "url"})

    data, _ = cache.get_or_set(f"research:{sec.key}", TTL_RESEARCH, _fetch)
    return data


def _notices(sec, days: int) -> list[dict]:
    def _fetch() -> list[dict]:
        import akshare as ak

        end = date.today()
        start = end - timedelta(days=365)
        try:
            df = ak.stock_individual_notice_report(
                symbol=sec.to_em(), indicator="全部",
                start_date=start.strftime("%Y%m%d"), end_date=end.strftime("%Y%m%d"),
            )
        except Exception:  # noqa: BLE001
            return []
        if df is None or df.empty:
            return []
        view = df.sort_values("公告日期", ascending=False) if "公告日期" in df.columns else df
        return _records(view, 20, {"公告标题": "title", "公告类型": "type",
                                   "公告日期": "date", "网址": "url"})

    data, _ = cache.get_or_set(f"notices:{sec.key}", TTL_NOTICE, _fetch)
    return data


def _lhb(sec, days: int) -> list[dict]:
    def _fetch() -> list[dict]:
        import akshare as ak

        end = date.today()
        start = end - timedelta(days=days)
        try:
            df = ak.stock_lhb_detail_em(
                start_date=start.strftime("%Y%m%d"), end_date=end.strftime("%Y%m%d")
            )
        except Exception:  # noqa: BLE001
            return []
        if df is None or df.empty:
            return []
        view = df[df["代码"].astype(str).str.zfill(6) == sec.code].copy()
        if view.empty:
            return []
        view = view.sort_values("上榜日", ascending=False)
        return _records(view, 20, {
            "上榜日": "date", "解读": "comment", "龙虎榜净买额": "net_buy",
            "龙虎榜买入额": "buy", "龙虎榜卖出额": "sell", "上榜原因": "reason",
            "涨跌幅": "pct_chg",
        })

    data, _ = cache.get_or_set(f"lhb:{sec.key}:{days}", TTL_LHB, _fetch)
    return data


def _dividends(sec) -> list[dict]:
    def _fetch() -> list[dict]:
        import akshare as ak

        try:
            df = ak.stock_fhps_detail_em(symbol=sec.to_em())
        except Exception:  # noqa: BLE001
            return []
        if df is None or df.empty:
            return []
        view = df.sort_values("报告期", ascending=False) if "报告期" in df.columns else df
        return _records(view, 10, {
            "报告期": "period", "现金分红-现金分红比例": "cash_per_10",
            "现金分红-股息率": "dividend_yield", "每股收益": "eps",
            "股权登记日": "record_date", "除权除息日": "ex_date",
            "方案进度": "progress",
        })

    data, _ = cache.get_or_set(f"dividend:{sec.key}", TTL_DIVIDEND, _fetch)
    return data


def get_events(raw_code: str, days: int = 90) -> dict[str, Any]:
    sec = normalize(raw_code)
    days = max(7, min(int(days), 365))

    from .spot import get_spot

    spot_df, _ = get_spot()
    hit = spot_df[spot_df["key"] == sec.key]
    flow = {}
    if not hit.empty:
        row = hit.iloc[0]
        for f in ("price", "pct_chg", "main_net_inflow", "main_net_inflow_5d",
                  "turnover_rate", "volume_ratio", "amount"):
            flow[f] = None if pd.isna(row.get(f)) else row.get(f)
    flow["note"] = "个股资金流历史接口受限，此处为当日与 5 日快照"

    return {
        "meta": {
            "key": sec.key,
            "days": days,
            "fetched_at": datetime.now().isoformat(timespec="seconds"),
        },
        "flow": flow,
        "research": _research(sec),
        "notices": _notices(sec, days),
        "lhb": _lhb(sec, days),
        "dividends": _dividends(sec),
    }
