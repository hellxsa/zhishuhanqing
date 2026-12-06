"""定投计划追踪。

用户每月 2000 元场内 ETF 定投（红利 ETF 510880 / 红利低波 512890）。
定投最怕断档，这个模块就是纪律的载体：到期提醒 + 执行记录 + 摊薄成本。

口径：
    累计投入   = sum(record.amount)
    累计份额   = sum(record.quantity)
    摊薄成本   = 累计投入 / 累计份额（份额为 0 时 None）
    当前市值   = 现价 × 累计份额（现价复用 portfolio._price_map，零新外部请求）
    收益率     = 市值 / 累计投入 − 1
    本期已执行 = 本月（按 executed_at）存在记录
    next_date  = 下一个定投日：本月 day_of_month 未过则为本月该日，否则下月

份额由前端在录入时按 amount / price 算好传入，后端只做正数校验——
避免前后端各算一遍产生口径分歧。
"""

from __future__ import annotations

import calendar
from datetime import date, datetime
from typing import Any

from ..store.duck import store

__all__ = ["get_dca_plans", "add_dca_plan", "add_dca_record", "remove_dca_plan", "remove_dca_record"]

_ASSET_TYPES = ("stock", "etf", "fund")


def _next_trade_date(plan: dict, done_this_month: bool, today: date) -> dict:
    """下一次定投日与状态提示。"""
    day = int(plan["day_of_month"])
    y, m = today.year, today.month
    last_day = calendar.monthrange(y, m)[1]
    day = min(day, last_day)

    this_month = date(y, m, day)
    if not done_this_month and today <= this_month:
        return {"date": this_month.isoformat(), "due": today >= this_month,
                "label": "本月待投" if today < this_month else "今日应投"}
    # 本月已执行或定投日已过 → 下月
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    nlast = calendar.monthrange(ny, nm)[1]
    return {"date": date(ny, nm, min(day, nlast)).isoformat(), "due": False, "label": "下月待投"}


def get_dca_plans() -> dict[str, Any]:
    from .portfolio import _price_map

    plans = store.dca_plans()
    records = store.dca_records()
    by_plan: dict[int, list[dict]] = {}
    for r in records:
        by_plan.setdefault(r["plan_id"], []).append(r)

    price_maps = {
        t: _price_map(t, [p["code"] for p in plans if p["asset_type"] == t])
        for t in _ASSET_TYPES
    }

    today = date.today()
    rows: list[dict] = []
    totals = {"invested": 0.0, "value": 0.0, "pending_amount": 0.0}

    for p in plans:
        recs = by_plan.get(p["id"], [])
        invested = round(sum(r["amount"] for r in recs), 2)
        shares = round(sum(r["quantity"] for r in recs), 2)

        info = price_maps.get(p["asset_type"], {}).get(p["code"], {})
        price = info.get("price")
        name = p.get("name") or info.get("name") or p["code"]

        avg_cost = round(invested / shares, 4) if shares else None
        market_value = round(price * shares, 2) if price is not None and shares else None
        pnl_pct = round((market_value / invested - 1) * 100, 2) \
            if market_value is not None and invested else None

        month_prefix = f"{today.year}-{today.month:02d}"
        done_this_month = any(
            str(r["executed_at"])[:7] == month_prefix for r in recs
        )
        nxt = _next_trade_date(p, done_this_month, today)
        if not done_this_month:
            totals["pending_amount"] += p["monthly_amount"]

        totals["invested"] += invested
        totals["value"] += market_value or 0

        rows.append({
            "id": p["id"],
            "asset_type": p["asset_type"],
            "code": p["code"],
            "name": name,
            "monthly_amount": float(p["monthly_amount"]),
            "day_of_month": int(p["day_of_month"]),
            "records": [
                {
                    "id": r["id"],
                    "executed_at": str(r["executed_at"])[:10],
                    "amount": r["amount"],
                    "price": r["price"],
                    "quantity": r["quantity"],
                    "note": r.get("note"),
                }
                for r in recs
            ],
            "invested": invested,
            "shares": shares,
            "avg_cost": avg_cost,
            "price": price,
            "market_value": market_value,
            "pnl_pct": pnl_pct,
            "done_this_month": done_this_month,
            "next": nxt,
        })

    invested_total = round(totals["invested"], 2)
    value_total = round(totals["value"], 2)
    return {
        "meta": {
            "count": len(rows),
            "today": today.isoformat(),
            "fetched_at": datetime.now().isoformat(timespec="seconds"),
        },
        "summary": {
            "invested": invested_total,
            "value": value_total,
            "pnl_pct": round((value_total / invested_total - 1) * 100, 2) if invested_total else None,
            "pending_amount": round(totals["pending_amount"], 2),
            "pending_count": sum(1 for r in rows if not r["done_this_month"]),
        },
        "rows": rows,
    }


def add_dca_plan(asset_type: str, code: str, monthly_amount: float,
                 day_of_month: int) -> dict:
    from .portfolio import _price_map

    asset_type = str(asset_type).strip().lower()
    if asset_type not in _ASSET_TYPES:
        raise ValueError(f"类型必须是 {list(_ASSET_TYPES)}")
    code = str(code).strip()[-6:]
    if not code.isdigit():
        raise ValueError("代码须为 6 位数字")
    monthly_amount = float(monthly_amount)
    if monthly_amount <= 0:
        raise ValueError("月定投金额必须大于 0")
    day = int(day_of_month)
    if not 1 <= day <= 28:
        raise ValueError("定投日须在 1~28 之间（避开月末天数差异）")

    info = _price_map(asset_type, [code]).get(code, {})
    name = info.get("name") or code
    pid = store.add_dca_plan(asset_type, code, name, monthly_amount, day, date.today())
    return {"id": pid, "code": code, "name": name, "monthly_amount": monthly_amount}


def add_dca_record(plan_id: int, amount: float, price: float,
                   executed_at: str | None = None, note: str | None = None) -> dict:
    plan_id = int(plan_id)
    plans = [p for p in store.dca_plans() if p["id"] == plan_id]
    if not plans:
        raise ValueError(f"定投计划 {plan_id} 不存在")
    amount = float(amount)
    price = float(price)
    if amount <= 0 or price <= 0:
        raise ValueError("金额与成交价必须大于 0")
    quantity = round(amount / price, 2)
    if quantity <= 0:
        raise ValueError("份额计算结果异常")

    day = date.fromisoformat(executed_at) if executed_at else date.today()
    rid = store.add_dca_record(plan_id, day, amount, price, quantity, note)
    return {"id": rid, "plan_id": plan_id, "amount": amount,
            "price": price, "quantity": quantity, "executed_at": day.isoformat()}


def remove_dca_plan(pid: int) -> dict:
    store.remove_dca_plan(int(pid))
    return {"id": int(pid), "removed": True}


def remove_dca_record(rid: int) -> dict:
    store.remove_dca_record(int(rid))
    return {"id": int(rid), "removed": True}
