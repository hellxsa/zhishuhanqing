"""交易日记。

记录每笔买卖的**理由与预期**，事后对照结果复盘——专治追高。
用户吃过"追高买入年度收益前列基金后亏损"的亏，纪律的载体是文字：
写下买入理由的那一刻，情绪交易就已经被拦了一半。

needs_review 规则：持仓超过 30 天（trade_date 距今）且 result 为空 →
前端标黄提醒"该复盘了"。这是软提醒，不强制。
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

import pandas as pd

from ..store.duck import store

__all__ = ["get_journal", "add_journal", "review_journal", "remove_journal"]

_DIRECTIONS = ("buy", "sell")
_REVIEW_AFTER_DAYS = 30


def _clean(v):
    """DuckDB 的 NULL 在 .df() 里变 NaN——NaN 是 truthy 且无法 JSON 序列化，统一归 None。"""
    if v is None:
        return None
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    return v


def _with_meta(rows: list[dict]) -> list[dict]:
    today = date.today()
    out = []
    for r in rows:
        r = {k: _clean(v) for k, v in r.items()}
        try:
            td = date.fromisoformat(str(r["trade_date"])[:10])
            holding_days = (today - td).days
        except ValueError:
            holding_days = None
        needs_review = bool(
            holding_days is not None
            and holding_days > _REVIEW_AFTER_DAYS
            and not r.get("result")
        )
        out.append({
            "id": r["id"],
            "trade_date": str(r["trade_date"])[:10],
            "code": r["code"],
            "name": r.get("name") or r["code"],
            "direction": r["direction"],
            "reason": r.get("reason"),
            "expectation": r.get("expectation"),
            "result": r.get("result"),
            "review": r.get("review"),
            "reviewed_at": str(r["reviewed_at"])[:19] if r.get("reviewed_at") else None,
            "holding_days": holding_days,
            "needs_review": needs_review,
        })
    return out


def get_journal(code: str | None = None, only_pending: bool = False) -> dict[str, Any]:
    rows = store.journal(code=code, only_pending=only_pending)
    rows = _with_meta(rows)
    # 两个口径分开：unreviewed = 还没写结果；overdue = 超过 30 天还没写结果（该复盘了）
    unreviewed = sum(1 for r in rows if not r["result"])
    overdue = sum(1 for r in rows if r["needs_review"])
    return {
        "meta": {
            "count": len(rows),
            "unreviewed": unreviewed,
            "overdue": overdue,
            "review_after_days": _REVIEW_AFTER_DAYS,
            "fetched_at": datetime.now().isoformat(timespec="seconds"),
        },
        "rows": rows,
    }


def add_journal(trade_date: str | None, code: str, direction: str,
                reason: str | None, expectation: str | None) -> dict:
    direction = str(direction).strip().lower()
    if direction not in _DIRECTIONS:
        raise ValueError(f"direction 必须是 {list(_DIRECTIONS)}")
    code = str(code).strip()[-6:]
    if not code.isdigit():
        raise ValueError("代码须为 6 位数字")
    reason = (reason or "").strip()
    if not reason:
        raise ValueError("买入/卖出理由必须写——不写理由的交易不许进日记")

    # 名称自动回填：先查股票截面，查不到再查 ETF 列表（5 开头/1 开头）
    name = code
    try:
        from .spot import get_spot

        df, _ = get_spot()
        hit = df[df["code"] == code]
        if not hit.empty:
            name = str(hit["name"].iloc[0])
    except Exception:  # noqa: BLE001
        pass
    if name == code:
        try:
            from .etf import get_etf_list

            hit = next((r for r in get_etf_list(limit=None)["rows"] if r["code"] == code), None)
            if hit:
                name = hit["name"]
        except Exception:  # noqa: BLE001
            pass

    day = date.fromisoformat(trade_date) if trade_date else date.today()
    jid = store.add_journal(day, code, name, direction, reason, (expectation or "").strip() or None)
    return {"id": jid, "code": code, "name": name, "direction": direction, "trade_date": day.isoformat()}


def review_journal(jid: int, result: str, review: str | None) -> dict:
    result = (result or "").strip()
    if not result:
        raise ValueError("实际结果必须填写（如：+8% 止盈离场 / -12% 止损）")
    store.review_journal(int(jid), result, (review or "").strip() or None)
    return {"id": int(jid), "reviewed": True}


def remove_journal(jid: int) -> dict:
    store.remove_journal(int(jid))
    return {"id": int(jid), "removed": True}
