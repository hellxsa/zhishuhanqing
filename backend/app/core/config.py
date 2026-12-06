"""全局配置。

路径一律基于项目根目录推导，避免在不同工作目录下启动时写到别处。
"""

from __future__ import annotations

from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT = BACKEND_DIR.parent
DATA_DIR = BACKEND_DIR / "data"
DB_PATH = DATA_DIR / "gupiao.duckdb"

DATA_DIR.mkdir(parents=True, exist_ok=True)

# 缓存 TTL（秒）
TTL_SPOT = 3.0        # 盘中快照
TTL_SPOT_OFFHOURS = 60.0  # 非交易时段，数据不再变化
TTL_KLINE = 300.0
TTL_HEALTH = 5.0

# A 股交易时段（不含集合竞价细节）
MORNING = ("09:30", "11:30")
AFTERNOON = ("13:00", "15:00")

# 前端默认展示的指数
MAIN_INDEXES = (
    ("000001", "index"),
    ("399001", "index"),
    ("399006", "index"),
)
