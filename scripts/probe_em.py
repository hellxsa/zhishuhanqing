"""东财板块 / 涨停 / 资金流 / 龙虎榜接口可用性探测（T-201）。

背景：本机出口 IP 被东财 push2 长期限流（实时行情全不可用）。
V0.2 的板块与复盘模块几乎全依赖东财，必须先确认这些接口走的是
不同域名还是同一个受限节点，再决定数据源方案。

用法:
    python scripts/probe_em.py
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timedelta
from pathlib import Path

REPORT = Path(__file__).resolve().parent.parent / "probe_em.json"


def probe(name: str, label: str, fn, **kwargs) -> dict:
    started = time.perf_counter()
    rec = {
        "name": name, "label": label, "kwargs": kwargs,
        "status": "unknown", "elapsed_ms": None, "rows": None,
        "columns": [], "error": None, "sample": None,
    }
    try:
        df = fn(**kwargs)
        rec["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 1)
        if df is None:
            rec["status"] = "none"
            rec["error"] = "返回 None"
            return rec
        rec["rows"] = int(len(df))
        rec["columns"] = [str(c) for c in df.columns]
        rec["status"] = "empty" if len(df) == 0 else "ok"
        if len(df):
            rec["sample"] = json.loads(json.dumps(df.head(1).to_dict(orient="records"), default=str))
    except Exception as exc:  # noqa: BLE001
        rec["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 1)
        rec["status"] = "error"
        rec["error"] = f"{type(exc).__name__}: {str(exc)[:200]}"
    return rec


def main() -> None:
    import akshare as ak

    today = datetime.now()
    t = today.strftime("%Y%m%d")
    week_ago = (today - timedelta(days=7)).strftime("%Y%m%d")

    tasks = [
        ("stock_board_concept_name_em", "概念板块列表", ak.stock_board_concept_name_em, {}),
        ("stock_board_industry_name_em", "行业板块列表", ak.stock_board_industry_name_em, {}),
        ("stock_board_concept_spot_em", "概念板块实时", ak.stock_board_concept_spot_em, {"symbol": "可燃冰"}),
        ("stock_board_industry_cons_em", "行业成份股", ak.stock_board_industry_cons_em, {"symbol": "半导体"}),
        ("stock_zt_pool_em", "涨停股池", ak.stock_zt_pool_em, {"date": t}),
        ("stock_zt_pool_zbgc_em", "炸板股池", ak.stock_zt_pool_zbgc_em, {"date": t}),
        ("stock_fund_flow_market_em", "大盘资金流", ak.stock_fund_flow_market_em, {}),
        ("stock_fund_flow_industry_ths", "行业资金流-同花顺", ak.stock_fund_flow_industry_ths, {"symbol": "即时"}),
        ("stock_fund_flow_individual_rank_em", "个股资金流排名", ak.stock_fund_flow_individual_rank_em, {"indicator": "5日"}),
        ("stock_lhb_detail_em", "龙虎榜明细", ak.stock_lhb_detail_em, {"start_date": week_ago, "end_date": t}),
    ]

    print(f"东财能力探测 {today:%Y-%m-%d %H:%M:%S}")
    print("=" * 96)

    records = []
    for name, label, fn, kwargs in tasks:
        rec = probe(name, label, fn, **kwargs)
        records.append(rec)
        flag = {"ok": "OK   ", "empty": "EMPTY", "error": "FAIL ", "none": "NONE ", "unknown": "?    "}[rec["status"]]
        cost = f"{rec['elapsed_ms']:>8.0f}ms" if rec["elapsed_ms"] is not None else "       -"
        rows = f"{rec['rows']:>5d}行" if rec["rows"] is not None else "     -"
        print(f"[{flag}] {label:<16} {name:<36} {cost} {rows}")
        if rec["status"] == "error":
            print(f"         └─ {rec['error']}")
        elif rec["columns"]:
            print(f"         └─ {len(rec['columns'])}列: {', '.join(rec['columns'][:10])}")

    ok = sum(1 for r in records if r["status"] == "ok")
    print("=" * 96)
    print(f"可用 {ok}/{len(records)}")

    REPORT.write_text(
        json.dumps({
            "probed_at": today.isoformat(timespec="seconds"),
            "summary": {"ok": ok, "total": len(records)},
            "records": records,
        }, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"报告: {REPORT}")


if __name__ == "__main__":
    main()
