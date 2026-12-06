"""core/code.py 自检。

不依赖 pytest，直接 `python tests/test_code.py` 运行。
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.core.code import InvalidCodeError, Market, normalize  # noqa: E402

CASES = [
    # (输入, kind, 期望 code, 期望 market)
    ("600000", "stock", "600000", Market.SH),
    ("sh600000", "stock", "600000", Market.SH),
    ("SH600000", "stock", "600000", Market.SH),
    ("600000.SH", "stock", "600000", Market.SH),
    ("600000.XSHG", "stock", "600000", Market.SH),
    ("000001", "stock", "000001", Market.SZ),
    ("000001.SZ", "stock", "000001", Market.SZ),
    ("000001.XSHE", "stock", "000001", Market.SZ),
    ("300308", "stock", "300308", Market.SZ),
    ("301000", "stock", "301000", Market.SZ),
    ("688981", "stock", "688981", Market.SH),
    ("920001", "stock", "920001", Market.BJ),
    ("430047", "stock", "430047", Market.BJ),
    ("830799", "stock", "830799", Market.BJ),
    (" 600519 ", "stock", "600519", Market.SH),
    # 指数：000001 是上证指数而非平安银行
    ("000001", "index", "000001", Market.SH),
    ("399001", "index", "399001", Market.SZ),
    ("399006", "index", "399006", Market.SZ),
    ("899050", "index", "899050", Market.BJ),
    # 显式市场优先于推断
    ("sh000001", "index", "000001", Market.SH),
    ("sz000001", "stock", "000001", Market.SZ),
]

FORMAT_CASES = [
    ("sh600519", "600519.SH", "600519", "600519.XSHG"),
    ("sz000001", "000001.SZ", "000001", "000001.XSHE"),
    ("bj920001", "920001.BJ", "920001", "920001.BJSE"),
]

INVALID = ["", "60000", "abcdef", "600000.XX", "12345678"]


def main() -> int:
    failures: list[str] = []

    for raw, kind, want_code, want_market in CASES:
        sec = normalize(raw, kind=kind)
        if sec.code != want_code or sec.market != want_market:
            failures.append(f"normalize({raw!r}, {kind}) -> {sec.code}/{sec.market.value}, "
                            f"期望 {want_code}/{want_market.value}")

    for tx_input, want_key, want_em, want_jq in FORMAT_CASES:
        sec = normalize(tx_input)
        got = (sec.to_tx(), sec.key, sec.to_em(), sec.to_jq())
        want = (tx_input, want_key, want_em, want_jq)
        if got != want:
            failures.append(f"{tx_input} 格式化 -> {got}, 期望 {want}")

    for raw in INVALID:
        try:
            normalize(raw)
        except InvalidCodeError:
            continue
        failures.append(f"normalize({raw!r}) 应当抛 InvalidCodeError，但没有")

    total = len(CASES) + len(FORMAT_CASES) + len(INVALID)
    if failures:
        print(f"FAILED {len(failures)}/{total}")
        for f in failures:
            print("  -", f)
        return 1

    print(f"PASSED {total}/{total}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
