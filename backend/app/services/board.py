"""板块服务。

数据来自同花顺资金流接口（东财板块接口被限流，见 T-201 结论）。
板块涨跌与资金流变化频率低于个股，缓存 30 秒足够。
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from ..adapters.registry import AllProvidersFailed, registry
from ..core.cache import cache

__all__ = ["get_board", "board_names"]

TTL_BOARD = 30.0

_SORTABLE = {"pct_chg", "net_inflow", "inflow", "outflow", "company_count",
             "leader_pct", "index_value"}
_KINDS = ("concept", "industry")


def _records(df: pd.DataFrame) -> list[dict]:
    if df.empty:
        return []
    return df.astype(object).where(pd.notna(df), None).to_dict(orient="records")


def get_board(
    kind: str = "concept",
    sort: str = "pct_chg",
    order: str = "desc",
    limit: int | None = None,
    force: bool = False,
) -> dict[str, Any]:
    if kind not in _KINDS:
        kind = "concept"
    if sort not in _SORTABLE:
        sort = "pct_chg"

    def _fetch() -> dict:
        df, provider = registry.call("board", kind=kind)
        return {"df": df, "provider": provider}

    try:
        payload, cached = cache.get_or_set(f"board:{kind}", TTL_BOARD, _fetch, force=force)
    except AllProvidersFailed as exc:
        raise RuntimeError(f"板块数据源不可用: {exc.details}") from exc

    df = payload["df"]
    total = len(df)
    view = df.sort_values(sort, ascending=(order == "asc"), na_position="last")
    if limit:
        view = view.head(max(1, min(int(limit), 500)))

    return {
        "meta": {
            "kind": kind,
            "provider": payload["provider"],
            "cached": cached,
            "total": total,
            "sort": sort,
            "order": order,
            "returned": len(view),
        },
        "rows": _records(view),
    }


def board_names(kind: str = "concept") -> list[str]:
    try:
        return [r["name"] for r in get_board(kind=kind, limit=500)["rows"]]
    except Exception:  # noqa: BLE001
        return []
