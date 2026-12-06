"""三大财务报表数据源探测（T-501）。

详情页目前只有 ROE/毛利率等摘要指标，缺完整三表。
东财个股类接口多次走 push2 失效，报表接口必须先验证再设计。

用法:
    python scripts/probe_report.py
"""

from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path

REPORT = Path(__file__).resolve().parent.parent / "probe_report_sheet.json"

EM_CODE = "SH600519"
SINA_CODE = "sh600519"


def probe(label: str, fn, **kwargs) -> dict:
    started = time.perf_counter()
    rec = {"label": label, "status": "unknown", "elapsed_ms": None,
           "rows": None, "cols": None, "columns": [], "error": None}
    try:
        df = fn(**kwargs)
        rec["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 1)
        if df is None:
            rec["status"] = "none"
            rec["error"] = "返回 None"
            return rec
        rec["rows"] = int(len(df))
        rec["cols"] = int(df.shape[1]) if hasattr(df, "shape") else None
        rec["columns"] = [str(c) for c in df.columns]
        rec["status"] = "empty" if len(df) == 0 else "ok"
    except Exception as exc:  # noqa: BLE001
        rec["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 1)
        rec["status"] = "error"
        rec["error"] = f"{type(exc).__name__}: {str(exc)[:140]}"
    return rec


def main() -> None:
    import akshare as ak

    tasks = [
        ("东财-资产负债表", ak.stock_balance_sheet_by_report_em, {"symbol": EM_CODE}),
        ("东财-利润表", ak.stock_profit_sheet_by_report_em, {"symbol": EM_CODE}),
        ("东财-现金流量表", ak.stock_cash_flow_sheet_by_report_em, {"symbol": EM_CODE}),
        ("新浪-资产负债表", ak.stock_financial_report_sina,
         {"symbol": SINA_CODE, "indicator": "资产负债表"}),
        ("新浪-利润表", ak.stock_financial_report_sina,
         {"symbol": SINA_CODE, "indicator": "利润表"}),
        ("新浪-现金流量表", ak.stock_financial_report_sina,
         {"symbol": SINA_CODE, "indicator": "现金流量表"}),
    ]

    print(f"三大报表数据源探测 {datetime.now():%Y-%m-%d %H:%M:%S}  标的 {EM_CODE}")
    print("=" * 92)

    records = []
    for label, fn, kwargs in tasks:
        rec = probe(label, fn, **kwargs)
        records.append(rec)
        flag = {"ok": "OK   ", "empty": "EMPTY", "error": "FAIL ", "none": "NONE ", "unknown": "?    "}[rec["status"]]
        cost = f"{rec['elapsed_ms']:>8.0f}ms" if rec["elapsed_ms"] is not None else "       -"
        shape = f"{rec['rows']:>4d}行×{rec['cols']:>3d}列" if rec["rows"] is not None else "        -"
        print(f"[{flag}] {label:<18} {cost} {shape}")
        if rec["status"] == "error":
            print(f"         └─ {rec['error']}")
        elif rec["columns"]:
            print(f"         └─ 前 10 列: {', '.join(rec['columns'][:10])}")

    print("=" * 92)
    em_ok = [r["label"] for r in records[:3] if r["status"] == "ok"]
    sina_ok = [r["label"] for r in records[3:] if r["status"] == "ok"]
    print(f"东财可用: {', '.join(em_ok) if em_ok else '全不可用'}")
    print(f"新浪可用: {', '.join(sina_ok) if sina_ok else '全不可用'}")
    if em_ok:
        print("推荐数据源: 东财（字段为英文标准名，便于映射）")
    elif sina_ok:
        print("推荐数据源: 新浪（中文列名，需按需映射）")
    else:
        print("结论: 两家都不可用，报表维度需降级或改用手工录入")

    REPORT.write_text(
        json.dumps({"probed_at": datetime.now().isoformat(timespec="seconds"),
                    "em_ok": em_ok, "sina_ok": sina_ok, "records": records},
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"\n报告: {REPORT}")


if __name__ == "__main__":
    main()
