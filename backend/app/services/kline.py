"""K 线与指数服务。"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

import pandas as pd

from ..adapters.base import KLINE_COLUMNS
from ..adapters.registry import registry
from ..core.cache import cache
from ..core.code import normalize
from ..core.config import TTL_KLINE
from ..store.duck import store

__all__ = ["get_kline", "get_indexes"]


def _records(df: pd.DataFrame) -> list[dict]:
    if df.empty:
        return []
    return df.astype(object).where(pd.notna(df), None).to_dict(orient="records")


def _append_today_bar(df: pd.DataFrame, sec) -> pd.DataFrame:
    """日K源在收盘后数小时内仍缺当日，用分钟线聚合补一根。

    新浪分钟线当日是即时更新的，且 volume 单位为股、amount 为元。
    """
    today = date.today().isoformat()
    if not df.empty and str(df["date"].iloc[-1]) >= today:
        return df

    try:
        import akshare as ak

        minute = ak.stock_zh_a_hist_min_sina(symbol=sec.to_sina(), period="5")
    except Exception:  # noqa: BLE001 - 补数据失败不应影响主流程
        return df

    if minute is None or minute.empty or "day" not in minute.columns:
        return df

    today_min = minute[minute["day"].astype(str).str.startswith(today)]
    if today_min.empty:
        return df

    for col in ("open", "high", "low", "close", "volume", "amount"):
        today_min[col] = pd.to_numeric(today_min[col], errors="coerce")

    bar = pd.DataFrame([{
        "code": sec.code,
        "market": sec.market.value,
        "key": sec.key,
        "date": today,
        "open": float(today_min["open"].iloc[0]),
        "high": float(today_min["high"].max()),
        "low": float(today_min["low"].min()),
        "close": float(today_min["close"].iloc[-1]),
        "volume": float(today_min["volume"].sum()) / 100,  # 股 -> 手
        "amount": float(today_min["amount"].sum()),
    }])
    return pd.concat([df, bar], ignore_index=True)


def get_kline(raw_code: str, days: int = 120, adjust: str = "qfq") -> dict[str, Any]:
    sec = normalize(raw_code)
    days = max(20, min(int(days), 1000))
    end = date.today()
    start = end - timedelta(days=int(days * 1.6) + 10)  # 留出休市日的余量

    key = f"kline:{sec.key}:{adjust}:{end.isoformat()}:{days}"

    def _fetch() -> dict:
        df, provider = registry.call(
            "kline",
            sec=sec,
            start=start.strftime("%Y%m%d"),
            end=end.strftime("%Y%m%d"),
            adjust=adjust,
        )
        df = _append_today_bar(df, sec)
        return {"df": df, "provider": provider}

    payload, cached = cache.get_or_set(key, TTL_KLINE, _fetch)
    df = payload["df"].tail(days).loc[:, list(KLINE_COLUMNS)]

    return {
        "meta": {
            "key": sec.key,
            "name": store.stock_name(sec.key) or sec.code,
            "provider": payload["provider"],
            "cached": cached,
            "adjust": adjust,
            "count": len(df),
        },
        "rows": _records(df),
    }


_INDEX_WANTED = {
    "000001": "上证指数",
    "399001": "深证成指",
    "399006": "创业板指",
    "000688": "科创50",
    "000300": "沪深300",
    "000016": "上证50",
}

_INDEX_COLS = ("code", "name", "price", "pct_chg", "change", "amount", "open", "prev_close", "high", "low")


def _fetch_index_em() -> pd.DataFrame:
    import akshare as ak

    raw = ak.index_zh_spot_em(symbol="沪深重要指数")
    return raw.rename(columns={
        "代码": "code", "名称": "name", "最新价": "price", "涨跌幅": "pct_chg",
        "涨跌额": "change", "成交额": "amount", "今开": "open",
        "昨收": "prev_close", "最高": "high", "最低": "low",
    })


def _fetch_index_sina() -> pd.DataFrame:
    import akshare as ak

    raw = ak.index_zh_spot_sina()
    out = raw.rename(columns={
        "最新价": "price", "涨跌幅": "pct_chg", "涨跌额": "change",
        "成交额": "amount", "今开": "open", "昨收": "prev_close",
        "最高": "high", "最低": "low",
    })
    # 新浪代码带 sh/sz 前缀，统一成 6 位
    out["code"] = raw["代码"].astype(str).str[-6:]
    out["name"] = raw["名称"]
    return out


def get_indexes() -> dict[str, Any]:
    """主要指数行情。东财 push2 限流时自动切新浪。"""

    def _producer() -> dict:
        errors: list[str] = []
        for fetch in (_fetch_index_em, _fetch_index_sina):
            try:
                df = fetch()
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{fetch.__name__}: {type(exc).__name__}")
                continue
            view = df[df["code"].astype(str).str.zfill(6).isin(_INDEX_WANTED)].copy()
            if view.empty:
                errors.append(f"{fetch.__name__}: 目标指数为空")
                continue
            view["code"] = view["code"].astype(str).str.zfill(6)
            return {
                "df": view[[c for c in _INDEX_COLS if c in view.columns]],
                "source": "em" if fetch is _fetch_index_em else "sina",
                "fetched_at": datetime.now().isoformat(timespec="seconds"),
            }
        raise RuntimeError("指数源全部失败: " + "; ".join(errors))

    payload, cached = cache.get_or_set("index:main", 10.0, _producer)
    df = payload["df"]
    # 按 _INDEX_WANTED 的顺序输出，保证前端顺序稳定
    order = {k: i for i, k in enumerate(_INDEX_WANTED)}
    df = df.assign(_o=df["code"].map(order)).sort_values("_o").drop(columns="_o")
    return {
        "meta": {
            "cached": cached,
            "source": payload["source"],
            "fetched_at": payload["fetched_at"],
            "count": len(df),
        },
        "rows": _records(df),
    }
