"""缓存同花顺板块原始响应，供离线测试复用。

用法:
    python scripts/dump_board.py
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.adapters.board import ThsBoardAdapter  # noqa: E402


def main() -> None:
    import akshare as ak

    pairs = [
        ("concept", ak.stock_fund_flow_concept_ths, "/tmp/board_concept_ths.csv"),
        ("industry", ak.stock_fund_flow_industry_ths, "/tmp/board_industry_ths.csv"),
    ]
    for kind, fn, cache in pairs:
        started = time.perf_counter()
        raw = fn(symbol="即时")
        elapsed = round((time.perf_counter() - started) * 1000, 1)
        raw.to_csv(cache, index=False, encoding="utf-8")
        print(f"{kind:<9} {len(raw):>4} 行  {elapsed:>7}ms → {cache}")

    adapter = ThsBoardAdapter()
    for kind, _, cache in pairs:
        import pandas as pd

        df = adapter.transform(pd.read_csv(cache, dtype=str, keep_default_na=False), kind)
        print(f"{kind:<9} 归一化后 {len(df)} 行 × {df.shape[1]} 列")


if __name__ == "__main__":
    main()
