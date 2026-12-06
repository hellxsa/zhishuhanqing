"""组合持仓服务。

把用户实际持有的股票 / ETF / 场外基金放到一张表里算实时盈亏，
这是整个软件里唯一「关于你自己的钱」的模块。

价格来源全部复用现有缓存（不产生新的外部请求）：
    stock → get_spot 截面（3s 实时）
    etf   → get_etf_list（3s 实时）
    fund  → get_fund 的 latest.nav（T-1 净值，QDII 更晚）

「当日盈亏」的口径：
    股票/ETF = 数量 × (现价 − 昨收)
    基金     = 市值 × 日增长率 / (1 + 日增长率)   ← 净值口径的当日涨跌
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pandas as pd

from ..store.duck import store

__all__ = ["get_portfolio", "add_position", "remove_position", "update_position"]

_ASSET_TYPES = ("stock", "etf", "fund")


def _price_map(asset_type: str, codes: list[str]) -> dict[str, dict]:
    """从现有缓存取现价 / 昨收 / 日涨跌幅。"""
    out: dict[str, dict] = {}
    if not codes:
        return out

    if asset_type == "stock":
        from .spot import get_spot

        df, _ = get_spot()
        sub = df[df["code"].isin(codes)]
        for _, r in sub.iterrows():
            out[r["code"]] = {
                "price": None if pd.isna(r.get("price")) else float(r["price"]),
                "prev_close": None if pd.isna(r.get("prev_close")) else float(r["prev_close"]),
                "pct_chg": None if pd.isna(r.get("pct_chg")) else float(r["pct_chg"]),
                "name": str(r.get("name") or "") or None,
            }
        return out

    if asset_type == "etf":
        from .etf import get_etf_list

        res = get_etf_list(limit=None)
        for r in res["rows"]:
            if r["code"] in codes:
                out[r["code"]] = {
                    "price": r.get("price"),
                    "prev_close": r.get("prev_close"),
                    "pct_chg": r.get("pct_chg"),
                    "name": r.get("name"),
                }
        return out

    if asset_type == "fund":
        from .fund import get_fund, get_fund_rank

        # 净值接口不含基金名，从排行缓存里捞（首次全量拉取后 1 小时缓存）
        names: dict[str, str] = {}
        try:
            rank = get_fund_rank(fund_type="全部", export_all=True)
            names = {r["code"]: r["name"] for r in rank["rows"]}
        except Exception:  # noqa: BLE001
            pass

        for code in codes:
            try:
                d = get_fund(code)
                latest = d.get("latest", {})
                daily = latest.get("daily_chg")
                price = latest.get("nav")
                prev = price / (1 + daily / 100) if price is not None and daily is not None else None
                out[code] = {
                    "price": price,
                    "prev_close": round(prev, 4) if prev else None,
                    "pct_chg": daily,
                    "name": names.get(code),
                }
            except Exception:  # noqa: BLE001 - 单只失败不影响整体
                continue
    return out


def get_portfolio(force: bool = False) -> dict[str, Any]:
    positions = store.positions()
    grouped: dict[str, list[dict]] = {"stock": [], "etf": [], "fund": []}
    for p in positions:
        grouped.setdefault(p["asset_type"], []).append(p)

    price_maps = {
        t: _price_map(t, [p["code"] for p in items])
        for t, items in grouped.items()
    }

    rows: list[dict] = []
    totals = {"value": 0.0, "cost": 0.0, "day_pnl": 0.0}

    for p in positions:
        t = p["asset_type"]
        info = price_maps.get(t, {}).get(p["code"], {})
        name = p.get("name") or info.get("name") or p["code"]
        if name == p["code"] and info.get("name"):
            name = info["name"]
        price = info.get("price")
        quantity = float(p["quantity"])
        cost_price = float(p["cost_price"])

        market_value = round(price * quantity, 2) if price is not None else None
        cost_total = round(cost_price * quantity, 2)
        pnl = round(market_value - cost_total, 2) if market_value is not None else None
        pnl_pct = round((price / cost_price - 1) * 100, 2) if price else None

        prev_close = info.get("prev_close")
        pct_chg = info.get("pct_chg")
        if t == "fund":
            day_pnl = round(market_value * pct_chg / 100 / (1 + pct_chg / 100), 2) \
                if market_value is not None and pct_chg else None
            day_pct = pct_chg
        else:
            day_pnl = round((price - prev_close) * quantity, 2) \
                if price is not None and prev_close is not None else None
            day_pct = pct_chg

        totals["value"] += market_value or 0
        totals["cost"] += cost_total
        totals["day_pnl"] += day_pnl or 0

        rows.append({
            "id": p["id"],
            "asset_type": t,
            "code": p["code"],
            "name": name,
            "quantity": quantity,
            "cost_price": cost_price,
            "price": price,
            "market_value": market_value,
            "cost_total": cost_total,
            "pnl": pnl,
            "pnl_pct": pnl_pct,
            "day_pnl": day_pnl,
            "day_pct": day_pct,
        })

    # 按市值降序
    rows.sort(key=lambda r: -(r["market_value"] or 0))

    total_value = round(totals["value"], 2)
    total_cost = round(totals["cost"], 2)
    total_pnl = round(total_value - total_cost, 2)
    return {
        "meta": {"count": len(rows), "fetched_at": datetime.now().isoformat(timespec="seconds")},
        "summary": {
            "total_value": total_value,
            "total_cost": total_cost,
            "total_pnl": total_pnl,
            "total_pnl_pct": round(total_pnl / total_cost * 100, 2) if total_cost else None,
            "day_pnl": round(totals["day_pnl"], 2),
        },
        "rows": rows,
    }


def add_position(asset_type: str, code: str, quantity: float, cost_price: float) -> dict:
    asset_type = asset_type.strip().lower()
    if asset_type not in _ASSET_TYPES:
        raise ValueError(f"类型必须是 {list(_ASSET_TYPES)}")
    code = str(code).strip()[-6:]
    if not code.isdigit():
        raise ValueError("代码须为 6 位数字")
    if quantity <= 0 or cost_price <= 0:
        raise ValueError("数量与成本必须大于 0")

    # 名称自动回填：录入时查一次现价接口
    info = _price_map(asset_type, [code]).get(code, {})
    name = info.get("name") or code
    pid = store.add_position(asset_type, code, name, float(quantity), float(cost_price))
    return {"id": pid, "code": code, "name": name}


def remove_position(pid: int) -> dict:
    store.remove_position(int(pid))
    return {"id": int(pid), "removed": True}


def update_position(pid: int, quantity: float, cost_price: float) -> dict:
    if quantity <= 0 or cost_price <= 0:
        raise ValueError("数量与成本必须大于 0")
    store.update_position(int(pid), float(quantity), float(cost_price))
    return {"id": int(pid), "updated": True}
