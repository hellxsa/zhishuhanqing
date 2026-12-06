"""akshare 接口健康探针

逐个调用 V0.1 需要的核心接口，记录耗时、行数、字段、空返回情况，
用于验证产品设计中的假设，并把结果落盘为 probe_report.json。

用法:
    python scripts/probe.py
"""

from __future__ import annotations

import json
import time
import traceback
from datetime import datetime, timedelta
from pathlib import Path

REPORT_PATH = Path(__file__).resolve().parent.parent / "probe_report.json"


def probe(name: str, label: str, fn, **kwargs) -> dict:
    """执行单个接口探测，任何异常都转成记录而不是中断整体流程。"""
    started = time.perf_counter()
    record = {
        "name": name,
        "label": label,
        "kwargs": kwargs,
        "status": "unknown",
        "elapsed_ms": None,
        "rows": None,
        "cols": None,
        "columns": [],
        "empty": None,
        "error": None,
        "sample": None,
    }
    try:
        df = fn(**kwargs)
        record["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 1)
        if df is None:
            record["status"] = "none_returned"
            record["error"] = "function returned None"
            return record
        record["rows"] = int(len(df))
        record["cols"] = int(df.shape[1]) if hasattr(df, "shape") else None
        record["columns"] = [str(c) for c in df.columns]
        record["empty"] = bool(len(df) == 0)
        record["status"] = "empty" if len(df) == 0 else "ok"
        if len(df) > 0:
            sample = df.head(2).to_dict(orient="records")
            record["sample"] = json.loads(json.dumps(sample, default=str))
    except Exception as exc:  # noqa: BLE001 - 探针需要吞掉所有异常
        record["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 1)
        record["status"] = "error"
        record["error"] = f"{type(exc).__name__}: {exc}"
        record["traceback"] = traceback.format_exc(limit=3)
    return record


def main() -> None:
    import akshare as ak

    today = datetime.now()
    start = (today - timedelta(days=90)).strftime("%Y%m%d")
    end = today.strftime("%Y%m%d")

    # 注意：akshare 1.20.46 起批量改名，旧名会抛 AttributeError 并提示新名
    tasks = [
        ("stock_zh_a_spot_em", "全市场实时截面", ak.stock_zh_a_spot_em, {}),
        ("stock_bid_ask_em", "五档盘口", ak.stock_bid_ask_em, {"symbol": "000001"}),
        (
            "stock_zh_a_hist_em",
            "日K前复权",
            ak.stock_zh_a_hist_em,
            {
                "symbol": "000001",
                "period": "daily",
                "start_date": start,
                "end_date": end,
                "adjust": "qfq",
            },
        ),
        (
            "stock_zh_a_hist_min_em",
            "5分钟线",
            ak.stock_zh_a_hist_min_em,
            {"symbol": "000001", "period": "5", "adjust": ""},
        ),
        ("stock_individual_info_em", "个股概况", ak.stock_individual_info_em, {"symbol": "000001"}),
        ("index_zh_spot_em", "指数实时", ak.index_zh_spot_em, {"symbol": "沪深重要指数"}),
        (
            "index_zh_daily_em",
            "指数日线",
            ak.index_zh_daily_em,
            {"symbol": "sh000001", "start_date": start, "end_date": end},
        ),
        ("calendar_trade_date_hist_sina", "交易日历", ak.calendar_trade_date_hist_sina, {}),
        ("stock_info_a_code_name", "A股代码名称", ak.stock_info_a_code_name, {}),
    ]

    print(f"akshare {ak.__version__}  |  探测时间 {datetime.now():%Y-%m-%d %H:%M:%S}")
    print("=" * 100)

    records = []
    for name, label, fn, kwargs in tasks:
        rec = probe(name, label, fn, **kwargs)
        records.append(rec)

        flag = {"ok": "OK  ", "empty": "EMPTY", "error": "FAIL", "none_returned": "NONE"}[rec["status"]]
        cost = f"{rec['elapsed_ms']:>8.1f}ms" if rec["elapsed_ms"] is not None else "       -"
        rows = f"{rec['rows']:>6d}行" if rec["rows"] is not None else "      -"
        print(f"[{flag}] {label:<14} {name:<28} {cost} {rows}")
        if rec["status"] == "error":
            print(f"        └─ {rec['error']}")
        elif rec["columns"]:
            print(f"        └─ {rec['cols']}字段: {', '.join(rec['columns'][:12])}"
                  + (" ..." if len(rec["columns"]) > 12 else ""))

    print("=" * 100)
    ok = sum(1 for r in records if r["status"] == "ok")
    print(f"成功 {ok}/{len(records)}")

    payload = {
        "akshare_version": ak.__version__,
        "probed_at": datetime.now().isoformat(timespec="seconds"),
        "summary": {"ok": ok, "total": len(records)},
        "records": records,
    }
    REPORT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"报告已写入: {REPORT_PATH}")


if __name__ == "__main__":
    main()
