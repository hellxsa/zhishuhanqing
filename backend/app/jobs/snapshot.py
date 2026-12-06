"""盘后自动快照。

背景：fact_spot 目前只有手动 POST /api/snapshot 的数据。
只有积累逐日截面，行业估值排行 / PE 分布才能做历史对比，
这也是量化平台（AlphaQuant）的数据地基。

机制：守护线程每分钟检查一次，满足以下全部条件才执行：
    1. 工作日且为交易日（calendar 判断）
    2. 15:05 ~ 15:20（收盘后给东财/腾讯一点结算时间）
    3. 当日 fact_spot 尚无数据（幂等，避免重复拉取）

线程里的所有外部调用都走 registry（多源降级），失败静默等下一轮——
下一分钟还在时间窗内就会重试，不需要复杂的重试逻辑。
"""

from __future__ import annotations

import threading
import time
from datetime import datetime

_job_state: dict = {
    "last_check": None,
    "last_run": None,
    "last_written": None,
    "last_error": None,
    "enabled": True,
}
_lock = threading.Lock()


def _in_window(now: datetime) -> bool:
    hm = now.hour * 100 + now.minute
    return 1505 <= hm <= 1520


def _run_once(now: datetime) -> int | None:
    from ..adapters.base import SPOT_COLUMNS
    from ..adapters.registry import registry
    from ..core.calendar import is_trade_date
    from ..store.duck import store

    if store.load_spot(now.date()).shape[0] > 0:
        return None  # 当日已有，幂等跳过

    df, _ = registry.call("spot")
    if df.empty:
        return None

    keep = [c for c in SPOT_COLUMNS if c in df.columns]
    written = store.save_spot(df.loc[:, keep], trade_date=now.date())
    return written


def _loop(interval: int) -> None:
    while True:
        now = datetime.now()
        if _lock.acquire(blocking=False):
            try:
                _job_state["last_check"] = now.isoformat(timespec="seconds")
                if _job_state["enabled"] and _in_window(now) and is_trade_date(now.date()):
                    written = _run_once(now)
                    if written:
                        _job_state["last_run"] = now.isoformat(timespec="seconds")
                        _job_state["last_written"] = written
                        _job_state["last_error"] = None
            except Exception as exc:  # noqa: BLE001 - 后台任务不允许崩线程
                _job_state["last_error"] = f"{type(exc).__name__}: {exc}"[:200]
            finally:
                _lock.release()
        time.sleep(interval)


def start(interval: int = 60) -> threading.Thread:
    t = threading.Thread(target=_loop, args=(interval,), daemon=True, name="snapshot-job")
    t.start()
    return t


def state() -> dict:
    return dict(_job_state)
