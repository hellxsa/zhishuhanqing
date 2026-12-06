"""拉取一次腾讯全市场快照并落缓存，供离线分析与测试复用。

用法:
    python scripts/dump_spot.py
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.adapters.quote_tx import TxQuoteAdapter  # noqa: E402

CACHE = Path("/tmp/spot_tx.csv")


def main() -> None:
    import akshare as ak

    started = time.perf_counter()
    raw = ak.stock_zh_a_spot_tx()
    elapsed = round((time.perf_counter() - started) * 1000, 1)
    raw.to_csv(CACHE, index=False, encoding="utf-8")
    print(f"已缓存 {len(raw)} 行 × {raw.shape[1]} 列 → {CACHE}  ({elapsed}ms)")

    started = time.perf_counter()
    df = TxQuoteAdapter().transform(raw)
    print(f"归一化后 {len(df)} 行 × {df.shape[1]} 列  ({(time.perf_counter() - started) * 1000:.0f}ms)")


if __name__ == "__main__":
    main()
