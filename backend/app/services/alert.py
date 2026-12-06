"""止盈止损告警。

纪律这东西，靠人记不如靠机器守——尤其用户吃过追高买入的亏。

触发方向由 kind 决定（不存方向字段，避免用户填错）：
    take_profit  现价 >= 目标价
    stop_loss    现价 <= 目标价

价格来源复用 portfolio 的 _price_map（全部命中现有缓存，无新外部请求）：
    stock → spot 截面（3s）、etf → ETF 列表（3s）、fund → 净值（T-1，
    对盘中告警意义有限，meta 里会标注）。

首次触发时把时间写进 triggered_at（只写一次），前端据此只弹一次通知。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from ..store.duck import store

__all__ = ["get_alerts", "add_alert", "remove_alert"]

_KINDS = ("take_profit", "stop_loss")
_ASSET_TYPES = ("stock", "etf", "fund")


def get_alerts() -> dict[str, Any]:
    from .portfolio import _price_map

    rows = store.alerts()
    grouped: dict[str, list[str]] = {}
    for a in rows:
        grouped.setdefault(a["asset_type"], []).append(a["code"])

    price_maps = {t: _price_map(t, list(set(cs))) for t, cs in grouped.items()}

    out: list[dict] = []
    triggered_count = 0
    for a in rows:
        info = price_maps.get(a["asset_type"], {}).get(a["code"], {})
        price = info.get("price")
        target = float(a["price"])
        kind = a["kind"]

        hit = None
        if price is not None:
            if kind == "take_profit":
                hit = price >= target
            elif kind == "stop_loss":
                hit = price <= target

        if hit:
            if a.get("triggered_at") is None:
                store.mark_triggered(a["id"])
                a["triggered_at"] = datetime.now().isoformat(timespec="seconds")
            triggered_count += 1

        out.append({
            "id": a["id"],
            "asset_type": a["asset_type"],
            "code": a["code"],
            "name": a.get("name") or info.get("name") or a["code"],
            "kind": kind,
            "target": target,
            "price": price,
            "pct_chg": info.get("pct_chg"),
            "distance_pct": round((target / price - 1) * 100, 2) if price else None,
            "triggered": bool(hit),
            "triggered_at": a.get("triggered_at"),
        })

    return {
        "meta": {
            "count": len(out),
            "triggered": triggered_count,
            "note": "基金净值是 T-1 口径，盘中告警对场外基金意义有限",
            "fetched_at": datetime.now().isoformat(timespec="seconds"),
        },
        "rows": out,
    }


def add_alert(asset_type: str, code: str, kind: str, price: float) -> dict:
    from .portfolio import _price_map

    asset_type = str(asset_type).strip().lower()
    if asset_type not in _ASSET_TYPES:
        raise ValueError(f"类型必须是 {list(_ASSET_TYPES)}")
    kind = str(kind).strip().lower()
    if kind not in _KINDS:
        raise ValueError(f"kind 必须是 {list(_KINDS)}")
    code = str(code).strip()[-6:]
    if not code.isdigit():
        raise ValueError("代码须为 6 位数字")
    price = float(price)
    if price <= 0:
        raise ValueError("价格必须大于 0")

    info = _price_map(asset_type, [code]).get(code, {})
    current = info.get("price")
    # 方向校验：止损价必须低于现价、止盈价必须高于现价，
    # 否则一保存就触发，属于无效配置（现价取不到时跳过，如基金 T-1）
    if current:
        if kind == "take_profit" and price <= current:
            raise ValueError(f"止盈价 {price} 应高于现价 {current}")
        if kind == "stop_loss" and price >= current:
            raise ValueError(f"止损价 {price} 应低于现价 {current}")

    name = info.get("name") or code
    aid = store.add_alert(asset_type, code, name, kind, price)
    return {"id": aid, "code": code, "name": name, "kind": kind, "price": price}


def remove_alert(aid: int) -> dict:
    store.remove_alert(int(aid))
    return {"id": int(aid), "removed": True}
