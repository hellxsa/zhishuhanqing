"""备用数据源探针

东方财富 push2 被限流时，验证新浪 / 腾讯能否顶上来。
只调用非东财域名，避免影响东财限流恢复。

用法:
    python scripts/probe_fallback.py
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timedelta
from pathlib import Path

REPORT_PATH = Path(__file__).resolve().parent.parent / "probe_fallback.json"


def run(name: str, label: str, fn, **kwargs) -> dict:
    started = time.perf_counter()
    rec = {"name": name, "label": label, "kwargs": kwargs, "status": "unknown",
           "elapsed_ms": None, "rows": None, "columns": [], "error": None, "sample": None}
    try:
        df = fn(**kwargs)
        rec["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 1)
        rec["rows"] = int(len(df))
        rec["columns"] = [str(c) for c in df.columns]
        rec["status"] = "empty" if len(df) == 0 else "ok"
        if len(df) > 0:
            rec["sample"] = json.loads(json.dumps(df.head(1).to_dict(orient="records"), default=str))
    except Exception as exc:  # noqa: BLE001
        rec["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 1)
        rec["status"] = "error"
        rec["error"] = f"{type(exc).__name__}: {exc}"
    return rec


def main() -> None:
    import akshare as ak

    end = datetime.now().strftime("%Y%m%d")
    start = (datetime.now() - timedelta(days=60)).strftime("%Y%m%d")

    tasks = [
        ("stock_zh_a_spot_tx", "腾讯-全市场实时", ak.stock_zh_a_spot_tx, {}),
        ("stock_zh_a_hist_tx", "腾讯-日K", ak.stock_zh_a_hist_tx,
         {"symbol": "sz000001", "start_date": start, "end_date": end, "adjust": "qfq"}),
        ("stock_zh_a_hist_sina", "新浪-日K", ak.stock_zh_a_hist_sina,
         {"symbol": "sz000001", "period": "daily", "start_date": start, "end_date": end}),
        ("stock_zh_a_hist_min_sina", "新浪-分钟线", ak.stock_zh_a_hist_min_sina,
         {"symbol": "sz000001", "period": "5"}),
    ]

    print(f"备用源探测 {datetime.now():%H:%M:%S}")
    print("=" * 90)
    records = []
    for name, label, fn, kwargs in tasks:
        rec = run(name, label, fn, **kwargs)
        records.append(rec)
        flag = {"ok": "OK  ", "empty": "EMPTY", "error": "FAIL", "unknown": "?   "}[rec["status"]]
        cost = f"{rec['elapsed_ms']:>9.1f}ms" if rec["elapsed_ms"] is not None else "        -"
        rows = f"{rec['rows']:>6d}行" if rec["rows"] is not None else "      -"
        print(f"[{flag}] {label:<16} {name:<26} {cost} {rows}")
        if rec["status"] == "error":
            print(f"        └─ {rec['error'][:180]}")
        elif rec["columns"]:
            print(f"        └─ {', '.join(rec['columns'][:14])}")
            print(f"        └─ {json.dumps(rec['sample'][0], ensure_ascii=False)[:260]}")

    REPORT_PATH.write_text(json.dumps({"probed_at": datetime.now().isoformat(timespec="seconds"),
                                       "records": records}, ensure_ascii=False, indent=2),
                           encoding="utf-8")
    print("=" * 90)
    print(f"报告: {REPORT_PATH}")


if __name__ == "__main__":
    main()
