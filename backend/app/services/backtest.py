"""选股结果回测。

回答一个问题：选股器跑出的组合，如果 N 天前等权买入持有到现在，
收益如何？跑不跑得赢沪深300？

实现约束（重要）：
- 全市场逐只拉历史 K 线要 40 分钟，不可行。所以只对**筛选结果**回测
  （上限 50 只），50 × ~200ms ≈ 10s，可接受。
- 每只复用 get_kline（多源降级 + 1h 缓存），第二次回测同区间几乎瞬时。
- 买入价 = hold_days 天前的收盘价（等权），组合净值 = mean(price_t / price_0)。
  不计手续费滑点——回测目的是比较相对强弱，不是模拟实盘。
- 基准 = 沪深300 同区间收盘价归一。

「胜率」两个口径都给：
- 跑赢天数比例：组合净值 > 基准净值的交易日占比
- 组内上涨占比：hold_days 到今天收盘仍为正收益的股票比例
"""

from __future__ import annotations

from datetime import datetime, timedelta, date
from typing import Any

import pandas as pd

from .kline import get_kline
from .screener import screen

__all__ = ["run_backtest"]

MAX_STOCKS = 50


def _benchmark(start: date, end: date) -> pd.DataFrame:
    """沪深300 日线。

    首选新浪（index_zh_daily_sina，非 push2 不受限流影响），
    东财 index_zh_daily_em 作备用——它走 push2，本机网络时常限流。
    """
    import akshare as ak

    last_err: Exception | None = None
    for fn, sym in ((ak.index_zh_daily_sina, "sh000300"), (ak.index_zh_daily_em, "sh000300")):
        try:
            df = fn(symbol=sym)
            df["date"] = pd.to_datetime(df["date"]).dt.date
            df = df[(df["date"] >= start) & (df["date"] <= end)]
            if not df.empty:
                return df[["date", "close"]].reset_index(drop=True)
        except Exception as exc:  # noqa: BLE001 - 尝试下一个源
            last_err = exc
    raise ValueError(f"沪深300 日线获取失败: {last_err}")


def run_backtest(
    filters: list[dict] | None,
    hold_days: int = 30,
    top: int = 20,
    sort: str = "roe",
    force: bool = False,
) -> dict[str, Any]:
    hold_days = max(5, min(int(hold_days), 250))
    top = max(2, min(int(top), MAX_STOCKS))

    # 1. 选股（复用 screener，排序取前 top 只）
    res = screen(filters=filters, sort=sort, order="desc", limit=top)
    picks = res["rows"]
    if not picks:
        raise ValueError("筛选结果为空，无法回测——先放宽条件")

    codes = [p["code"] for p in picks]
    names = {p["code"]: p["name"] for p in picks}

    # 2. 逐只拉日K（get_kline 自带缓存与降级；多拉余量防休市）
    need = hold_days + 15
    tails: dict[str, list[dict]] = {}
    names_kept: dict[str, str] = {}
    start_dates: list[date] = []
    failures: list[str] = []

    for code in codes:
        try:
            kl = get_kline(code, days=need)
            rows = kl.get("rows") or []
            if len(rows) < hold_days + 2:
                continue  # 数据不足（次新/停牌长），剔除
            tail = rows[-(hold_days + 1):]
            base = float(tail[0]["close"])
            if base <= 0:
                continue
            tails[code] = tail
            names_kept[code] = names.get(code, code)
            start_dates.append(pd.to_datetime(tail[0]["date"]).date())
        except Exception as exc:  # noqa: BLE001 - 单只失败剔除，但记录原因便于诊断
            failures.append(f"{code}: {type(exc).__name__} {str(exc)[:80]}")
            continue

    if len(tails) < 2:
        raise ValueError(
            "有效历史数据不足 2 只，回测失败。各股失败原因: "
            + " | ".join(failures[:5])
        )

    # 3. 对齐：截齐到最短（个别停牌长度差异），日期锚取第一只
    n = min(len(t) for t in tails.values())
    anchor_code = next(c for c, t in tails.items() if len(t) == n)
    dates = [str(r["date"]) for r in tails[anchor_code][-n:]]

    aligned: dict[str, list[float]] = {}
    for code, tail in tails.items():
        base = float(tail[0]["close"])
        aligned[code] = [float(r["close"]) / base for r in tail[-n:]]

    port = pd.DataFrame(aligned).mean(axis=1)  # 等权组合净值

    # 4. 基准
    bench_vals: list[float] | None = None
    bench_ret = None
    try:
        bdf = _benchmark(min(start_dates), date.today())
        # 盘中时指数日线没有今天的盘中值（收盘后才有），
        # 允许基准比组合短：取基准最后 n_bench 根归一，比较时再截齐
        bt = bdf["close"].iloc[-n:].reset_index(drop=True)
        base = float(bt.iloc[0])
        if base > 0:
            bench_vals = [round(float(v) / base, 4) for v in bt]
            bench_ret = round((bench_vals[-1] - 1) * 100, 2)
    except Exception:  # noqa: BLE001 - 基准失败不阻塞组合结果
        bench_vals = None

    port_ret = round((float(port.iloc[-1]) - 1) * 100, 2)
    port_curve = [round(float(v), 4) for v in port]

    win_days = None
    if bench_vals:
        # 盘中时指数日线缺今日一根，组合比基准长 → 截齐到共同长度再比
        m = min(len(port_curve), len(bench_vals))
        win_days = round(
            sum(1 for p, b in zip(port_curve[-m:], bench_vals[-m:]) if p >= b) / m * 100, 1
        )
        port_curve = port_curve[-m:]
        dates = dates[-m:]

    stock_rets = []
    for code, vals in aligned.items():
        stock_rets.append({
            "code": code,
            "name": names_kept.get(code, code),
            "return": round((vals[-1] - 1) * 100, 2),
        })
    stock_rets.sort(key=lambda x: -x["return"])
    up_ratio = round(sum(1 for s in stock_rets if s["return"] > 0) / len(stock_rets) * 100, 1)

    return {
        "meta": {
            "hold_days": hold_days,
            "stocks": len(aligned),
            "start": dates[0] if dates else None,
            "end": dates[-1] if dates else None,
            "sort": sort,
            "failures": failures[:10],
            "fetched_at": datetime.now().isoformat(timespec="seconds"),
            "note": "等权买入不计手续费；剔除历史不足与停牌异常个股",
        },
        "summary": {
            "portfolio_return": port_ret,
            "benchmark_return": bench_ret,
            "excess": round(port_ret - bench_ret, 2) if bench_ret is not None else None,
            "win_days_pct": win_days,
            "up_ratio": up_ratio,
        },
        "curves": {
            "dates": dates or [],
            "portfolio": port_curve,
            "benchmark": bench_vals,
        },
        "rows": stock_rets,
    }
