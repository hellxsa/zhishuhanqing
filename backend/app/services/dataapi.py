"""对外数据接口。

目的：把这套系统积累的数据喂给你的 Python 分析脚本（AlphaQuant 的数据地基）。

两种用法（见 docs/DATA.md）：
    1. HTTP：GET /api/data/{dataset}?format=json|csv
    2. 直读：DuckDB 是单写者，服务运行时外部进程只能 read_only=True 打开，
       或直接走本接口（服务内部已处理锁）。

数据集：
    spot      fact_spot 最新交易日全量截面（5581 行 × 36 列）
    daily     fact_daily 日线（按 start/end 过滤，数据随快照与选股落库积累）
    finance   fact_finance 最新报告期财务
    board     概念+行业板块实时（不落库，走缓存实时取）
    fund_rank 场外基金排行全量（export_all，20839 行）

CSV 一律 utf-8-sig：带 BOM，Excel 双击打开中文不乱码。
"""

from __future__ import annotations

import io
import json
from datetime import date, datetime
from typing import Any

import pandas as pd

from ..store.duck import store

__all__ = ["DATASETS", "get_dataset", "dataset_frame"]

DATASETS = ("spot", "daily", "finance", "board", "fund_rank")


def _frame_spot(args: dict) -> pd.DataFrame:
    d = args.get("date")
    return store.load_spot(d) if d else store.load_spot()


def _frame_daily(args: dict) -> pd.DataFrame:
    start = args.get("start")
    end = args.get("end")
    df = store.query_table("fact_daily", start=start, end=end)
    if not df.empty:
        df = df.sort_values(["date", "key"])
    return df


def _frame_finance(args: dict) -> pd.DataFrame:
    period = args.get("date")  # 报告期，如 2026-09-30
    return store.load_finance(period) if period else store.load_finance()


def _frame_board(args: dict) -> pd.DataFrame:
    from .board import get_board

    kind = args.get("kind", "concept")
    res = get_board(kind=kind, sort="pct_chg", limit=1000)
    return pd.DataFrame(res["rows"])


def _frame_fund_rank(args: dict) -> pd.DataFrame:
    from .fund import get_fund_rank

    res = get_fund_rank(
        fund_type=args.get("type", "全部"),
        sort=args.get("sort", "y1"),
        order=args.get("order", "desc"),
        q=args.get("q"),
        share=args.get("share", "全部"),
        export_all=True,
    )
    return pd.DataFrame(res["rows"])


_FETCHERS = {
    "spot": _frame_spot,
    "daily": _frame_daily,
    "finance": _frame_finance,
    "board": _frame_board,
    "fund_rank": _frame_fund_rank,
}


def dataset_frame(dataset: str, args: dict | None = None) -> pd.DataFrame:
    if dataset not in DATASETS:
        raise ValueError(f"dataset 必须是 {list(DATASETS)} 之一")
    return _FETCHERS[dataset](args or {})


def get_dataset(dataset: str, fmt: str = "json", args: dict | None = None) -> dict[str, Any]:
    args = dict(args or {})
    fmt = (fmt or "json").lower()
    if fmt not in ("json", "csv"):
        raise ValueError("format 只支持 json / csv")

    df = dataset_frame(dataset, args)
    meta = {
        "dataset": dataset,
        "rows": int(len(df)),
        "columns": list(df.columns),
        "fetched_at": datetime.now().isoformat(timespec="seconds"),
        "args": {k: str(v) for k, v in args.items() if v is not None},
    }

    if fmt == "csv":
        buf = io.StringIO()
        df.to_csv(buf, index=False, encoding="utf-8-sig")
        return {"meta": meta, "csv": buf.getvalue()}

    clean = df.astype(object).where(pd.notna(df), None)
    return {
        "meta": meta,
        "rows": clean.to_dict(orient="records"),
        "csv": None,
    }
