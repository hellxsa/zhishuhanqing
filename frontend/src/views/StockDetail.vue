<script setup>
import { computed, ref, watch } from 'vue'
import { api } from '../api'
import KLineChart from '../components/KLineChart.vue'
import { money, num, premiumText, signPct, trendClass, valBarColor, zoneOf } from '../format'

const props = defineProps({
  stock: { type: Object, default: null },
})

const profile = ref(null)
const events = ref(null)
const kline = ref([])
const financials = ref(null)
const dupont = ref(null)
const growth = ref(null)
const holders = ref(null)
const valuation = ref(null)
const sheetTab = ref('balance')
const tab = ref('basic')
const loading = ref(false)
const error = ref('')

const TABS = [
  { key: 'basic', label: '概况' },
  { key: 'finance', label: '财务' },
  { key: 'holders', label: '股东' },
  { key: 'research', label: '研报' },
  { key: 'notice', label: '公告' },
  { key: 'lhb', label: '龙虎榜' },
  { key: 'dividend', label: '分红' },
]

const SHEETS = [
  {
    key: 'balance',
    label: '资产',
    rows: (d) => d.balance,
    cols: [
      { k: 'total_assets', n: '总资产' },
      { k: 'total_liab', n: '总负债' },
      { k: 'debt_ratio', n: '负债率', pct: true },
    ],
  },
  {
    key: 'income',
    label: '利润',
    rows: (d) => d.income,
    cols: [
      { k: 'revenue', n: '营收' },
      { k: 'net_profit', n: '净利润' },
      { k: 'gross_margin', n: '毛利率', pct: true },
    ],
  },
  {
    key: 'cashflow',
    label: '现金流',
    rows: (d) => d.cashflow,
    cols: [
      { k: 'ocf', n: '经营' },
      { k: 'icf', n: '投资' },
      { k: 'fcf', n: '筹资' },
    ],
  },
  { key: 'dupont', label: '杜邦', rows: null, cols: [] },
  { key: 'growth', label: '成长', rows: null, cols: [] },
]

const basic = computed(() => profile.value?.basic || {})
const info = computed(() => profile.value?.profile || {})
const listing = computed(() => profile.value?.listing || {})
const segments = computed(() => profile.value?.segments || [])
const flow = computed(() => events.value?.flow || {})
const currentSheet = computed(() => SHEETS.find((s) => s.key === sheetTab.value) || SHEETS[0])
const sheetRows = computed(() => {
  if (!financials.value) return []
  return currentSheet.value.rows(financials.value) || []
})

/** 报表接口要 2.5 秒，切到财务 Tab 才拉，避免拖慢详情页首屏 */
async function ensureFinancials() {
  if (financials.value || !props.stock?.code) return
  try {
    financials.value = await api.financials(props.stock.code, 8)
    // 串行：后两个复用同一份报表缓存，避免并发时重复拉取
    dupont.value = await api.dupont(props.stock.code, 8)
    growth.value = await api.growth(props.stock.code, 8)
  } catch (err) {
    error.value = err.message
  }
}

async function ensureHolders() {
  if (holders.value || !props.stock?.code) return
  try {
    holders.value = await api.holders(props.stock.code)
  } catch (err) {
    error.value = err.message
  }
}

/** 股东户数减少 = 筹码集中，A 股语境下属偏多信号，与涨跌色相反 */function holderClass(change) {
  if (change == null) return ''
  return change < 0 ? 'up' : change > 0 ? 'down' : ''
}

function pctCell(v) {
  if (v == null) return '—'
  return (v > 0 ? '+' : '') + v.toFixed(1) + '%'
}

watch(tab, (v) => {
  if (v === 'finance') ensureFinancials()
  if (v === 'holders') ensureHolders()
})

const tabsData = computed(() => ({
  research: events.value?.research || [],
  notice: events.value?.notices || [],
  lhb: events.value?.lhb || [],
  dividend: events.value?.dividends || [],
}))

