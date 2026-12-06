# A股研究终端

一套跑在本机上的 A 股研究工具：后端 FastAPI + DuckDB，前端 Vue3 + ECharts，
单进程单端口（默认 `5555`），打开浏览器即用。数据实时拉取、盘后自动落库，
不依赖任何云服务或商业数据终端账号。

面向的用法不是"看行情"，而是把**复盘、选股、估值、持仓、基金**这几件
每天都要重复的事，压缩到几个可以点开的页面里。

---

## 功能一览

| 视图 | 主要能力 |
| --- | --- |
| 持仓 | 建仓记录、成本与浮动盈亏、按市场分布、仓位占比 |
| 盯盘 | 指数条、自选池分组（红利池 / 动量池 / 观察池）、分时图、K 线、涨跌排行、板块热力图、涨停梯队、龙虎榜 |
| 复盘 | 快照回放（按已落库交易日切换）、市场概览、板块资金、涨停梯队、龙虎榜 |
| 选股 | 23 个因子组合筛选（估值 / 行情 / 财务三组），结果可直接加入观察池 |
| 估值 | 指数 PE 时间分位（长线锚）、行业 PE 横向对比、全市场 PE 分布、个股估值定位 |
| 基金 | 场外基金排行（全量 2 万+）、按类型/份额/涨跌筛选、基金详情与净值曲线 |
| 详情 | 单只个股聚合页：估值、成长、杜邦拆解、股东结构、财务、事件、分时 |

附加能力：自定义预警（价格/涨跌幅阈值，命中在页面顶部横幅提示）、
定投计划与扣款记录、交易日志与复盘评分、回测、多股对比、数据导出。

---

## 技术栈

| 层 | 选型 | 说明 |
| --- | --- | --- |
| 后端 | FastAPI + uvicorn | `backend/app/api/routes.py` 单文件集中 54 个接口 |
| 存储 | DuckDB | 单文件数据库 `backend/data/gupiao.duckdb`，11 张表 |
| 数据源 | akshare 兜底 + 腾讯 / 东财 / 同花顺直连 | 见下方「数据源」 |
| 前端 | Vue 3 + Vite + ECharts | 无 UI 框架，样式手写，构建产物由后端静态托管 |
| 运行 | Python 3.x + Node.js（仅构建前端时需要） | Windows 有 `start.bat` 一键启动 |

---

## 目录结构

```
gupiao/
├─ backend/
│  ├─ main.py                 # FastAPI 入口，挂载前端静态目录，启动盘后快照任务
│  ├─ data/gupiao.duckdb      # 数据库（运行时生成）
│  └─ app/
│     ├─ adapters/            # 数据源适配层：quote_tx / quote_em / board / fund / kline ...
│     ├─ api/routes.py        # HTTP 接口层
│     ├─ core/                # 配置、缓存、交易日历、代码归一化
│     ├─ jobs/snapshot.py     # 交易日 15:05~15:20 自动落库
│     ├─ services/            # 业务层：screener / valuation / portfolio / fund / backtest ...
│     └─ store/               # DuckDB 读写封装 + schema.sql
├─ frontend/
│  ├─ src/views/              # 7 个视图
│  ├─ src/components/         # K 线、分时、热力图、排行、弹窗等
│  └─ dist/                   # 构建产物（后端直接托管）
├─ docs/DATA.md               # 数据字典：字段口径与对外接入方式
├─ scripts/                   # 数据探针、导出、离线安装依赖
├─ tests/                     # 适配层与服务层单测
├─ PROGRESS.md                # 开发进度记录
└─ start.bat                  # Windows 一键启动
```

分层规则：`api` 只做参数校验与编排，`services` 承载业务，`adapters` 只负责
把某个数据源的返回转成统一 DataFrame，`store` 独占数据库读写。
页面不碰 SQL，服务不碰 HTTP。

---

## 快速开始

### 方式一：Windows 一键启动

```bat
start.bat
```

脚本会检查虚拟环境与前端构建产物，缺失则提示或自动 `npm install && npm run build`，
然后打开 `http://127.0.0.1:5555/`。

### 方式二：手动

```bash
# 1. 建虚拟环境并安装依赖
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
# 无外网时可走离线通道：
# .venv/Scripts/python.exe scripts/offline_install.py akshare duckdb fastapi uvicorn

# 2. 构建前端
cd frontend && npm install && npm run build && cd ..

# 3. 启动
.venv/Scripts/python.exe backend/main.py
```

- 前端页面：<http://127.0.0.1:5555/>
- 接口文档：<http://127.0.0.1:5555/api/docs>
- 换端口：`set GUPIAO_PORT=6000`

---

## 数据源

本机出口 IP 被东方财富 `push2` 节点长期限流，因此适配层按"能稳定拿到数据"倒序编排：

| 数据 | 主源 | 备用 | 备注 |
| --- | --- | --- | --- |
| 全市场实时截面 | 腾讯 `stock_zh_a_spot_tx` | 东财 push2（大概率限流） | 5581 只 / 28 字段，单位已实测校准 |
| 板块（概念+行业） | 同花顺资金流 | — | 387 概念 / 90 行业，含资金流与领涨股 |
| 日线与分时 | 东财 / 腾讯 | — | 前复权口径由数据源决定 |
| 财务（业绩报表） | 东财 `stock_yjbb_em` | — | 落库缓存，按报告期复用 |
| 指数 PE 历史 | 乐咕 `stock_index_pe_lg` | — | 月频 20 年，仅沪深300/上证50/中证500 |
| 场外基金 | akshare 基金排行 | — | 全量 2 万+，含 A/C 份额区分 |

