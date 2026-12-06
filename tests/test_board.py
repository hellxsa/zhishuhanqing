"""板块适配器自检（T-202）。

用已缓存的同花顺原始响应验证映射与单位，不依赖网络。
缓存由 scripts/dump_board.py 生成。
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.adapters.base import BOARD_COLUMNS  # noqa: E402
from app.adapters.board import ThsBoardAdapter  # noqa: E402

CACHES = {
    "concept": Path("/tmp/board_concept_ths.csv"),
    "industry": Path("/tmp/board_industry_ths.csv"),
}
MIN_ROWS = {"concept": 300, "industry": 80}


def main() -> int:
    failures: list[str] = []
    adapter = ThsBoardAdapter()

    for kind, path in CACHES.items():
        if not path.exists():
            print(f"缺少缓存 {path}，请先运行 scripts/dump_board.py")
            return 2

        raw = pd.read_csv(path, dtype=str, keep_default_na=False)
        df = adapter.transform(raw, kind)

        if list(df.columns) != list(BOARD_COLUMNS):
            failures.append(f"{kind} 列不符: {list(df.columns)}")
        if len(df) < MIN_ROWS[kind]:
            failures.append(f"{kind} 行数偏低: {len(df)} < {MIN_ROWS[kind]}")
        if df["name"].duplicated().any():
            failures.append(f"{kind} 板块名重复")
        if (df["kind"] != kind).any():
            failures.append(f"{kind} kind 列取值错误")

        # 净额应等于流入-流出（单位一致）
        diff = (df["net_inflow"] - (df["inflow"] - df["outflow"])).abs()
        tolerance = df["inflow"].abs().fillna(0) * 0.02 + 1  # 允许 2% 或 1 元的舍入误差
        bad = (diff > tolerance).sum()
        if bad > len(df) * 0.05:
            failures.append(f"{kind} 有 {bad} 行 净额 != 流入-流出")

        # 单位量级校验：概念板块存在重叠（融资融券含 3895 只股票，净额可达数百亿），
        # 不能用绝对上限判断，改用「中位量级」和「单股均摊」两个尺度。
        median_abs = df["net_inflow"].abs().median()
        if not (1e6 < median_abs < 1e10):
            failures.append(f"{kind} 净额中位量级异常: {median_abs:.0f}，疑似单位错误")

        per_stock = (df["net_inflow"].abs() / df["company_count"].clip(lower=1)).max()
        if per_stock > 5e8:
            failures.append(f"{kind} 单股均摊净额过大: {per_stock:.0f}，疑似单位错误")

        pct = df["pct_chg"].dropna()
        if not pct.between(-15, 15).all():
            failures.append(f"{kind} 涨跌幅越界: {pct.min():.2f} ~ {pct.max():.2f}")

        print(f"{kind:<9} {len(df):>4}行  "
              f"涨跌幅 {pct.min():>6.2f}% ~ {pct.max():>6.2f}%  "
              f"净额中位 {df['net_inflow'].median() / 1e8:>7.2f}亿")

    top = adapter.transform(pd.read_csv(CACHES["concept"], dtype=str, keep_default_na=False), "concept")
    print("\n概念涨幅前 3:")
    print(top.nlargest(3, "pct_chg")[["name", "pct_chg", "net_inflow", "company_count", "leader"]]
          .to_string(index=False))

    if failures:
        print(f"\nFAILED {len(failures)}")
        for f in failures:
            print("  -", f)
        return 1
    print("\nPASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
