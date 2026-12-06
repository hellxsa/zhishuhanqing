"""DuckDB 存储层。

列存更适合「全市场截面聚合」这类查询，且零部署。
单连接 + 互斥锁：DuckDB 的连接对象不是线程安全的，FastAPI 的线程池
会并发访问，这里统一串行化。
"""

from __future__ import annotations

import threading
from datetime import date, datetime
from pathlib import Path

import duckdb
import pandas as pd

from ..core.config import DB_PATH
from ..adapters.base import KLINE_COLUMNS, SPOT_COLUMNS

__all__ = ["Store", "store"]

_SCHEMA_FILE = Path(__file__).with_name("schema.sql")

# fact_spot 的列顺序，必须与 schema.sql 一致
_SPOT_TABLE_COLS: tuple[str, ...] = (
    "trade_date", "key", "name", "board", "price", "prev_close", "change_amount",
    "pct_chg", "amplitude", "speed", "volume", "amount", "turnover_rate",
    "volume_ratio", "pe_ttm", "pb", "total_mv", "circ_mv", "main_net_inflow",
    "main_inflow", "main_outflow", "main_net_inflow_5d", "pct_chg_5d",
    "pct_chg_10d", "pct_chg_20d", "pct_chg_60d", "pct_chg_52w", "pct_chg_ytd",
    "captured_at",
)

_DAILY_TABLE_COLS: tuple[str, ...] = (
    "key", "code", "market", "date", "open", "high", "low", "close", "volume", "amount",
)

# fact_finance 的列顺序，与 schema.sql 一致
_FINANCE_TABLE_COLS: tuple[str, ...] = (
    "report_period", "key", "code", "market", "name", "eps", "revenue",
    "revenue_yoy", "revenue_qoq", "net_profit", "net_profit_yoy", "net_profit_qoq",
    "bps", "roe", "ocfps", "gross_margin", "industry", "announce_date",
)