统一入口是 `adapters/registry.py`：按数据种类注册候选源，逐个尝试，
全部失败才抛 `AllProvidersFailed`。单位换算是硬编码在适配层里的实测结论
（如腾讯的成交额原为万元、市值原为亿元），改动前必须先跑探针校验。

---

## 数据存储

DuckDB 单文件，11 张表：`dim_stock` / `fact_spot` / `fact_daily` / `dim_trade_date` /
`fact_finance` / `dim_watchlist` / `dim_position` / `dim_alert` / `dim_dca_plan` /
`dim_dca_record` / `dim_journal`。

交易日 15:05~15:20 由后台任务把当日截面写入 `fact_spot`，复盘视图即基于
这些快照日期回放。字段口径、单位与对外接入方式（HTTP 导出 / 直读 DuckDB）
见 [docs/DATA.md](docs/DATA.md)。

指标字段说明：

- 涨跌幅、换手率、同比等一律为百分数（`5.02` 即 `+5.02%`）
- 成交额、市值、资金流一律为**元**（适配层已从万元/亿元换算）
- 亏损股 `pe_ttm` 为负值，排序与筛选时需注意方向

---

## 接口概览

54 个接口，全部挂在 `/api` 下，无鉴权（仅监听 `127.0.0.1`）。

| 分组 | 代表接口 |
| --- | --- |
| 行情 | `/api/health` `/api/spot` `/api/summary` `/api/rank` `/api/limitup` `/api/lhb` `/api/board` |
| 个股 | `/api/stock/{code}/profile` `/valuation` `/growth` `/dupont` `/holders` `/financials` `/events` `/intraday` |
| 选股 | `/api/screen/fields` `POST /api/screen` |
| 估值 | `/api/valuation/index` `/industry` `/distribution` `/dates` |
| 基金 | `/api/fund/rank` `/api/fund/{code}` `/api/etf` `/api/etf/{code}/kline` `/holdings` |
| 持仓与计划 | `/api/portfolio`（增删改查）`/api/dca`（计划与扣款记录） |
| 复盘与日志 | `/api/journal`（含复盘评分）`/api/alerts` |
| 工具 | `POST /api/backtest` `/api/compare` `/api/data/{dataset}` `/api/export/{dataset}` |

`/api/data/{dataset}` 与 `/api/export/{dataset}` 是给外部脚本（如量化平台）
取数的通道，支持 `format=json|csv`，CSV 带 BOM 以便 Excel 直接打开。

---

## 选股因子

估值 4 个：`pe_ttm` `pb` `total_mv` `circ_mv`
行情 10 个：`pct_chg` `pct_chg_5d/20d/60d/ytd` `turnover_rate` `volume_ratio` `avg_premium` `amount` `main_net_inflow`
财务 9 个：`roe` `eps` `bps` `revenue` `revenue_yoy` `net_profit` `net_profit_yoy` `gross_margin` `ocfps`

筛选实现是把行情截面与财务表按代码关联成一张面板，再用 pandas 向量化过滤
（5000+ 只 × 20 因子是毫秒级），而不是逐条件查库。

> 注：财务因子按报告期取数，季报披露窗口内不同个股的报告期可能不一致，
> 跨报告期比较时要留意这一点。

---

## 已知限制

- **东财 push2 限流**：本机 IP 长期被限，全市场快照只能走腾讯源；东财仅作兜底。
- **DuckDB 独占文件**：服务运行期间外部进程即使 `read_only=True` 也打不开，
  离线分析请先停服务或复制一份 db 文件再读。
- **指数 PE 只覆盖三只**：创业板指、科创50 调 `stock_index_pe_lg` 会 KeyError。
- **个股估值是横向对比**：没有全市场个股 PE 历史，给出的百分位是"当前 PE 在
  全市场与同行业中的位置"，不是时间分位，长线决策不能直接套用。
- **仅 Windows 脚本**：`start.bat` 为 Windows 编写，其他平台按「手动启动」执行。

---

## 开发约定

- 每个文件头部注明：文件作用 / 所属分类 / 关键依赖；函数注释写清参数与返回值。
- 按职责分层，单文件不超过 300 行，魔法数字提取为常量，页面不直连数据库。
- 每完成一个小任务即向 [PROGRESS.md](PROGRESS.md) 追加一行记录，只追加不覆盖。

---

## 测试与工具脚本

```bash
.venv/Scripts/python.exe -m pytest tests -q      # 适配层与服务层单测
.venv/Scripts/python.exe scripts/probe.py        # 数据源可用性探针
.venv/Scripts/python.exe scripts/dump_spot.py    # 导出当日截面
```

`scripts/` 下的 `probe_*.py` 是数据源探测脚本，用于验证字段与单位；
它们的输出（`probe_*.json`）属于临时产物，不入库。
