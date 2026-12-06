"""ETF 服务。

ETF 数量约 1700 只，比股票少，一次性返回即可，不需要分页。
行情缓存 3 秒（交易时段），历史缓存 10 分钟（ETF 日线当天不变）。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pandas as pd

from ..adapters.etf import ETF_COLUMNS, ETF_KLINE_COLUMNS, EtfAdapter
from ..core.cache import cache
from ..core.calendar import is_trading_time

__all__ = ["get_etf_list", "get_etf_kline", "get_etf_holdings"]

_adapter = EtfAdapter()

TTL_LIST = 3.0
TTL_LIST_OFFHOURS = 60.0
TTL_KLINE = 600.0

_SORTABLE = {"price", "pct_chg", "amount", "volume", "change"}


def _records(df: pd.DataFrame) -> list[dict]:
    if df.empty:
        return []
    return df.astype(object).where(pd.notna(df), None).to_dict(orient="records")


def get_etf_list(
    q: str | None = None,
    sort: str = "amount",
    order: str = "desc",
    limit: int | None = None,
    force: bool = False,
) -> dict[str, Any]:
    ttl = TTL_LIST if is_trading_time() else TTL_LIST_OFFHOURS

    def _fetch() -> dict:
        df = _adapter.fetch_list()
        return {"df": df}

    payload, cached = cache.get_or_set("etf:list", ttl, _fetch, force=force)
    df = payload["df"]

    total = len(df)
    view = df
    if q:
        needle = str(q).strip()
        if needle:
            view = view[
                view["code"].astype(str).str.contains(needle, na=False)
                | view["name"].astype(str).str.contains(needle, na=False)
            ]

    sort = sort if sort in _SORTABLE else "amount"
    view = view.sort_values(sort, ascending=(order == "asc"), na_position="last")
    matched = len(view)
    if limit:
        view = view.head(max(1, min(int(limit), 2000)))

    return {
        "meta": {
            "total": total,
            "matched": matched,
            "cached": cached,
            "ttl": ttl,
            "sort": sort,
            "order": order,
            "fetched_at": datetime.now().isoformat(timespec="seconds"),
        },
        "rows": _records(view.loc[:, list(ETF_COLUMNS)]),
    }


def _append_today_bar(df: pd.DataFrame, code: str) -> pd.DataFrame:
    """新浪 ETF 日线同样是 T+1，收盘后数小时仍缺当日。

    ETF 列表接口带有今开 / 最高 / 最低 / 最新价 / 成交额，
    足够拼出当日的完整 OHLC，比股票侧的分钟线聚合更省事。
    """
    from datetime import date

    from ..core.calendar import is_trade_date

    today = date.today().isoformat()
    if not df.empty and str(df["date"].iloc[-1]) >= today:
        return df
    if not is_trade_date():
        return df

    try:
        listing = get_etf_list(limit=None)["rows"]
        hit = next((r for r in listing if r["code"] == code), None)
    except Exception:  # noqa: BLE001
        return df

    if not hit or hit.get("price") is None:
        return df

    bar = pd.DataFrame([{
        "date": today,
        "open": hit.get("open"),
        "high": hit.get("high"),
        "low": hit.get("low"),
        "close": hit.get("price"),
        "volume": hit.get("volume"),
        "amount": hit.get("amount"),
    }])
    return pd.concat([df, bar], ignore_index=True)


def get_etf_kline(code: str, days: int = 250, force: bool = False) -> dict[str, Any]:
    code = str(code).strip()[-6:]
    if not code.isdigit() or len(code) != 6:
        raise ValueError(f"ETF 代码应为 6 位数字，收到 {code!r}")

    days = max(20, min(int(days), 3000))
    key = f"etf:kline:{code}:{days}"

    def _fetch() -> dict:
        df = _adapter.fetch_kline(code, days=days)
        return {"df": _append_today_bar(df, code)}

    payload, cached = cache.get_or_set(key, TTL_KLINE, _fetch, force=force)
    df = payload["df"]

    name = None
    try:
        listing = get_etf_list(limit=None)["rows"]
        hit = next((r for r in listing if r["code"] == code), None)
        name = hit["name"] if hit else None
    except Exception:  # noqa: BLE001 - 取名失败不影响 K 线
        name = None

    return {
        "meta": {
            "code": code,
            "name": name,
            "count": len(df),
            "cached": cached,
            "fetched_at": datetime.now().isoformat(timespec="seconds"),
        },
        "rows": _records(df.loc[:, list(ETF_KLINE_COLUMNS)]),
    }


_HOLDING_MAP: dict[str, str] = {
    "证券代码": "code",
    "证券简称": "name",
    "证券数量": "quantity",
    "最新价": "price",
    "市值": "market_value",
    "市值占比": "weight",
}


def get_etf_holdings(code: str, force: bool = False) -> dict[str, Any]:
    """ETF 持仓穿透。

    注意：腾讯返回的是申购赎回清单（PCF）口径的一篮子股票，
    「市值」是按最小申赎单位折算出来的金额，**不代表基金真实持仓规模**，
    只有「市值占比」是有意义的权重信息（合计正好 100%）。
    所以本接口以 weight 为准，market_value 仅作参考并会在 meta 里标注。
    """
    code = str(code).strip()[-6:]
    if not code.isdigit() or len(code) != 6:
        raise ValueError(f"ETF 代码应为 6 位数字，收到 {code!r}")

    def _fetch() -> dict:
        import akshare as ak

        raw = ak.fund_etf_holdings_tx(symbol=code)
        if raw is None or raw.empty:
            raise ValueError(f"ETF {code} 无持仓数据")
        out = pd.DataFrame(index=raw.index)
        for src, dst in _HOLDING_MAP.items():
            if src not in raw.columns:
                out[dst] = pd.NA
            elif dst in ("code", "name"):
                out[dst] = raw[src].astype(str).str.strip()
            else:
                out[dst] = pd.to_numeric(raw[src], errors="coerce")
        out["code"] = out["code"].str.zfill(6)
        out = out.dropna(subset=["code"])
        out = out.sort_values("weight", ascending=False, na_position="last")
        return {"df": out}

    try:
        payload, cached = cache.get_or_set(f"etf:holdings:{code}", TTL_KLINE, _fetch, force=force)
    except ValueError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"ETF {code} 持仓获取失败: {exc}") from exc

    df = payload["df"]
    weights = df["weight"].dropna()
    summary = {
        "count": int(len(df)),
        "top3_weight": round(float(weights.head(3).sum()), 2),
        "top10_weight": round(float(weights.head(10).sum()), 2),
        "weight_total": round(float(weights.sum()), 2),
    }

    name = None
    try:
        listing = get_etf_list(limit=None)["rows"]
        hit = next((r for r in listing if r["code"] == code), None)
        name = hit["name"] if hit else None
    except Exception:  # noqa: BLE001
        name = None

    return {
        "meta": {
            "code": code,
            "name": name,
            "cached": cached,
            "note": "市值按最小申赎单位折算，不代表真实规模；以 weight 为准",
            "fetched_at": datetime.now().isoformat(timespec="seconds"),
        },
        "summary": summary,
        "rows": df.astype(object).where(pd.notna(df), None).to_dict(orient="records"),
    }
