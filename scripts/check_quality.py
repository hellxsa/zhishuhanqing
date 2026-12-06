"""主力源（腾讯）数据质量检查

东财 push2 在本机环境下持续限流，腾讯 spot 成为主力源，
需要确认它的字段完整度、覆盖范围与数值合理性。

用法:
    python scripts/check_quality.py
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import akshare as ak

REPORT_PATH = Path(__file__).resolve().parent.parent / "quality_report.json"


def main() -> None:
    started = time.perf_counter()
    df = ak.stock_zh_a_spot_tx()
    elapsed = round((time.perf_counter() - started) * 1000, 1)

    print(f"腾讯 spot: {len(df)} 行 × {df.shape[1]} 列, {elapsed}ms")
    print("=" * 80)

    print("字段清单:")
    for i, c in enumerate(df.columns):
        print(f"  {i:>2} {c:<14} dtype={df[c].dtype}")

    print("\n关键字段非空率:")
    for c in df.columns:
        non_null = df[c].notna().sum()
        # 空字符串也算缺失
        blank = (df[c].astype(str).str.strip() == "").sum() if df[c].dtype == object else 0
        valid = non_null - blank
        print(f"  {c:<14} {valid:>5}/{len(df)}  {valid / len(df) * 100:>5.1f}%")

    print("\n市场分布（按 code 前缀）:")
    prefix = df["code"].astype(str).str[:3]
    print(prefix.value_counts().head(10).to_string())

    if "zdf" in df.columns:
        pct = df["zdf"].astype(float)
        print("\n涨跌幅分布:")
        print(f"  正常区间(-11%~11%): {pct.between(-11, 11).mean() * 100:.2f}%")
        print(f"  涨停附近(>=9.8%):   {(pct >= 9.8).sum()} 只")
        print(f"  跌停附近(<=-9.8%):  {(pct <= -9.8).sum()} 只")
        print(f"  停牌/异常(==0):     {(pct == 0).sum()} 只")

    print("\n样例（按成交额排序前 3 只）:")
    amt_col = "turnover" if "turnover" in df.columns else None
    if amt_col:
        top = df.copy()
        top[amt_col] = top[amt_col].astype(float)
        sample = top.nlargest(3, amt_col)
        print(sample.to_string(index=False, max_colwidth=12))
    else:
        print(df.head(3).to_string(index=False, max_colwidth=12))

    REPORT_PATH.write_text(
        json.dumps(
            {
                "rows": len(df),
                "cols": df.shape[1],
                "elapsed_ms": elapsed,
                "columns": [str(c) for c in df.columns],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