class Store:
    def __init__(self, path: Path | str = DB_PATH) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = duckdb.connect(str(self.path))
        self._init_schema()

    def _init_schema(self) -> None:
        sql = _SCHEMA_FILE.read_text(encoding="utf-8")
        with self._lock:
            self._conn.execute(sql)

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # ---------------- 快照 ----------------

    def save_spot(self, df: pd.DataFrame, trade_date: date | None = None) -> int:
        """写入某日收盘截面，同日重复写入会先删除再插入（幂等）。"""
        if df.empty:
            return 0

        trade_date = trade_date or date.today()
        payload = df.copy()
        payload["trade_date"] = trade_date
        payload["captured_at"] = datetime.now()
        # 适配器输出 change（涨跌额），表中列名为 change_amount 以免与涨跌幅混淆
        payload["change_amount"] = payload["change"]

        for col in _SPOT_TABLE_COLS:
            if col not in payload.columns:
                payload[col] = pd.NA

        # 维表需要 code/market，必须在裁剪成 fact_spot 列之前同步
        with self._lock:
            self._sync_dim_stock(payload)

        payload = payload.loc[:, list(_SPOT_TABLE_COLS)]

        with self._lock:
            self._conn.execute("DELETE FROM fact_spot WHERE trade_date = ?", [trade_date])
            self._conn.register("payload", payload)
            cols = ", ".join(_SPOT_TABLE_COLS)
            self._conn.execute(f"INSERT INTO fact_spot ({cols}) SELECT {cols} FROM payload")
            self._conn.unregister("payload")
        return len(payload)

    def _sync_dim_stock(self, payload: pd.DataFrame) -> None:
        now = datetime.now()
        rows = payload.assign(first_seen=now, last_seen=now)
        self._conn.register("stocks", rows[["key", "code", "market", "name", "board", "first_seen", "last_seen"]])
        self._conn.execute(
            """
            INSERT INTO dim_stock (key, code, market, name, board, first_seen, last_seen)
            SELECT key, code, market, name, board, first_seen, last_seen FROM stocks
            ON CONFLICT (key) DO UPDATE SET
                name = excluded.name,
                board = excluded.board,
                last_seen = excluded.last_seen
            """
        )
        self._conn.unregister("stocks")

    def load_spot(self, trade_date: date | None = None) -> pd.DataFrame:
        with self._lock:
            if trade_date is None:
                row = self._conn.execute("SELECT max(trade_date) FROM fact_spot").fetchone()
                trade_date = row[0] if row else None
            if trade_date is None:
                return pd.DataFrame()
            return self._conn.execute(
                "SELECT * FROM fact_spot WHERE trade_date = ?", [trade_date]
            ).df()

    # ---------------- 通用白名单查询（对外数据接口用） ----------------

    _QUERYABLE: dict[str, tuple[str, str]] = {
        # 表名 -> (时间列, 主键排序列)
        "fact_spot": ("trade_date", "pct_chg"),
        "fact_daily": ("date", "key"),
        "fact_finance": ("report_period", "roe"),
        "dim_stock": ("list_date", "code"),
    }

    def query_table(self, table: str, start=None, end=None, limit: int = 100000) -> pd.DataFrame:
        """白名单表的通用范围查询。表名来自白名单，时间列同理，无注入面。"""
        if table not in self._QUERYABLE:
            raise ValueError(f"表 {table!r} 不在白名单内")
        time_col, _ = self._QUERYABLE[table]
        sql = f"SELECT * FROM {table}"
        params: list = []
        conds = []
        if start is not None:
            conds.append(f"{time_col} >= ?")
            params.append(start)
        if end is not None:
            conds.append(f"{time_col} <= ?")
            params.append(end)
        if conds:
            sql += " WHERE " + " AND ".join(conds)
        sql += f" LIMIT {int(limit)}"
        with self._lock:
            return self._conn.execute(sql, params).df()

    def spot_dates(self, limit: int = 30) -> list[date]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT DISTINCT trade_date FROM fact_spot ORDER BY trade_date DESC LIMIT ?",
                [limit],
            ).fetchall()
        return [r[0] for r in rows]

    # ---------------- 日线 ----------------

    def save_daily(self, df: pd.DataFrame) -> int:
        if df.empty:
            return 0
        payload = df.copy()
        for col in _DAILY_TABLE_COLS:
            if col not in payload.columns:
                payload[col] = pd.NA
        payload = payload.loc[:, list(_DAILY_TABLE_COLS)]

        keys = payload["key"].unique().tolist()
        with self._lock:
            self._conn.register("payload", payload)
            placeholders = ", ".join("?" * len(keys))
            self._conn.execute(
                f"DELETE FROM fact_daily WHERE key IN ({placeholders})", keys
            )
            cols = ", ".join(_DAILY_TABLE_COLS)
            self._conn.execute(f"INSERT INTO fact_daily ({cols}) SELECT {cols} FROM payload")
            self._conn.unregister("payload")
        return len(payload)

    def load_daily(self, key: str, limit: int = 250) -> pd.DataFrame:
        with self._lock:
            return self._conn.execute(
                """
                SELECT * FROM fact_daily WHERE key = ?
                ORDER BY date DESC LIMIT ?
                """,
                [key, limit],
            ).df().sort_values("date").reset_index(drop=True)

    # ---------------- 交易日历 ----------------

    def save_trade_dates(self, dates: list[date]) -> int:
        if not dates:
            return 0
        payload = pd.DataFrame({"trade_date": dates, "is_open": True})
        with self._lock:
            self._conn.register("payload", payload)
            self._conn.execute(
                """
                INSERT INTO dim_trade_date (trade_date, is_open)
                SELECT trade_date, is_open FROM payload
                ON CONFLICT (trade_date) DO NOTHING
                """
            )
            self._conn.unregister("payload")
        return len(payload)

    # ---------------- 财务 ----------------

    def save_finance(self, df: pd.DataFrame, report_period: date | str) -> int:
        """写入某报告期的全市场财务数据，同报告期重复写入先删后插（幂等）。"""
        if df.empty:
            return 0
        payload = df.copy()
        payload["report_period"] = report_period
        for col in _FINANCE_TABLE_COLS:
            if col not in payload.columns:
                payload[col] = pd.NA
        payload = payload.loc[:, list(_FINANCE_TABLE_COLS)]

        with self._lock:
            self._conn.execute("DELETE FROM fact_finance WHERE report_period = ?", [report_period])
            self._conn.register("fin", payload)
            cols = ", ".join(_FINANCE_TABLE_COLS)
            self._conn.execute(f"INSERT INTO fact_finance ({cols}) SELECT {cols} FROM fin")
            self._conn.unregister("fin")
        return len(payload)

    def finance_periods(self, limit: int = 8) -> list:
        with self._lock:
            rows = self._conn.execute(
                "SELECT DISTINCT report_period FROM fact_finance ORDER BY report_period DESC LIMIT ?",
                [limit],
            ).fetchall()
        return [r[0] for r in rows]

    def load_finance(self, report_period: date | str | None = None) -> pd.DataFrame:
        with self._lock:
            if report_period is None:
                row = self._conn.execute("SELECT max(report_period) FROM fact_finance").fetchone()
                report_period = row[0] if row else None
            if report_period is None:
                return pd.DataFrame()
            return self._conn.execute(
                "SELECT * FROM fact_finance WHERE report_period = ?", [report_period]
            ).df()

    def has_finance(self, report_period: date | str) -> bool:
        with self._lock:
            row = self._conn.execute(
                "SELECT count(*) FROM fact_finance WHERE report_period = ?", [report_period]
            ).fetchone()
        return bool(row and row[0] > 0)

    # ---------------- 自选股 ----------------

    def _ensure_watch_group_col(self) -> None:
        """dim_watchlist 补 grp 列（旧库迁移），调用方需已持有锁。"""
        cols = [r[0] for r in self._conn.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name = 'dim_watchlist'"
        ).fetchall()]
        if "grp" not in cols:
            self._conn.execute("ALTER TABLE dim_watchlist ADD COLUMN grp VARCHAR")
            self._conn.execute(
                "UPDATE dim_watchlist SET grp = '观察池' WHERE grp IS NULL"
            )

    def watchlist(self, group: str | None = None) -> list[dict]:
        with self._lock:
            self._ensure_watch_group_col()
            sql = "SELECT key, name, grp, added_at, sort_order FROM dim_watchlist"
            params: list = []
            if group:
                sql += " WHERE grp = ?"
                params.append(group)
            sql += " ORDER BY sort_order, added_at"
            df = self._conn.execute(sql, params).df()
        return df.to_dict(orient="records")

    def add_watch(self, key: str, name: str = "", group: str = "观察池") -> None:
        with self._lock:
            self._ensure_watch_group_col()
            order = self._conn.execute(
                "SELECT coalesce(max(sort_order), 0) + 1 FROM dim_watchlist"
            ).fetchone()[0]
            self._conn.execute(
                """
                INSERT INTO dim_watchlist (key, name, grp, added_at, sort_order)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT (key) DO NOTHING
                """,
                [key, name, group, datetime.now(), order],
            )

    def set_watch_group(self, key: str, group: str) -> bool:
        """改自选分组。key 不存在返回 False（调用方决定报错），避免静默成功。"""
        with self._lock:
            self._ensure_watch_group_col()
            cur = self._conn.execute(
                "UPDATE dim_watchlist SET grp = ? WHERE key = ? RETURNING key",
                [group, key],
            ).fetchall()
            return bool(cur)

    def remove_watch(self, key: str) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM dim_watchlist WHERE key = ?", [key])

    # ---------------- 组合持仓 ----------------

    def positions(self) -> list[dict]:
        with self._lock:
            df = self._conn.execute(
                "SELECT id, asset_type, code, name, quantity, cost_price, added_at "
                "FROM dim_position ORDER BY added_at DESC"
            ).df()
        return df.to_dict(orient="records")

    def add_position(self, asset_type: str, code: str, name: str,
                     quantity: float, cost_price: float) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT coalesce(max(id), 0) + 1 FROM dim_position"
            ).fetchone()
            next_id = int(row[0])
            self._conn.execute(
                "INSERT INTO dim_position (id, asset_type, code, name, quantity, cost_price, added_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                [next_id, asset_type, code, name, quantity, cost_price, datetime.now()],
            )
        return next_id

    def update_position(self, pid: int, quantity: float, cost_price: float) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE dim_position SET quantity = ?, cost_price = ? WHERE id = ?",
                [quantity, cost_price, pid],
            )

    def remove_position(self, pid: int) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM dim_position WHERE id = ?", [pid])

    # ---------------- 止盈止损告警 ----------------

    def alerts(self) -> list[dict]:
        with self._lock:
            df = self._conn.execute(
                "SELECT id, asset_type, code, name, kind, price, created_at, triggered_at "
                "FROM dim_alert ORDER BY created_at DESC"
            ).df()
        return df.to_dict(orient="records")

    def add_alert(self, asset_type: str, code: str, name: str,
                  kind: str, price: float) -> int:
        with self._lock:
            next_id = int(self._conn.execute(
                "SELECT coalesce(max(id), 0) + 1 FROM dim_alert"
            ).fetchone()[0])
            self._conn.execute(
                "INSERT INTO dim_alert "
                "(id, asset_type, code, name, kind, price, created_at, triggered_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, NULL)",
                [next_id, asset_type, code, name, kind, price, datetime.now()],
            )
        return next_id

    def mark_triggered(self, aid: int) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE dim_alert SET triggered_at = ? WHERE id = ? AND triggered_at IS NULL",
                [datetime.now(), int(aid)],
            )

    def remove_alert(self, aid: int) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM dim_alert WHERE id = ?", [int(aid)])

    # ---------------- 定投计划 ----------------

    def dca_plans(self) -> list[dict]:
        with self._lock:
            df = self._conn.execute(
                "SELECT id, asset_type, code, name, monthly_amount, day_of_month, "
                "start_date, active, created_at FROM dim_dca_plan ORDER BY id"
            ).df()
        return df.to_dict(orient="records")

    def dca_records(self, plan_id: int | None = None) -> list[dict]:
        sql = ("SELECT id, plan_id, executed_at, amount, price, quantity, note "
               "FROM dim_dca_record")
        params: list = []
        if plan_id is not None:
            sql += " WHERE plan_id = ?"
            params.append(int(plan_id))
        sql += " ORDER BY executed_at DESC, id DESC"
        with self._lock:
            df = self._conn.execute(sql, params).df()
        return df.to_dict(orient="records")

    def add_dca_plan(self, asset_type: str, code: str, name: str,
                     monthly_amount: float, day_of_month: int, start_date) -> int:
        with self._lock:
            next_id = int(self._conn.execute(
                "SELECT coalesce(max(id), 0) + 1 FROM dim_dca_plan"
            ).fetchone()[0])
            self._conn.execute(
                "INSERT INTO dim_dca_plan "
                "(id, asset_type, code, name, monthly_amount, day_of_month, start_date, active, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, TRUE, ?)",
                [next_id, asset_type, code, name, float(monthly_amount),
                 int(day_of_month), start_date, datetime.now()],
            )
        return next_id

    def add_dca_record(self, plan_id: int, executed_at, amount: float,
                       price: float, quantity: float, note: str | None = None) -> int:
        with self._lock:
            next_id = int(self._conn.execute(
                "SELECT coalesce(max(id), 0) + 1 FROM dim_dca_record"
            ).fetchone()[0])
            self._conn.execute(
                "INSERT INTO dim_dca_record (id, plan_id, executed_at, amount, price, quantity, note) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                [next_id, int(plan_id), executed_at, float(amount),
                 float(price), float(quantity), note],
            )
        return next_id

    def remove_dca_plan(self, pid: int) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM dim_dca_record WHERE plan_id = ?", [int(pid)])
            self._conn.execute("DELETE FROM dim_dca_plan WHERE id = ?", [int(pid)])

    def remove_dca_record(self, rid: int) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM dim_dca_record WHERE id = ?", [int(rid)])

    # ---------------- 交易日记 ----------------

    def journal(self, code: str | None = None, only_pending: bool = False) -> list[dict]:
        sql = ("SELECT id, trade_date, code, name, direction, reason, expectation, "
               "result, review, reviewed_at, created_at FROM dim_journal")
        conds: list[str] = []
        params: list = []
        if code:
            conds.append("code = ?")
            params.append(str(code)[-6:])
        if only_pending:
            conds.append("result IS NULL")
        if conds:
            sql += " WHERE " + " AND ".join(conds)
        sql += " ORDER BY trade_date DESC, id DESC"
        with self._lock:
            df = self._conn.execute(sql, params).df()
        return df.to_dict(orient="records")

    def add_journal(self, trade_date, code: str, name: str, direction: str,
                    reason: str | None, expectation: str | None) -> int:
        with self._lock:
            next_id = int(self._conn.execute(
                "SELECT coalesce(max(id), 0) + 1 FROM dim_journal"
            ).fetchone()[0])
            self._conn.execute(
                "INSERT INTO dim_journal "
                "(id, trade_date, code, name, direction, reason, expectation, result, review, reviewed_at, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, NULL, NULL, NULL, ?)",
                [next_id, trade_date, code, name, direction, reason, expectation, datetime.now()],
            )
        return next_id

    def review_journal(self, jid: int, result: str, review: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE dim_journal SET result = ?, review = ?, reviewed_at = ? WHERE id = ?",
                [result, review, datetime.now(), int(jid)],
            )

    def remove_journal(self, jid: int) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM dim_journal WHERE id = ?", [int(jid)])

    def stock_name(self, key: str) -> str | None:
        with self._lock:
            row = self._conn.execute("SELECT name FROM dim_stock WHERE key = ?", [key]).fetchone()
        return row[0] if row else None

    # ---------------- 统计 ----------------

    def summary(self) -> dict:
        with self._lock:
            spot_rows = self._conn.execute("SELECT count(*) FROM fact_spot").fetchone()[0]
            daily_rows = self._conn.execute("SELECT count(*) FROM fact_daily").fetchone()[0]
            finance_rows = self._conn.execute("SELECT count(*) FROM fact_finance").fetchone()[0]
            stocks = self._conn.execute("SELECT count(*) FROM dim_stock").fetchone()[0]
            watches = self._conn.execute("SELECT count(*) FROM dim_watchlist").fetchone()[0]
        return {
            "db_path": str(self.path),
            "db_size_mb": round(self.path.stat().st_size / 1024 / 1024, 2) if self.path.exists() else 0,
            "dim_stock": stocks,
            "fact_spot": spot_rows,
            "fact_daily": daily_rows,
            "fact_finance": finance_rows,
            "watchlist": watches,
        }


class _LazyStore:
    """延迟建立连接。

    import 时若直接 Store() 会立刻占用 DuckDB 文件，
    导致测试或迁移脚本无法用同一路径打开数据库（DuckDB 是单写者）。
    """

    def __init__(self) -> None:
        self._inst: Store | None = None

    def _get(self) -> "Store":
        if self._inst is None:
            self._inst = Store()
        return self._inst

    def __getattr__(self, name: str):
        return getattr(self._get(), name)


store = _LazyStore()
