"""对外数据读取演示：两条路径各跑一遍。

    python scripts/read_data.py

路径 1：HTTP 接口（服务运行时，127.0.0.1:5555）
路径 2：直读 DuckDB —— 注意：服务运行时文件被读写连接**独占**，
即使 read_only=True 也打不开。直读请先停服务（或复制一份 db 文件）。

配套文档见 docs/DATA.md。
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:5555"


def via_http() -> pd.DataFrame:
    import requests

    r = requests.get(f"{BASE}/api/data/spot", params={"format": "csv"}, timeout=60)
    r.raise_for_status()
    return pd.read_csv(io.StringIO(r.text), encoding="utf-8-sig")


def via_duckdb() -> pd.DataFrame:
    import duckdb

    con = duckdb.connect(str(ROOT / "backend/data/gupiao.duckdb"), read_only=True)
    try:
        return con.execute(
            "SELECT * FROM fact_finance WHERE report_period = "
            "(SELECT max(report_period) FROM fact_finance)"
        ).df()
    finally:
        con.close()


def main() -> None:
    print("=" * 62)
    print("路径 1：HTTP /api/data/spot?format=csv")
    try:
        df = via_http()
        print(f"  {len(df)} 行 × {len(df.columns)} 列")
        top = df.sort_values("pct_chg", ascending=False).head(3)
        for _, r in top.iterrows():
            print(f"    {r['key']:<12} {r['name']:<10} {r['pct_chg']:>6.2f}%")
    except Exception as exc:  # noqa: BLE001
        print(f"  [跳过] 服务未运行或不可达：{exc}")

    print("=" * 62)
    print("路径 2：直读 DuckDB fact_finance（最新报告期）")
    try:
        fin = via_duckdb()
        period = fin["report_period"].iloc[0] if not fin.empty else "?"
        print(f"  {len(fin)} 行  报告期 {period}")
        low = fin[(fin["roe"] > 15) & (fin["revenue_yoy"] > 0)]
        low = low.sort_values("roe", ascending=False).head(5)
        for _, r in low.iterrows():
            print(f"    {r['key']:<12} {r['name']:<10} ROE {r['roe']:>7.2f}%  营收同比 {r['revenue_yoy']:>6.1f}%")
        print("  ↑ 高 ROE 高增长前 5（演示筛选口径；估值字段在 fact_spot，join key 即得）")
    except Exception as exc:  # noqa: BLE001
        print(f"  [跳过] DuckDB 不可读：{exc}")

    print("=" * 62)
    print("完成。字段口径与陷阱详见 docs/DATA.md")


if __name__ == "__main__":
    sys.exit(main())