async function load() {
  if (!props.stock?.code) {
    profile.value = null
    events.value = null
    kline.value = []
    financials.value = null
    holders.value = null
    valuation.value = null
    growth.value = null
    return
  }
  loading.value = true
  error.value = ''
  financials.value = null
  holders.value = null
  valuation.value = null
  growth.value = null
  try {
    const [p, e, k] = await Promise.all([
      api.profile(props.stock.code),
      api.events(props.stock.code),
      api.kline(props.stock.code, 120),
    ])
    profile.value = p
    events.value = e
    kline.value = k.rows

    // 估值内部要构建行情+财务面板，冷启动较慢，放在首屏渲染之后再补
    api.stockValuation(props.stock.code)
      .then((v) => {
        valuation.value = v
      })
      .catch(() => {})
  } catch (err) {
    error.value = err.message
  } finally {
    loading.value = false
  }
}

watch(() => props.stock?.code, load, { immediate: true })
</script>

<template>
  <div class="detail">
    <div v-if="!stock" class="panel placeholder">
      <div class="empty">先在「盯盘」里选一只股票，再来看详情</div>
    </div>

    <template v-else>
      <div class="panel head">
        <div class="title">
          <span class="nm">{{ basic.name || stock.name }}</span>
          <span class="cd mono">{{ basic.code || stock.code }}</span>
          <span class="tag">{{ basic.board }}</span>
          <span class="tag">{{ basic.industry || '—' }}</span>
        </div>
        <div class="price mono" :class="trendClass(basic.pct_chg)">
          {{ num(basic.price) }}
          <span class="pct">{{ signPct(basic.pct_chg) }}</span>
        </div>
        <div class="metrics">
          <div class="m"><span>PE</span><b class="mono">{{ num(basic.pe_ttm) }}</b></div>
          <div class="m"><span>PB</span><b class="mono">{{ num(basic.pb) }}</b></div>
          <div class="m"><span>ROE</span><b class="mono">{{ num(basic.roe) }}%</b></div>
          <div class="m"><span>总市值</span><b class="mono">{{ money(basic.total_mv) }}</b></div>
          <div class="m"><span>换手</span><b class="mono">{{ num(basic.turnover_rate) }}%</b></div>
          <div class="m"><span>主力净额</span><b class="mono" :class="trendClass(flow.main_net_inflow)">{{ money(flow.main_net_inflow) }}</b></div>
        </div>
      </div>

      <div class="body">
        <KLineChart :rows="kline" :loading="loading" :title="basic.name || stock.name" class="chart" />

        <div class="panel side">
          <div class="tabs">
            <button v-for="t in TABS" :key="t.key" :class="{ on: tab === t.key }" @click="tab = t.key">
              {{ t.label }}
            </button>
          </div>

          <div class="tab-body">
            <template v-if="tab === 'basic'">
              <div v-if="valuation && valuation.pe_ttm != null" class="val-box">
                <div class="val-head">
                  <span class="lbl">估值定位</span>
                  <span class="vzone">{{ zoneOf(valuation.market_percentile) }}</span>
                </div>
                <div class="val-row">
                  <span class="vk">全市场分位</span>
                  <div class="vbar">
                    <div
                      class="vfill"
                      :style="{ width: (valuation.market_percentile ?? 0) + '%', background: valBarColor(valuation.market_percentile) }"
                    ></div>
                  </div>
                  <b class="mono">{{ valuation.market_percentile ?? '—' }}%</b>
                </div>
                <div class="val-row">
                  <span class="vk">行业分位</span>
                  <div class="vbar">
                    <div
                      class="vfill"
                      :style="{ width: (valuation.industry_percentile ?? 0) + '%', background: valBarColor(valuation.industry_percentile) }"
                    ></div>
                  </div>
                  <b class="mono">{{ valuation.industry_percentile ?? '—' }}%</b>
                </div>
                <div class="val-note">
                  PE {{ valuation.pe_ttm }} · {{ valuation.industry || '—' }} 中位
                  {{ valuation.industry_median_pe ?? '—' }} ·
                  <span :class="(valuation.premium_vs_industry ?? 0) < 0 ? 'up' : 'down'">
                    {{ premiumText(valuation.premium_vs_industry) }}
                  </span>
                </div>
              </div>

              <div class="kv"><span>上市日期</span><b>{{ listing.list_date || '—' }}</b></div>
              <div class="kv"><span>发行市盈率</span><b>{{ num(listing.issue_pe) }}</b></div>
              <div class="kv"><span>募资净额</span><b>{{ money(listing.raise_amount) }}</b></div>
              <div class="blk">
                <div class="lbl">主营业务</div>
                <p>{{ info.business || '—' }}</p>
              </div>
              <div class="blk">
                <div class="lbl">经营范围</div>
                <p class="scope">{{ info.scope || '—' }}</p>
              </div>
              <div class="blk">
                <div class="lbl">主营构成</div>
                <div v-for="(s, i) in segments" :key="i" class="seg">
                  <span class="seg-name">{{ s.name }}</span>
                  <span class="mono">{{ money(s.revenue) }}</span>
                  <span class="mono ratio">{{ ((s.ratio || 0) * 100).toFixed(1) }}%</span>
                </div>
                <div v-if="!segments.length" class="empty-mini">暂无数据</div>
              </div>
            </template>

            <template v-else-if="tab === 'finance'">
              <div class="subtabs">
                <button
                  v-for="s in SHEETS"
                  :key="s.key"
                  :class="{ on: sheetTab === s.key }"
                  @click="sheetTab = s.key"
                >
                  {{ s.label }}
                </button>
              </div>

              <template v-if="sheetTab === 'dupont'">
                <div v-if="dupont && dupont.current.roe != null" class="dupont">
                  <div class="dp-head">
                    <span class="dp-label">ROE · 年化</span>
                    <span class="dp-value mono">{{ dupont.current.roe }}%</span>
                  </div>
                  <div class="dp-tree">
                    <div class="dp-item">
                      <span class="dp-k">净利率</span>
                      <b class="mono">{{ dupont.current.net_margin }}%</b>
                    </div>
                    <div class="dp-item">
                      <span class="dp-k">资产周转率</span>
                      <b class="mono">{{ dupont.current.asset_turnover }}</b>
                    </div>
                    <div class="dp-item">
                      <span class="dp-k">权益乘数</span>
                      <b class="mono">{{ dupont.current.equity_multiplier }}</b>
                    </div>
                  </div>
                  <div class="dp-note">
                    累计 ROE {{ dupont.current.roe_cumulative }}%（期末净资产口径），
                    年化系数 ×{{ dupont.current.annualize }}。
                    顶部 ROE 取自业绩报表的加权平均口径，净资产年内容易大幅变动时两者会有差异。
                  </div>

                  <div class="lbl" style="margin-top: 12px">ROE 历史趋势</div>
                  <table class="fin-table">
                    <thead>
                      <tr>
                        <th>期间</th>
                        <th>ROE</th>
                        <th>净利率</th>
                        <th>周转</th>
                        <th>乘数</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-for="r in dupont.history" :key="r.period">
                        <td class="mono dim">{{ String(r.period).slice(0, 7) }}</td>
                        <td class="mono up">{{ r.roe }}</td>
                        <td class="mono">{{ r.net_margin }}</td>
                        <td class="mono">{{ r.asset_turnover }}</td>
                        <td class="mono">{{ r.equity_multiplier }}</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
                <div v-else class="empty-mini">{{ dupont ? '暂无杜邦数据' : '计算中…' }}</div>
              </template>

              <template v-else-if="sheetTab === 'growth'">
                <div v-if="growth && growth.rows.length">
                  <table class="fin-table">
                    <thead>
                      <tr>
                        <th>期间</th>
                        <th>营收同比</th>
                        <th>营收环比</th>
                        <th>净利同比</th>
                        <th>净利环比</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-for="r in growth.rows" :key="r.period">
                        <td class="mono dim">{{ r.period.slice(0, 7) }}</td>
                        <td class="mono" :class="trendClass(r.revenue_yoy)">{{ pctCell(r.revenue_yoy) }}</td>
                        <td class="mono" :class="trendClass(r.revenue_qoq)">{{ pctCell(r.revenue_qoq) }}</td>
                        <td class="mono" :class="trendClass(r.net_profit_yoy)">{{ pctCell(r.net_profit_yoy) }}</td>
                        <td class="mono" :class="trendClass(r.net_profit_qoq)">{{ pctCell(r.net_profit_qoq) }}</td>
                      </tr>
                    </tbody>
                  </table>
                  <div class="dp-note">
                    同比用累计值对比去年同期；环比先把累计还原成单季再比，
                    所以 Q2 通常为负（淡季），这是正常的季节性而非衰退。
                  </div>
                </div>
                <div v-else class="empty-mini">{{ growth ? '暂无成长数据' : '计算中…' }}</div>
              </template>

              <table v-else-if="sheetRows.length" class="fin-table">
                <thead>
                  <tr>
                    <th>期间</th>
                    <th v-for="c in currentSheet.cols" :key="c.k">{{ c.n }}</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="r in sheetRows" :key="r.period">
                    <td class="mono dim">{{ String(r.period).slice(0, 7) }}</td>
                    <td
                      v-for="c in currentSheet.cols"
                      :key="c.k"
                      class="mono"
                      :class="c.pct ? '' : (r[c.k] < 0 ? 'down' : '')"
                    >
                      {{ c.pct ? (r[c.k] == null ? '—' : r[c.k].toFixed(2) + '%') : money(r[c.k]) }}
                    </td>
                  </tr>
                </tbody>
              </table>
              <div v-else class="empty-mini">{{ financials ? '暂无报表数据' : '加载报表中…' }}</div>
            </template>

            <template v-else-if="tab === 'holders'">
              <template v-if="holders">
                <div class="hold-card">
                  <div class="hold-top">
                    <span class="hold-num mono">
                      {{ holders.count.current != null ? holders.count.current.toLocaleString() : '—' }}
                    </span>
                    <span v-if="holders.count.change != null" class="mono" :class="holderClass(holders.count.change)">
                      {{ holders.count.change > 0 ? '+' : '' }}{{ holders.count.change.toLocaleString() }}
                      ({{ (holders.count.change_pct ?? 0).toFixed(2) }}%)
                    </span>
                  </div>
                  <div class="hold-sub">
                    股东户数 · 截至 {{ holders.count.stat_date || '—' }}
                  </div>
                  <div class="kv"><span>户均持股市值</span><b>{{ money(holders.count.avg_value) }}</b></div>
                  <div class="kv"><span>公告日期</span><b>{{ holders.count.announce_date || '—' }}</b></div>
                  <div v-if="holders.count.current == null" class="empty-mini">
                    该股暂未披露股东户数
                  </div>
                </div>

                <div class="blk">
                  <div class="lbl">十大流通股东</div>
                  <div v-for="h in holders.top10" :key="h.rank" class="holder-row">
                    <span class="hr-rank mono">{{ h.rank }}</span>
                    <span class="hr-name">{{ h.name }}</span>
                    <span class="hr-ratio mono">{{ (h.ratio ?? 0).toFixed(2) }}%</span>
                  </div>
                  <div v-if="!holders.top10.length" class="empty-mini">暂无数据</div>
                </div>
              </template>
              <div v-else class="empty-mini">加载股东数据中…</div>
            </template>

            <template v-else-if="tab === 'research'">
              <a v-for="(r, i) in tabsData.research" :key="i" class="item" :href="r.url" target="_blank">
                <div class="item-main">{{ r.title }}</div>
                <div class="item-sub">
                  <span class="rating">{{ r.rating }}</span>
                  <span>{{ r.org }}</span>
                  <span class="mono dim">{{ r.date }}</span>
                </div>
              </a>
              <div v-if="!tabsData.research.length" class="empty-mini">暂无研报</div>
            </template>

            <template v-else-if="tab === 'notice'">
              <a v-for="(n, i) in tabsData.notice" :key="i" class="item" :href="n.url" target="_blank">
                <div class="item-main">{{ n.title }}</div>
                <div class="item-sub"><span class="tag">{{ n.type }}</span><span class="mono dim">{{ n.date }}</span></div>
              </a>
              <div v-if="!tabsData.notice.length" class="empty-mini">暂无公告</div>
            </template>

            <template v-else-if="tab === 'lhb'">
              <div v-for="(l, i) in tabsData.lhb" :key="i" class="item">
                <div class="item-main">{{ l.date }} · {{ l.reason }}</div>
                <div class="item-sub">
                  <span class="mono" :class="trendClass(l.net_buy)">净买 {{ money(l.net_buy) }}</span>
                  <span class="mono dim">{{ l.comment }}</span>
                </div>
              </div>
              <div v-if="!tabsData.lhb.length" class="empty-mini">近 90 日未上龙虎榜</div>
            </template>

            <template v-else>
              <div v-for="(d, i) in tabsData.dividend" :key="i" class="item">
                <div class="item-main">
                  {{ String(d.period).slice(0, 10) }} · 股息率 {{ ((d.dividend_yield || 0) * 100).toFixed(2) }}%
                </div>
                <div class="item-sub">
                  <span class="mono">{{ d['现金分红-现金分红比例描述'] || '—' }}</span>
                  <span class="dim">{{ d.progress }}</span>
                </div>
              </div>
              <div v-if="!tabsData.dividend.length" class="empty-mini">暂无分红记录</div>
            </template>
          </div>
        </div>
      </div>

      <div v-if="error" class="banner">{{ error }}</div>
    </template>
  </div>
