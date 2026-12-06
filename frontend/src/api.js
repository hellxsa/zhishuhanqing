const BASE = ''

/** 导出 Excel：直接开新窗口下载（GET 请求，浏览器自动处理） */
export function exportExcel(dataset, params = {}) {
  window.open(`${BASE}/api/export/${dataset}${qs(params)}`, '_blank')
}

async function request(path, options = {}) {
  const res = await fetch(BASE + path, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  const text = await res.text()
  let data
  try {
    data = text ? JSON.parse(text) : null
  } catch {
    throw new Error(`响应不是 JSON: ${text.slice(0, 120)}`)
  }
  if (!res.ok) {
    const detail = data?.detail
    const msg = typeof detail === 'string' ? detail : detail?.message || JSON.stringify(detail)
    throw new Error(msg || `HTTP ${res.status}`)
  }
  return data
}

function qs(params) {
  const search = new URLSearchParams()
  Object.entries(params || {}).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '') search.append(k, v)
  })
  const s = search.toString()
  return s ? `?${s}` : ''
}

export const api = {
  health: () => request('/api/health'),
  index: () => request('/api/index'),
  summary: (force = false) => request(`/api/summary${qs({ force })}`),
  spot: (params) => request(`/api/spot${qs(params)}`),
  rank: (limit = 20, force = false) => request(`/api/rank${qs({ limit, force })}`),
  board: (params) => request(`/api/board${qs(params)}`),
  limitup: (force = false, day) => request(`/api/limitup${qs({ force, day })}`),
  lhb: (days = 7, force = false) => request(`/api/lhb${qs({ days, force })}`),
  etf: (params) => request(`/api/etf${qs(params)}`),
  etfKline: (code, days = 250) => request(`/api/etf/${code}/kline${qs({ days })}`),
  etfHoldings: (code) => request(`/api/etf/${code}/holdings`),
  fund: (code, days = 500) => request(`/api/fund/${code}${qs({ days })}`),
  fundRank: (params) => request(`/api/fund/rank${qs(params)}`),
  portfolio: () => request('/api/portfolio'),
  addPosition: (payload) => request('/api/portfolio', { method: 'POST', body: JSON.stringify(payload) }),
  removePosition: (id) => request(`/api/portfolio/${id}`, { method: 'DELETE' }),
  alerts: () => request('/api/alerts'),
  addAlert: (payload) => request('/api/alerts', { method: 'POST', body: JSON.stringify(payload) }),
  removeAlert: (id) => request(`/api/alerts/${id}`, { method: 'DELETE' }),
  dca: () => request('/api/dca'),
  addDcaPlan: (payload) => request('/api/dca', { method: 'POST', body: JSON.stringify(payload) }),
  addDcaRecord: (pid, payload) => request(`/api/dca/${pid}/record`, { method: 'POST', body: JSON.stringify(payload) }),
  removeDcaPlan: (pid) => request(`/api/dca/${pid}`, { method: 'DELETE' }),
  removeDcaRecord: (rid) => request(`/api/dca/record/${rid}`, { method: 'DELETE' }),
  journal: (params) => request(`/api/journal${qs(params)}`),
  addJournal: (payload) => request('/api/journal', { method: 'POST', body: JSON.stringify(payload) }),
  reviewJournal: (id, payload) => request(`/api/journal/${id}/review`, { method: 'PUT', body: JSON.stringify(payload) }),
  removeJournal: (id) => request(`/api/journal/${id}`, { method: 'DELETE' }),
  screenFields: () => request('/api/screen/fields'),
  screen: (payload) => request('/api/screen', { method: 'POST', body: JSON.stringify(payload) }),
  profile: (code, force = false) => request(`/api/stock/${code}/profile${qs({ force })}`),
  events: (code, days = 90) => request(`/api/stock/${code}/events${qs({ days })}`),
  financials: (code, periods = 8) => request(`/api/stock/${code}/financials${qs({ periods })}`),
  holders: (code, period) => request(`/api/stock/${code}/holders${qs({ period })}`),
  dupont: (code, periods = 8) => request(`/api/stock/${code}/dupont${qs({ periods })}`),
  growth: (code, periods = 8) => request(`/api/stock/${code}/growth${qs({ periods })}`),
  valuationIndex: (symbol = '沪深300', force = false) =>
    request(`/api/valuation/index${qs({ symbol, force })}`),
  valuationIndustry: (minCount = 8) => request(`/api/valuation/industry${qs({ min_count: minCount })}`),
  stockValuation: (code) => request(`/api/stock/${code}/valuation`),
  compare: (codes) => request(`/api/compare${qs({ codes })}`),
  backtest: (payload) => request('/api/backtest', { method: 'POST', body: JSON.stringify(payload) }),
  valuationDist: (force = false, date) => request(`/api/valuation/distribution${qs({ force, date })}`),
  valuationDates: () => request('/api/valuation/dates'),
  watchlist: (force = false) => request(`/api/watchlist${qs({ force })}`),
  addWatch: (code, group) =>
    request('/api/watchlist', { method: 'POST', body: JSON.stringify({ code, group: group || '观察池' }) }),
  removeWatch: (key) => request(`/api/watchlist/${encodeURIComponent(key)}`, { method: 'DELETE' }),
  setWatchGroup: (key, group) => request('/api/watchlist/group', { method: 'PUT', body: JSON.stringify({ key, group }) }),
  kline: (code, days = 120, adjust = 'qfq') => request(`/api/kline/${code}${qs({ days, adjust })}`),
  intraday: (code) => request(`/api/stock/${code}/intraday`),
  snapshot: () => request('/api/snapshot', { method: 'POST' }),
}
