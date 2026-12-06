"""个股概况适配器。

东财的 stock_individual_info_em 走 push2 已被限流、雪球概况需要 token，
因此「概况」维度由三个可用源拼成：

    主营业务/经营范围   stock_zyjs_ths        同花顺
    主营构成            stock_zygc_em         东财
    上市日期/发行价     stock_ipo_summary_cninfo  巨潮

这些接口都需要显式代码格式，统一走 core.code 转换。
"""

from __future__ import annotations

import pandas as pd

from ..core.code import Security

__all__ = ["fetch_business", "fetch_segments", "fetch_listing"]


def _clean(value) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text if text and text.lower() != "nan" else None


def fetch_business(sec: Security) -> dict:
    """主营业务、产品类型、经营范围。"""
    import akshare as ak

    try:
        df = ak.stock_zyjs_ths(symbol=sec.to_em())
    except Exception:  # noqa: BLE001
        return {}
    if df is None or df.empty:
        return {}

    row = df.iloc[0]
    return {
        "business": _clean(row.get("主营业务")),
        "products": _clean(row.get("产品类型")),
        "scope": _clean(row.get("经营范围")),
    }


def fetch_segments(sec: Security, limit: int = 12) -> list[dict]:
    """主营构成。只保留最新报告期，按收入降序。"""
    import akshare as ak

    try:
        df = ak.stock_zygc_em(symbol=f"{sec.market.value}{sec.code}")
    except Exception:  # noqa: BLE001
        return []
    if df is None or df.empty or "报告日期" not in df.columns:
        return []

    latest = pd.to_datetime(df["报告日期"], errors="coerce").max()
    view = df[pd.to_datetime(df["报告日期"], errors="coerce") == latest].copy()
    view["主营收入"] = pd.to_numeric(view["主营收入"], errors="coerce")
    view = view.sort_values("主营收入", ascending=False).head(limit)

    out = []
    for _, row in view.iterrows():
        out.append({
            "type": _clean(row.get("分类类型")),
            "name": _clean(row.get("主营构成")),
            "revenue": float(row["主营收入"]) if pd.notna(row["主营收入"]) else None,
            "ratio": float(row["收入比例"]) if pd.notna(row.get("收入比例")) else None,
            "period": latest.strftime("%Y-%m-%d") if pd.notna(latest) else None,
        })
    return out


def fetch_listing(sec: Security) -> dict:
    """上市日期、发行价、募资净额。"""
    import akshare as ak

    try:
        df = ak.stock_ipo_summary_cninfo(symbol=sec.to_em())
    except Exception:  # noqa: BLE001
        return {}
    if df is None or df.empty:
        return {}

    row = df.iloc[0]
    list_date = row.get("上市日期")
    # 巨潮的募集资金净额单位是「万元」，统一换算成元
    raise_wan = row.get("募集资金净额")
    return {
        "list_date": list_date.strftime("%Y-%m-%d") if hasattr(list_date, "strftime") else _clean(list_date),
        "issue_pe": float(row["摊薄发行市盈率"]) if pd.notna(row.get("摊薄发行市盈率")) else None,
        "raise_amount": float(raise_wan) * 1e4 if pd.notna(raise_wan) else None,
    }