</template>

<style scoped>
.detail {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
  position: relative;
}

.placeholder {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
}

.head {
  display: flex;
  align-items: center;
  gap: 18px;
  padding: 9px 14px;
  flex-wrap: wrap;
}

.title {
  display: flex;
  align-items: center;
  gap: 7px;
}

.nm {
  font-size: 15px;
  font-weight: 500;
}

.cd {
  font-size: 12px;
  color: var(--dim);
}

.price {
  font-size: 20px;
  font-weight: 500;
}

.pct {
  font-size: 12px;
  margin-left: 6px;
}

.metrics {
  flex: 1;
  display: flex;
  gap: 18px;
  justify-content: flex-end;
  flex-wrap: wrap;
}

.m {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.m span {
  font-size: 10px;
  color: var(--dim);
}

.m b {
  font-size: 13px;
  font-weight: 500;
}

.body {
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-columns: minmax(0, 1fr) 340px;
  gap: 10px;
}

.chart {
  min-height: 0;
}

.side {
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 3px;
  padding: 7px 8px;
  border-bottom: 1px solid var(--border);
}

.tabs button {
  padding: 3px 9px;
  font-size: 11px;
  color: var(--muted);
}

.tabs button.on {
  color: var(--text);
  border-color: var(--accent);
  background: #16233a;
}

.tab-body {
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding: 10px 12px 14px;
}

.kv {
  display: flex;
  justify-content: space-between;
  font-size: 12px;
  padding: 3px 0;
}

.kv span {
  color: var(--dim);
}

.blk {
  margin-top: 10px;
}

.lbl {
  font-size: 11px;
  color: var(--dim);
  margin-bottom: 4px;
}

.blk p {
  margin: 0;
  font-size: 12px;
  line-height: 1.65;
  color: var(--text);
}

.blk p.scope {
  color: var(--muted);
  max-height: 84px;
  overflow: auto;
}

.seg {
  display: grid;
  grid-template-columns: 1fr auto 52px;
  gap: 8px;
  font-size: 12px;
  padding: 3px 0;
  border-bottom: 1px solid rgba(34, 40, 52, 0.5);
}

.seg-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ratio {
  color: var(--muted);
  text-align: right;
}

.item {
  display: block;
  padding: 7px 0;
  border-bottom: 1px solid rgba(34, 40, 52, 0.5);
  color: inherit;
  text-decoration: none;
}

.item:hover .item-main {
  color: var(--accent);
}

.item-main {
  font-size: 12px;
  line-height: 1.5;
  margin-bottom: 3px;
}

.item-sub {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 11px;
  color: var(--muted);
}

.rating {
  color: var(--up);
}

.dim {
  color: var(--dim);
}

.empty-mini {
  padding: 18px 0;
  text-align: center;
  color: var(--dim);
  font-size: 12px;
}

.subtabs {
  display: flex;
  gap: 4px;
  margin-bottom: 8px;
}

.subtabs button {
  flex: 1;
  padding: 3px 0;
  font-size: 11px;
  color: var(--muted);
}

.subtabs button.on {
  color: var(--text);
  border-color: var(--accent);
  background: #16233a;
}

.fin-table {
  width: 100%;
  font-size: 11px;
}

.fin-table th {
  position: static;
  background: transparent;
  padding: 4px 4px;
  font-size: 10px;
  color: var(--dim);
  cursor: default;
}

.fin-table td {
  padding: 4px 4px;
}

.hold-card {
  background: var(--panel-2);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 9px 11px;
  margin-bottom: 10px;
}

.hold-top {
  display: flex;
  align-items: baseline;
  gap: 8px;
}

.hold-num {
  font-size: 18px;
  font-weight: 500;
}

.hold-sub {
  font-size: 10px;
  color: var(--dim);
  margin: 3px 0 7px;
}

.holder-row {
  display: grid;
  grid-template-columns: 16px 1fr 54px;
  gap: 7px;
  align-items: baseline;
  padding: 4px 0;
  border-bottom: 1px solid rgba(34, 40, 52, 0.5);
  font-size: 11px;
}

.hr-rank {
  color: var(--dim);
  font-size: 10px;
}

.hr-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.hr-ratio {
  text-align: right;
  color: var(--muted);
}

.dupont {
  display: flex;
  flex-direction: column;
}

.dp-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  padding: 8px 10px;
  background: var(--panel-2);
  border: 1px solid var(--border);
  border-radius: 8px;
}

