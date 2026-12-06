"""个股深度页数据源探测（T-401）。

个股页要拼 8 个维度，每个维度可能来自不同服务商、不同节点。
V0.2 板块全挂、V0.3 选股全通，证明不能按服务商一刀切，必须逐个验。

用法:
    python scripts/probe_detail.py
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timedelta
from pathlib import Path

REPORT = Path(__file__).resolve().parent.parent / "probe_detail.json"

STOCK = "600519"       # 贵州茅台
XQ_STOCK = "SH600519"
PERIOD = "20260930"


def probe(dim: str, label: str, fn, **kwargs) -> dict:
    started = time.perf_counter()
    rec = {"dim": dim, "label": label, "status": "unknown",
           "elapsed_ms": None, "rows": None, "columns": [], "error": None, "sample": None}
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
        rec["error"] = f"{type(exc).__name__}: {str(exc)[:150]}"
    return rec


def main() -> None:
    import akshare as ak

    today = datetime.now()
    t = today.strftime("%Y%m%d")
    t1 = (today - timedelta(days=1)).strftime("%Y%m%d")
    week = (today - timedelta(days=7)).strftime("%Y%m%d")

    tasks = [
        ("概况", "个股信息-东财", ak.stock_individual_info_em, {"symbol": STOCK}),
        ("概况", "公司概况-雪球", ak.stock_individual_basic_info_xq, {"symbol": XQ_STOCK}),
        ("财务", "财务摘要-新浪", ak.stock_financial_abstract, {"symbol": STOCK}),
        ("股东", "股东户数-全市场", ak.stock_zh_a_gdhs, {"symbol": PERIOD}),
        ("股东", "十大流通股东", ak.stock_gdfx_free_top_10_em,
         {"symbol": "sh600519", "date": PERIOD}),
        ("资金", "个股资金流-同花顺", ak.stock_fund_flow_individual_ths, {"symbol": "即时"}),
        ("龙虎榜", "龙虎榜明细", ak.stock_lhb_detail_em, {"start_date": week, "end_date": t}),
        ("研报", "个股研报-东财", ak.stock_research_report_em, {"symbol": STOCK}),
        ("公告", "公告-东财", ak.stock_notice_report, {"symbol": "全部", "date": t}),
        ("公告", "公告-巨潮", ak.stock_zh_a_disclosure_report_cninfo,
         {"symbol": STOCK, "market": "沪深京", "start_date": week, "end_date": t}),
        ("两融", "两融明细-沪市", ak.stock_margin_detail_sse, {"date": t1}),
        ("分红", "分红配送-东财", ak.stock_fhps_detail_em, {"symbol": STOCK}),
    ]

    print(f"个股深度页数据源探测 {today:%Y-%m-%d %H:%M:%S}  标的 {STOCK}")
    print("=" * 104)

    records = []
    for dim, label, fn, kwargs in tasks:
        rec = probe(dim, label, fn, **kwargs)
        records.append(rec)
        flag = {"ok": "OK   ", "empty": "EMPTY", "error": "FAIL ", "none": "NONE ", "unknown": "?    "}[rec["status"]]
        cost = f"{rec['elapsed_ms']:>8.0f}ms" if rec["elapsed_ms"] is not None else "       -"
        rows = f"{rec['rows']:>5d}行" if rec["rows"] is not None else "     -"
        print(f"[{flag}] {dim:<6} {label:<18} {cost} {rows}")
        if rec["status"] == "error":
            print(f"         └─ {rec['error']}")
        elif rec["columns"]:
            print(f"         └─ {len(rec['columns'])}列: {', '.join(rec['columns'][:9])}")

    print("=" * 104)

    # 按维度收敛结论
    dims: dict[str, list[str]] = {}
    for r in records:
        dims.setdefault(r["dim"], [])
        if r["status"] in ("ok", "empty"):
            dims[r["dim"]].append(r["label"])

    print("各维度可用性:")
    for dim, srcs in dims.items():
        print(f"  {dim:<6} {'✅ ' + ', '.join(srcs) if srcs else '❌ 无可用源'}")

    ok = sum(1 for r in records if r["status"] == "ok")
    print(f"\n可用 {ok}/{len(records)}")

    REPORT.write_text(
        json.dumps({"probed_at": today.isoformat(timespec="seconds"),
                    "stock": STOCK, "summary": {"ok": ok, "total": len(records)},
                    "by_dim": dims, "records": records},
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"报告: {REPORT}")


if __name__ == "__main__":
    main()
