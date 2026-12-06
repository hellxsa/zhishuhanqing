"""选股数据源探测（T-301）。

选股器需要三类数据：财务（ROE/增长）、估值（PE/PB 分位）、技术形态（新高/突破）。
T-201 已证明东财 push2 全线不可用，这里逐个确认候选接口能否在本机网络工作，
结论直接决定 V0.3 能支持哪些因子。

用法:
    python scripts/probe_screen.py
"""

from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path

REPORT = Path(__file__).resolve().parent.parent / "probe_screen.json"

# 最新可得报告期：2026Q3
REPORT_PERIOD = "20260930"


def probe(label: str, fn, **kwargs) -> dict:
    started = time.perf_counter()
    rec = {"label": label, "status": "unknown", "elapsed_ms": None,
           "rows": None, "columns": [], "error": None, "sample": None}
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
        rec["error"] = f"{type(exc).__name__}: {str(exc)[:160]}"
    return rec


def main() -> None:
    import akshare as ak

    tasks = [
        ("业绩报表(全市场)", ak.stock_yjbb_em, {"date": REPORT_PERIOD}),
        ("业绩快报(全市场)", ak.stock_yjkb_em, {"date": REPORT_PERIOD}),
        ("业绩预告(全市场)", ak.stock_yjyg_em, {"date": REPORT_PERIOD}),
        ("财务摘要(单只-新浪)", ak.stock_financial_abstract, {"symbol": "600519"}),
        ("关键指标(单只-同花顺)", ak.stock_financial_key_indicator_ths, {"symbol": "600519"}),
        ("指数市盈率(乐咕)", ak.stock_index_pe_lg, {"symbol": "沪深300"}),
        ("个股估值(百度)", ak.stock_zh_valuation_baidu,
         {"symbol": "600519", "indicator": "总市值", "period": "近一年"}),
        ("创新高榜(同花顺)", ak.stock_rank_cxg_ths, {"symbol": "创月新高"}),
        ("向上突破榜(同花顺)", ak.stock_rank_xstp_ths, {"symbol": "500日均线"}),
        ("连续上涨榜(同花顺)", ak.stock_rank_lxsz_ths, {}),
    ]

    print(f"选股数据源探测 {datetime.now():%Y-%m-%d %H:%M:%S}  报告期 {REPORT_PERIOD}")
    print("=" * 100)

    records = []
    for label, fn, kwargs in tasks:
        rec = probe(label, fn, **kwargs)
        records.append(rec)
        flag = {"ok": "OK   ", "empty": "EMPTY", "error": "FAIL ", "none": "NONE ", "unknown": "?    "}[rec["status"]]
        cost = f"{rec['elapsed_ms']:>8.0f}ms" if rec["elapsed_ms"] is not None else "       -"
        rows = f"{rec['rows']:>5d}行" if rec["rows"] is not None else "     -"
        print(f"[{flag}] {label:<22} {cost} {rows}")
        if rec["status"] == "error":
            print(f"         └─ {rec['error']}")
        elif rec["columns"]:
            print(f"         └─ {len(rec['columns'])}列: {', '.join(rec['columns'][:12])}")

    ok = sum(1 for r in records if r["status"] == "ok")
    print("=" * 100)
    print(f"可用 {ok}/{len(records)}")

    # 按因子维度归纳，直接给 V0.3 的设计依据
    verdict = {
        "财务因子": [r["label"] for r in records[:5] if r["status"] == "ok"],
        "估值因子": [r["label"] for r in records[5:7] if r["status"] == "ok"],
        "形态因子": [r["label"] for r in records[7:] if r["status"] == "ok"],
    }
    print("\n可支撑的因子:")
    for dim, items in verdict.items():
        print(f"  {dim}: {', '.join(items) if items else '无（该维度需换源或降级）'}")

    REPORT.write_text(
        json.dumps({
            "probed_at": datetime.now().isoformat(timespec="seconds"),
            "report_period": REPORT_PERIOD,
            "summary": {"ok": ok, "total": len(records)},
            "verdict": verdict,
            "records": records,
        }, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"\n报告: {REPORT}")


if __name__ == "__main__":
    main()