.dp-label {
  font-size: 11px;
  color: var(--muted);
}

.dp-value {
  font-size: 20px;
  font-weight: 500;
  color: var(--up);
}

.dp-tree {
  margin: 8px 0 0;
  padding-left: 10px;
  border-left: 1px solid var(--border);
}

.dp-item {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  padding: 5px 0;
  border-bottom: 1px dashed rgba(34, 40, 52, 0.8);
  font-size: 12px;
}

.dp-k {
  color: var(--muted);
}

.dp-note {
  margin-top: 8px;
  font-size: 10px;
  color: var(--dim);
  line-height: 1.6;
}

.val-box {
  background: var(--panel-2);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 9px 11px;
  margin-bottom: 10px;
}

.val-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 7px;
}

.vzone {
  font-size: 10px;
  color: var(--muted);
  border: 1px solid var(--border);
  border-radius: 4px;
  padding: 1px 6px;
}

.val-row {
  display: grid;
  grid-template-columns: 62px 1fr 42px;
  align-items: center;
  gap: 7px;
  padding: 3px 0;
  font-size: 11px;
}

.vk {
  color: var(--dim);
}

.vbar {
  height: 5px;
  background: #1b2130;
  border-radius: 3px;
  overflow: hidden;
}

.vfill {
  height: 100%;
  border-radius: 3px;
}

.val-note {
  margin-top: 6px;
  font-size: 10px;
  color: var(--dim);
  line-height: 1.6;
}

.banner {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  padding: 6px 12px;
  border-radius: 6px;
  background: rgba(245, 69, 92, 0.1);
  border: 1px solid rgba(245, 69, 92, 0.3);
  color: #ff8a99;
  font-size: 12px;
}
</style>
