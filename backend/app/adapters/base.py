"""统一数据契约。

所有数据源适配器必须输出这里定义的列名与单位，业务层只依赖这一层，
不再感知腾讯的拼音缩写或东财的中文列名。

单位约定（一律使用基础单位，不用「万」「亿」）：
    价格 / 涨跌额   元
    成交额          元
    成交量          手
    市值            元
    资金流          元
    各类比率        百分比数值（-7.02 表示 -7.02%）
"""

from __future__ import annotations

import pandas as pd

__all__ = [
    "SPOT_COLUMNS", "KLINE_COLUMNS", "BOARD_COLUMNS", "LIMITUP_COLUMNS",
    "FINANCE_COLUMNS", "empty_spot", "empty_kline", "BOARD_BY_TYPE",
]


# 全市场快照的统一字段
SPOT_COLUMNS: tuple[str, ...] = (
    "code",            # 6 位代码
    "market",          # SH / SZ / BJ
    "key",             # 600000.SH
    "name",            # 名称
    "board",           # 主板 / 创业板 / 科创板 / 北交所
    "status",          # 交易状态原文
    "price",           # 最新价
    "prev_close",      # 昨收（由最新价-涨跌额推算）
    "change",          # 涨跌额
    "pct_chg",         # 涨跌幅 %
    "amplitude",       # 振幅 %
    "speed",           # 涨速 %
    "volume",          # 成交量 手
    "amount",          # 成交额 元
    "turnover_rate",   # 换手率 %
    "volume_ratio",    # 量比
    "pe_ttm",          # 市盈率 TTM
    "pb",              # 市净率
    "total_mv",        # 总市值 元
    "circ_mv",         # 流通市值 元
    "main_net_inflow", # 主力净流入 元
    "main_inflow",     # 主力流入 元
    "main_outflow",    # 主力流出 元
    "main_net_inflow_5d",  # 5 日主力净流入 元
    "pct_chg_5d",      # 5 日涨幅 %
    "pct_chg_10d",     # 10 日涨幅 %
    "pct_chg_20d",     # 20 日涨幅 %
    "pct_chg_60d",     # 60 日涨幅 %
    "pct_chg_52w",     # 52 周涨幅 %
    "pct_chg_ytd",     # 年初至今涨幅 %
)

# 日 K 的统一字段
KLINE_COLUMNS: tuple[str, ...] = (
    "code",
    "market",
    "key",
    "date",       # YYYY-MM-DD
    "open",
    "high",
    "low",
    "close",
    "volume",     # 手
    "amount",     # 元
)

# 板块（概念 / 行业）的统一字段。资金流接口单位为亿元，统一转成元。
BOARD_COLUMNS: tuple[str, ...] = (
    "name",          # 板块名
    "kind",          # concept / industry
    "pct_chg",       # 板块涨跌幅 %
    "index_value",   # 板块指数点位
    "inflow",        # 流入资金 元
    "outflow",       # 流出资金 元
    "net_inflow",    # 净额 元
    "company_count", # 公司家数
    "leader",        # 领涨股
    "leader_pct",    # 领涨股涨跌幅 %
    "leader_price",  # 领涨股当前价
)

# 涨停池的统一字段
LIMITUP_COLUMNS: tuple[str, ...] = (
    "code",
    "name",
    "price",
    "pct_chg",
    "amount",
    "circ_mv",
    "turnover_rate",
    "seal_amount",     # 封板资金 元
    "first_seal_time", # 首次封板时间
    "last_seal_time",  # 最后封板时间
    "break_count",     # 炸板次数
    "boards",          # 连板数
    "stat",            # 涨停统计，如 10/5 表示 10 天 5 板
    "industry",        # 所属行业
)

# 财务（业绩报表）的统一字段。营收/净利润单位为元，比率为百分比。
FINANCE_COLUMNS: tuple[str, ...] = (
    "code",
    "market",
    "key",
    "name",
    "report_period",   # 报告期 YYYY-MM-DD
    "eps",             # 每股收益 元
    "revenue",         # 营业总收入 元
    "revenue_yoy",     # 营收同比 %
    "revenue_qoq",     # 营收季度环比 %
    "net_profit",      # 净利润 元
    "net_profit_yoy",  # 净利润同比 %
    "net_profit_qoq",  # 净利润季度环比 %
    "bps",             # 每股净资产 元
    "roe",             # 净资产收益率 %
    "ocfps",           # 每股经营现金流 元
    "gross_margin",    # 销售毛利率 %
    "industry",        # 所处行业
    "announce_date",   # 最新公告日
)

# 腾讯 stock_type -> 板块名
BOARD_BY_TYPE: dict[str, str] = {
    "GP-A": "主板",
    "GP-A-CYB": "创业板",
    "GP-A-KCB": "科创板",
    "GP-A-BJ": "北交所",
    "GP-B": "B股",
}


def empty_spot() -> pd.DataFrame:
    """构造空快照，列顺序与类型固定，便于前端稳定渲染。"""
    return pd.DataFrame({c: pd.Series(dtype="float64") for c in SPOT_COLUMNS})


def empty_kline() -> pd.DataFrame:
    return pd.DataFrame({c: pd.Series(dtype="float64") for c in KLINE_COLUMNS})
