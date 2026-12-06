-- 全市场股票维表
CREATE TABLE IF NOT EXISTS dim_stock (
    key         VARCHAR PRIMARY KEY,
    code        VARCHAR NOT NULL,
    market      VARCHAR NOT NULL,
    name        VARCHAR,
    board       VARCHAR,
    first_seen  TIMESTAMP,
    last_seen   TIMESTAMP
);

-- 每日收盘截面快照（每股每天一行，仅盘后写入，盘中数据只进内存缓存）
CREATE TABLE IF NOT EXISTS fact_spot (
    trade_date          DATE    NOT NULL,
    key                 VARCHAR NOT NULL,
    name                VARCHAR,
    board               VARCHAR,
    price               DOUBLE,
    prev_close          DOUBLE,
    change_amount       DOUBLE,
    pct_chg             DOUBLE,
    amplitude           DOUBLE,
    speed               DOUBLE,
    volume              DOUBLE,
    amount              DOUBLE,
    turnover_rate       DOUBLE,
    volume_ratio        DOUBLE,
    pe_ttm              DOUBLE,
    pb                  DOUBLE,
    total_mv            DOUBLE,
    circ_mv             DOUBLE,
    main_net_inflow     DOUBLE,
    main_inflow         DOUBLE,
    main_outflow        DOUBLE,
    main_net_inflow_5d  DOUBLE,
    pct_chg_5d          DOUBLE,
    pct_chg_10d         DOUBLE,
    pct_chg_20d         DOUBLE,
    pct_chg_60d         DOUBLE,
    pct_chg_52w         DOUBLE,
    pct_chg_ytd         DOUBLE,
    captured_at         TIMESTAMP
);

-- 个股日线（前复权）
CREATE TABLE IF NOT EXISTS fact_daily (
    key     VARCHAR NOT NULL,
    code    VARCHAR NOT NULL,
    market  VARCHAR NOT NULL,
    date    DATE    NOT NULL,
    open    DOUBLE,
    high    DOUBLE,
    low     DOUBLE,
    close   DOUBLE,
    volume  DOUBLE,
    amount  DOUBLE
);

-- 交易日历
CREATE TABLE IF NOT EXISTS dim_trade_date (
    trade_date DATE PRIMARY KEY,
    is_open    BOOLEAN DEFAULT TRUE
);

-- 财务数据（业绩报表，按报告期）
CREATE TABLE IF NOT EXISTS fact_finance (
    report_period   DATE    NOT NULL,
    key             VARCHAR NOT NULL,
    code            VARCHAR,
    market          VARCHAR,
    name            VARCHAR,
    eps             DOUBLE,
    revenue         DOUBLE,
    revenue_yoy     DOUBLE,
    revenue_qoq     DOUBLE,
    net_profit      DOUBLE,
    net_profit_yoy  DOUBLE,
    net_profit_qoq  DOUBLE,
    bps             DOUBLE,
    roe             DOUBLE,
    ocfps           DOUBLE,
    gross_margin    DOUBLE,
    industry        VARCHAR,
    announce_date   VARCHAR
);

-- 自选股
CREATE TABLE IF NOT EXISTS dim_watchlist (    key        VARCHAR PRIMARY KEY,
    name       VARCHAR,
    added_at   TIMESTAMP,
    sort_order INTEGER DEFAULT 0
);

-- 组合持仓（asset_type: stock / etf / fund）
CREATE TABLE IF NOT EXISTS dim_position (
    id         INTEGER PRIMARY KEY,
    asset_type VARCHAR NOT NULL,
    code       VARCHAR NOT NULL,
    name       VARCHAR,
    quantity   DOUBLE NOT NULL,
    cost_price DOUBLE NOT NULL,
    added_at   TIMESTAMP
);

-- 止盈止损告警（kind: take_profit / stop_loss）
CREATE TABLE IF NOT EXISTS dim_alert (
    id           INTEGER PRIMARY KEY,
    asset_type   VARCHAR NOT NULL,
    code         VARCHAR NOT NULL,
    name         VARCHAR,
    kind         VARCHAR NOT NULL,
    price        DOUBLE NOT NULL,
    created_at   TIMESTAMP,
    triggered_at TIMESTAMP
);

-- 定投计划（每月固定日执行）
CREATE TABLE IF NOT EXISTS dim_dca_plan (
    id             INTEGER PRIMARY KEY,
    asset_type     VARCHAR NOT NULL,
    code           VARCHAR NOT NULL,
    name           VARCHAR,
    monthly_amount DOUBLE NOT NULL,
    day_of_month   INTEGER NOT NULL,
    start_date     DATE,
    active         BOOLEAN DEFAULT TRUE,
    created_at     TIMESTAMP
);

-- 定投执行记录
CREATE TABLE IF NOT EXISTS dim_dca_record (
    id          INTEGER PRIMARY KEY,
    plan_id     INTEGER NOT NULL,
    executed_at DATE NOT NULL,
    amount      DOUBLE NOT NULL,
    price       DOUBLE NOT NULL,
    quantity    DOUBLE NOT NULL,
    note        VARCHAR
);

-- 交易日记（记录买卖理由，事后复盘对照）
CREATE TABLE IF NOT EXISTS dim_journal (
    id          INTEGER PRIMARY KEY,
    trade_date  DATE NOT NULL,
    code        VARCHAR NOT NULL,
    name        VARCHAR,
    direction   VARCHAR NOT NULL,
    reason      VARCHAR,
    expectation VARCHAR,
    result      VARCHAR,
    review      VARCHAR,
    reviewed_at TIMESTAMP,
    created_at  TIMESTAMP
);
