"""个股并排对比。

用法：选股器跑出候选后，挑 2~4 只横向比一比再决定。
每只返回行情 / 估值 / 财务三组字段，全部复用现有缓存，零新外部请求。

最优值由前端高亮（方向因指标而异：ROE 越高越好、PE 中性、涨幅看场景），
后端只给数据不判定优劣。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pandas as pd

__all__ = ["compare_stocks"]

MIN_CODES, MAX_CODES = 2, 4


def compare_stocks(raw_codes: str) -> dict[str, Any]:
    from .portfolio import _price_map
    from .screener import build_panel
    from ..core.code import normalize

    codes = []
    for raw in str(raw_codes).replace("，", ",").split(","):
        c = raw.strip()
        if not c:
            continue
        try:
            codes.append(normalize(c).code)
        except Exception:  # noqa: BLE001
            raise ValueError(
                f"代码 {c!r} 无法识别（对比仅支持 A 股个股，不支持 ETF/基金）"
            ) from exc
    codes = list(dict.fromkeys(codes))
    if not MIN_CODES <= len(codes) <= MAX_CODES:
        raise ValueError(f"请传 {MIN_CODES}~{MAX_CODES} 只代码，收到 {len(codes)} 只")

    # 行情：ETF 不参与对比（对比是选股场景），只走股票截面
    info_map = _price_map("stock", codes)

    # 财务面板（含 roe/industry/pe_ttm，spot 已在缓存里）
    panel, _meta = build_panel()
    panel = panel[panel["code"].isin(codes)] if not panel.empty else panel

    rows = []
    for code in codes:
        info = info_map.get(code, {})
        prow = panel[panel["code"] == code]
        fin = prow.iloc[0].to_dict() if not prow.empty else {}

        def num(v, digits=2):
            try:
                if v is None or (isinstance(v, float) and pd.isna(v)):
                    return None
                return round(float(v), digits)
            except (TypeError, ValueError):
                return None

        rows.append({
            "code": code,
            "key": str(fin.get("key") or code),
            "name": str(fin.get("name") or info.get("name") or code),
            "industry": str(fin.get("industry")) if fin.get("industry") else None,
            # 行情
            "price": num(info.get("price"), 3),
            "pct_chg": num(info.get("pct_chg")),
            "turnover_rate": num(fin.get("turnover_rate")),
            "main_net_inflow": num(fin.get("main_net_inflow"), 0),
            "pct_chg_5d": num(fin.get("pct_chg_5d")),
            "pct_chg_20d": num(fin.get("pct_chg_20d")),
            "pct_chg_60d": num(fin.get("pct_chg_60d")),
            "amount": num(fin.get("amount"), 0),
            # 估值（PB<=0 说明净资产为负，显示负数会误导，置空）
            "pe_ttm": num(fin.get("pe_ttm")),
            "pb": (lambda v: None if v is not None and v <= 0 else v)(num(fin.get("pb"))),
            "total_mv": num(fin.get("total_mv"), 0),
            # 财务（业绩报表口径）
            "roe": num(fin.get("roe")),
            "gross_margin": num(fin.get("gross_margin")),
            "revenue_yoy": num(fin.get("revenue_yoy")),
            "net_profit_yoy": num(fin.get("net_profit_yoy")),
            "eps": num(fin.get("eps")),
        })

    return {
        "meta": {
            "codes": codes,
            "count": len(rows),
            "fetched_at": datetime.now().isoformat(timespec="seconds"),
        },
        "rows": rows,
    }
