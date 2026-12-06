"""K 线适配器与降级链自检。

重点验证成交量单位统一（腾讯/新浪原始为「股」，统一后应为「手」）。
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.adapters.base import KLINE_COLUMNS  # noqa: E402
from app.adapters.kline import SinaKlineAdapter, TxKlineAdapter  # noqa: E402
from app.adapters.registry import AllProvidersFailed, Registry  # noqa: E402
from app.core.code import normalize  # noqa: E402


def check(df, label: str, failures: list[str]) -> None:
    if list(df.columns) != list(KLINE_COLUMNS):
        failures.append(f"{label} 列不符: {list(df.columns)}")
        return
    if df.empty:
        failures.append(f"{label} 返回空")
        return
    if df["date"].duplicated().any():
        failures.append(f"{label} 日期重复")
    if not df["date"].is_monotonic_increasing:
        failures.append(f"{label} 日期未升序")

    # 均价校验：成交额 / (成交量(手) * 100) 应接近当日收盘价
    d = df[(df["close"] > 0.5) & (df["volume"] > 0) & (df["amount"] > 0)]
    if len(d) == 0:
        failures.append(f"{label} 无有效成交数据")
        return
    implied = d["amount"] / (d["volume"] * 100)
    ratio = (implied / d["close"]).median()
    if not (0.85 < ratio < 1.15):
        failures.append(f"{label} 成交量单位可疑，均价/收盘 中位比={ratio:.3f}")
    print(f"{label:<16} {len(df):>4}行  {df['date'].iloc[0]} ~ {df['date'].iloc[-1]}  "
          f"均价/收盘={ratio:.3f}")


def main() -> int:
    sec = normalize("000001")  # 平安银行
    end = datetime.now().strftime("%Y%m%d")
    start = (datetime.now() - timedelta(days=120)).strftime("%Y%m%d")
    failures: list[str] = []

    check(TxKlineAdapter().fetch_kline(sec, start, end), "腾讯日K", failures)
    check(SinaKlineAdapter().fetch_kline(sec, start, end), "新浪日K", failures)

    # 降级链：第一个 provider 必然失败，应自动落到第二个
    class Broken:
        name, label, priority = "broken", "故障源", 1

        def fetch_kline(self, **kwargs):
            raise RuntimeError("模拟故障")

    reg = Registry()
    reg.register("kline", Broken(), "fetch_kline")
    reg.register("kline", TxKlineAdapter(), "fetch_kline")

    try:
        df, used = reg.call("kline", sec=sec, start=start, end=end)
        print(f"降级链落到 {used}，返回 {len(df)} 行")
        if used != "tx":
            failures.append(f"降级后应使用 tx，实际 {used}")
    except AllProvidersFailed as exc:
        failures.append(f"降级链全部失败: {exc}")

    status = reg.status()["kline"]
    if any(s["name"] == "broken" and s["available"] for s in status):
        failures.append("故障源未进入冷却")

    # 全部失败时应抛 AllProvidersFailed
    reg2 = Registry()
    reg2.register("kline", Broken(), "fetch_kline")
    try:
        reg2.call("kline", sec=sec, start=start, end=end)
        failures.append("全部失败时未抛异常")
    except AllProvidersFailed:
        print("全部失败时正确抛出 AllProvidersFailed")

    if failures:
        print(f"\nFAILED {len(failures)}")
        for f in failures:
            print("  -", f)
        return 1
    print("\nPASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
