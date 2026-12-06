"""数据导出：把任意核心数据集生成为 Excel 下载。

复用各 service 的现有函数，不做新的数据获取逻辑——
导出永远是"当前缓存/数据库里那份数据"，保证界面与文件一致。

openpyxl 已随依赖安装（akshare 需要），无需额外安装。
"""

from __future__ import annotations

import io
from datetime import datetime
from urllib.parse import quote

import pandas as pd
from fastapi import HTTPException

from . import etf as etf_svc
from . import lhb as lhb_svc
from . import spot as spot_svc
from . import valuation as val_svc
from .fund import get_fund_rank

__all__ = ["EXPORTERS", "export_dataset", "EXPORT_FILENAME_DATE"]

DATASET_LABELS: dict[str, str] = {}


def _rows_to_df(rows: list[dict]) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows)


def _export_spot(**args) -> pd.DataFrame:
    res = spot_svc.query_spot(
        sort=args.get("sort", "amount"),
        order=args.get("order", "desc"),
        limit=5000,
        q=args.get("q"),
        with_finance=True,
        export_all=True,
    )
    DATASET_LABELS["spot"] = f"全市场快照({res['meta'].get('universe')}只)"
    return _rows_to_df(res["rows"])


def _export_fund_rank(**args) -> pd.DataFrame:
    res = get_fund_rank(
        fund_type=args.get("type", "全部"),
        sort=args.get("sort", "y1"),
        order=args.get("order", "desc"),
        q=args.get("q"),
        share=args.get("share", "全部"),
        limit=20000,
        export_all=True,
    )
    DATASET_LABELS["fund_rank"] = f"基金排行({res['meta'].get('type')},{res['meta'].get('matched')}只)"
    return _rows_to_df(res["rows"])


def _export_industry(**args) -> pd.DataFrame:
    res = val_svc.get_industry_valuation(min_count=int(args.get("min_count", 3)))
    DATASET_LABELS["industry"] = f"行业估值({res['meta'].get('industries')}个)"
    return _rows_to_df(res["rows"])


def _export_lhb(**args) -> pd.DataFrame:
    res = lhb_svc.get_lhb(days=int(args.get("days", 7)), limit=500)
    DATASET_LABELS["lhb"] = f"龙虎榜({res['meta'].get('days')}日)"
    return _rows_to_df(res["rows"])


def _export_board(**args) -> pd.DataFrame:
    from .board import get_board

    res = get_board(kind=args.get("kind", "concept"), sort="pct_chg", limit=500)
    DATASET_LABELS["board"] = f"{args.get('kind', 'concept')}板块"
    return _rows_to_df(res["rows"])


def _export_etf(**args) -> pd.DataFrame:
    res = etf_svc.get_etf_list(limit=None)
    DATASET_LABELS["etf"] = f"ETF列表({res['meta'].get('total')}只)"
    return _rows_to_df(res["rows"])


def _export_watchlist(**args) -> pd.DataFrame:
    res = spot_svc.watchlist_quotes()
    DATASET_LABELS["watchlist"] = f"自选股({len(res['rows'])}只)"
    return _rows_to_df(res["rows"])


EXPORTERS = {
    "spot": _export_spot,
    "fund_rank": _export_fund_rank,
    "industry": _export_industry,
    "lhb": _export_lhb,
    "board": _export_board,
    "etf": _export_etf,
    "watchlist": _export_watchlist,
}


def export_dataset(dataset: str, params: dict | None = None) -> tuple[io.BytesIO, str]:
    """返回 (Excel 二进制流, 文件名)。数据集不存在时抛 404 由路由转换。"""
    fn = EXPORTERS.get(dataset)
    if not fn:
        raise HTTPException(status_code=404, detail=f"未知数据集: {dataset}，可选 {sorted(EXPORTERS)}")

    df = fn(**(params or {}))
    if df is None or df.empty:
        raise HTTPException(status_code=404, detail=f"{dataset} 暂无数据")

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name=dataset[:31])

    date_tag = datetime.now().strftime("%Y%m%d_%H%M")
    label = DATASET_LABELS.get(dataset, dataset)
    filename = f"{dataset}_{label}_{date_tag}.xlsx"
    buf.seek(0)
    return buf, filename


def content_disposition(filename: str) -> str:
    """中文文件名按 RFC 5987 编码，否则浏览器乱码。"""
    ascii_name = filename.encode("ascii", "ignore").decode() or "export.xlsx"
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"
