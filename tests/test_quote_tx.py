"""腾讯适配器自检：用已缓存的原始快照验证字段映射与单位换算。

首次运行前先执行 scripts/dump_spot.py 生成缓存。
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.adapters.base import SPOT_COLUMNS  # noqa: E402
from app.adapters.quote_tx import TxQuoteAdapter  # noqa: E402

CACHE = Path("/tmp/spot_tx.csv")


def main() -> int:
    if not CACHE.exists():
        print(f"缺少缓存 {CACHE}，请先运行 scripts/dump_spot.py")
        return 2

    raw = pd.read_csv(CACHE, dtype=str, keep_default_na=False)
    df = TxQuoteAdapter().transform(raw)

    failures: list[str] = []

    if list(df.columns) != list(SPOT_COLUMNS):
        failures.append(f"列顺序不符: {list(df.columns)}")
    if len(df) < 5000:
        failures.append(f"行数异常偏低: {len(df)}")
    if df["key"].duplicated().any():
        failures.append(f"存在重复 key: {df['key'][df['key'].duplicated()].head().tolist()}")
    if df["code"].str.fullmatch(r"\d{6}").all() is False:
        failures.append("存在非 6 位代码")
    if set(df["market"].unique()) - {"SH", "SZ", "BJ"}:
        failures.append(f"市场取值异常: {df['market'].unique()}")

    # 均价校验：成交额/(成交量*100) 应与最新价同量级
    liquid = df[df["price"] > 1].dropna(subset=["price", "amount", "volume"])
    liquid = liquid[liquid["volume"] > 0]
    implied = liquid["amount"] / (liquid["volume"] * 100)
    ratio = (implied / liquid["price"]).median()
    if not (0.9 < ratio < 1.1):
        failures.append(f"成交额/成交量/价格 单位不匹配，中位比={ratio:.3f}")

    # 昨收还原
    recomputed = (df["price"] - df["change"] - df["prev_close"]).abs().max()
    if recomputed > 1e-6:
        failures.append(f"prev_close 还原误差过大: {recomputed}")

    # 市值量级：总市值应显著大于流通市值
    mv = df.dropna(subset=["total_mv", "circ_mv"])
    bad = (mv["circ_mv"] > mv["total_mv"] * 1.001).sum()
    if bad > len(mv) * 0.01:
        failures.append(f"{bad} 只股票流通市值大于总市值")

    print(f"行数 {len(df)}  列数 {df.shape[1]}")
    print(f"市场分布 {df['market'].value_counts().to_dict()}")
    print(f"板块分布 {df['board'].value_counts().to_dict()}")
    print(f"均价/最新价 中位比 {ratio:.3f}")
    print("样例:")
    print(df.nlargest(2, "amount")[["key", "name", "price", "pct_chg", "amount", "total_mv"]].to_string(index=False))

    if failures:
        print(f"\nFAILED {len(failures)}")
        for f in failures:
            print("  -", f)
        return 1
    print("\nPASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
