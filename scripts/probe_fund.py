"""ETF 与场外基金数据源探测（T-1101）。

用户实际持仓含场内红利ETF(510880/512890)与场外主动基金，
ETF 行情很可能和股票一样受东财 push2 限制，先探明再设计。

用法:
    python scripts/probe_fund.py
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timedelta
from pathlib import Path

REPORT = Path(__file__).resolve().parent.parent / "probe_fund.json"


def probe(dim: str, label: str, fn, **kwargs) -> dict:
    started = time.perf_counter()
    rec = {"dim": dim, "label": label, "status": "unknown", "elapsed_ms": None,
           "rows": None, "cols": None, "columns": [], "error": None, "sample": None}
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
    end = today.strftime("%Y%m%d")
    start = (today - timedelta(days=120)).strftime("%Y%m%d")

    tasks = [
        ("ETF实时", "ETF实时-东财", ak.fund_etf_spot_em, {}),
        ("ETF实时", "ETF实时-同花顺", ak.fund_etf_spot_ths, {"date": ""}),
        ("ETF行情", "ETF分类-新浪", ak.fund_etf_category_sina, {"symbol": "ETF基金"}),
        ("ETF历史", "红利ETF历史-东财", ak.fund_etf_hist_em,
         {"symbol": "510880", "period": "daily", "start_date": start, "end_date": end, "adjust": "qfq"}),
        ("ETF历史", "红利ETF历史-新浪", ak.fund_etf_hist_sina, {"symbol": "sh510880"}),
        ("ETF其他", "红利ETF分红-新浪", ak.fund_etf_dividend_sina, {"symbol": "sh510880"}),
        ("ETF其他", "沪深300ETF持仓-腾讯", ak.fund_etf_holdings_tx, {"symbol": "510300"}),
        ("场外基金", "基金排行-东财", ak.fund_open_fund_rank_em, {"symbol": "全部"}),
        ("场外基金", "国富QDII净值-东财", ak.fund_open_fund_info_em,
         {"symbol": "006373", "indicator": "单位净值走势"}),
        ("场外基金", "主动基金净值-东财", ak.fund_open_fund_info_em,
         {"symbol": "002563", "indicator": "单位净值走势"}),
    ]

    print(f"ETF/基金数据源探测 {today:%Y-%m-%d %H:%M:%S}")
    print("=" * 100)

    records = []
    for dim, label, fn, kwargs in tasks:
        rec = probe(dim, label, fn, **kwargs)
        records.append(rec)
        flag = {"ok": "OK   ", "empty": "EMPTY", "error": "FAIL ", "none": "NONE ", "unknown": "?    "}[rec["status"]]
        cost = f"{rec['elapsed_ms']:>8.0f}ms" if rec["elapsed_ms"] is not None else "       -"
        shape = f"{rec['rows']:>4d}行×{rec['cols']:>2d}列" if rec["rows"] is not None else "       -"
        print(f"[{flag}] {dim:<6} {label:<20} {cost} {shape}")
        if rec["status"] == "error":
            print(f"         └─ {rec['error']}")
        elif rec["columns"]:
            print(f"         └─ {', '.join(rec['columns'][:10])}")

    print("=" * 100)
    dims: dict[str, list[str]] = {}
    for r in records:
        dims.setdefault(r["dim"], [])
        if r["status"] in ("ok", "empty"):
            dims[r["dim"]].append(r["label"])
    for dim, srcs in dims.items():
        print(f"  {dim:<8} {'✅ ' + ', '.join(srcs) if srcs else '❌ 无可用源'}")

    ok = sum(1 for r in records if r["status"] == "ok")
    print(f"\n可用 {ok}/{len(records)}")

    REPORT.write_text(json.dumps({
        "probed_at": today.isoformat(timespec="seconds"),
        "by_dim": dims, "summary": {"ok": ok, "total": len(records)}, "records": records,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"报告: {REPORT}")


if __name__ == "__main__":
    main()
