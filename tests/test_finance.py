"""财务适配器自检（T-302）。"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.adapters.base import FINANCE_COLUMNS  # noqa: E402
from app.adapters.finance import EmFinanceAdapter  # noqa: E402

CACHE = Path("/tmp/finance_20260930.csv")
PERIOD = "20260930"


def main() -> int:
    if not CACHE.exists():
        print(f"缺少缓存 {CACHE}")
        return 2

    raw = pd.read_csv(CACHE, dtype=str, keep_default_na=False)
    df = EmFinanceAdapter().transform(raw, PERIOD)
    failures: list[str] = []

    if list(df.columns) != list(FINANCE_COLUMNS):
        failures.append(f"列不符: {list(df.columns)}")
    if len(df) < 5000:
        failures.append(f"行数偏低: {len(df)}")
    if df["key"].duplicated().any():
        failures.append("key 重复")
    if set(df["market"].unique()) - {"SH", "SZ", "BJ"}:
        failures.append(f"市场取值异常: {df['market'].unique()}")
    if (df["report_period"] != "2026-09-30").any():
        failures.append("report_period 格式错误")
    if df["code"].str.len().ne(6).any():
        failures.append("存在非 6 位代码")
    if df["code"].str.startswith(("900", "200")).any():
        failures.append("B 股未被剔除")

    roe = df["roe"].dropna()
    in_range = roe.between(-100, 200).mean()
    if in_range < 0.95:
        failures.append(f"ROE 落在合理区间的比例仅 {in_range:.1%}")

    # 单位校验：营收与净利润应为元，正数且量级在 1e5 ~ 1e13
    rev = df["revenue"].dropna()
    if len(rev) and not rev.between(1e5, 1e13).mean() > 0.95:
        failures.append("营收量级异常，疑似单位错误")

    # ROE 与净利润符号应大体一致（同为亏损或同为盈利）
    both = df.dropna(subset=["roe", "net_profit"])
    agree = ((both["roe"] > 0) == (both["net_profit"] > 0)).mean()
    if agree < 0.9:
        failures.append(f"ROE 与净利润符号一致率仅 {agree:.1%}")

    print(f"行数 {len(df)}  市场分布 {df['market'].value_counts().to_dict()}")
    print(f"ROE 区间占比 {in_range:.1%}  ROE/净利符号一致 {agree:.1%}")
    print(f"营收量级 中位 {rev.median() / 1e8:.2f} 亿")
    print("\nROE 前 3:")
    print(df.nlargest(3, "roe")[["key", "name", "roe", "net_profit", "revenue_yoy"]].to_string(index=False))

    if failures:
        print(f"\nFAILED {len(failures)}")
        for f in failures:
            print("  -", f)
        return 1
    print("\nPASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
