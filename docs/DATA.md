# 数据字典 — A股研究终端

给外部 Python 脚本（如 AlphaQuant）用的数据接入说明。

## 两条接入路径

### 1. HTTP 接口（推荐，服务运行时用）

```
GET http://127.0.0.1:5555/api/data/{dataset}?format=json|csv
```

| dataset | 内容 | 典型行数 | 支持参数 |
|---|---|---|---|
| `spot` | fact_spot 最新交易日全市场截面 | 5581 × 29 | `date=YYYY-MM-DD` |
| `daily` | fact_daily 日线 | 随快照积累 | `start=` `end=YYYY-MM-DD` |
| `finance` | fact_finance 财务（业绩报表口径） | 5755 × 18 | `date=YYYY-MM-DD`（报告期） |
| `board` | 板块实时（概念+行业，同花顺源） | 376 × 11 | `kind=concept\|industry` |
| `fund_rank` | 场外基金排行全量 | 20836 × 16 | `type=` `q=` `share=A\|C` |

`format=csv` 返回 utf-8-sig 编码（带 BOM），Excel 双击打开中文不乱码。
无效 dataset 返回 400 并列出可用值。

### 2. 直读 DuckDB（离线分析用）

文件：`D:/work/gupiao/backend/data/gupiao.duckdb`

⚠️ **DuckDB 读写连接独占文件**：服务运行期间外部进程即使 `read_only=True`
也打不开（报"另一个程序正在使用此文件"）。直读前先停服务，
或 `cp` 一份 db 文件再读副本。服务停止后可读可写。

```python
import duckdb
con = duckdb.connect("backend/data/gupiao.duckdb", read_only=True)
df = con.execute("SELECT * FROM fact_spot ORDER BY pct_chg DESC").df()
```

## 表结构与字段口径

### fact_spot — 全市场截面（每日 15:05 自动落库）

主键 `trade_date + key`。`key` 形如 `600519.SH`，`market` 取 SH/SZ/BJ。

| 字段组 | 说明 |
|---|---|
| price/prev_close/open/high/low | 元 |
| pct_chg / pct_chg_5d/20d/60d/ytd | 百分数（5.02 = +5.02%） |
| volume | 手（1 手 = 100 股，腾讯源口径） |
| amount | **元**（腾讯源原字段是万元，适配层已 ×1e4） |
| turnover_rate | %；volume_ratio 量比无量纲 |
| pe_ttm / pb | 市盈率 TTM / 市净率；亏损股 pe_ttm 为负 |
| total_mv / circ_mv / zsz? | **元**（腾讯源亿元，适配层已 ×1e8） |
| main_net_inflow / main_net_inflow_5d | **元**（腾讯源万元，已 ×1e4） |

### fact_daily — 日线（前复权由数据源决定）

主键 `key + date`。open/high/low/close 元，volume 手，amount 元。

### fact_finance — 财务（东财业绩报表 stock_yjbb_em）

主键 `report_period + key`。

| 字段 | 单位/口径 |
|---|---|
| revenue / net_profit / operating_cash | **元** |
| revenue_yoy / net_profit_yoy / roe / gross_margin | **百分数**（67.1 = 67.1%） |
| roe 是**加权平均净资产收益率**（业绩报表口径） | 与杜邦的期末净资产口径不同，别混用 |

### dim_stock / dim_watchlist / dim_position / dim_dca_* / dim_alert / dim_journal

维度表：股票代码字典、自选（含分组）、持仓、定投计划与记录、告警、交易日记。
详见 `backend/app/store/schema.sql`。

## 已知的口径陷阱（写代码前必读）

1. **利润表是累计值**：2026Q3 = 前三季度合计。环比必须先还原单季
   （单季 Q3 = 累计 Q3 − 累计 Q2，Q1 累计即单季，不能减上年年报）。
2. **ROE 有三个口径**：业绩报表的加权平均 ROE ≠ 杜邦期末 ROE ≠ 杜邦年化 ROE。
   净资产高速增长的公司（如定增后）差距可达 20 个百分点。
3. **腾讯源单位**已全部在适配层归一为元/手/百分数，但如果你想直读原始接口
   （akshare.stock_zh_a_spot_tx），记住它是万元/手/亿元。
4. **板块资金流不可求和**：概念板块重叠严重（"融资融券"含 3895 只），
   387 个概念净额合计 -1.77 万亿是荒谬的，只能看单个板块。
5. **fund_rank 无规模无经理字段**：筛选维度只有类型/份额(A/C)/阶段收益/关键词。
6. **PCF 折算市值不是真实规模**：ETF 持仓（`/api/etf/{code}/holdings`）的
   market_value 是按最小申赎单位折算的，只有 weight 有意义。

## Python 调用示例

```python
import pandas as pd

# 走 HTTP（服务运行时）
df = pd.read_csv("http://127.0.0.1:5555/api/data/spot?format=csv",
                 encoding="utf-8-sig")
# 注意：pd.read_csv 直接读 URL 时不会自动带 BOM 处理，用 encoding="utf-8-sig"

# 直读 DuckDB（离线，先停服务）
import duckdb
con = duckdb.connect("backend/data/gupiao.duckdb", read_only=True)
fin = con.execute(
    "SELECT * FROM fact_finance WHERE report_period = '2026-09-30'"
).df()

# 典型用法：高 ROE 筛选（估值字段 pe_ttm 在 fact_spot，按 key join 即得）
low = fin[(fin["roe"] > 15) & (fin["revenue_yoy"] > 0)]
print(low.sort_values("roe", ascending=False)[["key", "name", "roe", "revenue_yoy"]].head(10))
```

一键演示：`python scripts/read_data.py`
