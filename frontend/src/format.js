export function num(v, digits = 2) {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return '—'
  return Number(v).toFixed(digits)
}

/** 金额：自动按 亿/万 缩放 */
export function money(v) {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return '—'
  const n = Number(v)
  const abs = Math.abs(n)
  if (abs >= 1e12) return (n / 1e12).toFixed(2) + '万亿'
  if (abs >= 1e8) return (n / 1e8).toFixed(2) + '亿'
  if (abs >= 1e4) return (n / 1e4).toFixed(1) + '万'
  return n.toFixed(0)
}

/** 涨跌颜色，0 为中性 */
export function trendClass(v) {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return 'flat'
  const n = Number(v)
  if (n > 0) return 'up'
  if (n < 0) return 'down'
  return 'flat'
}

export function signPct(v) {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return '—'
  const n = Number(v)
  return (n > 0 ? '+' : '') + n.toFixed(2) + '%'
}

export function signNum(v, digits = 2) {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return '—'
  const n = Number(v)
  return (n > 0 ? '+' : '') + n.toFixed(digits)
}

export function boardTag(board) {
  return { 主板: '', 创业板: '创', 科创板: '科', 北交所: '北' }[board] || ''
}

/** 分位 -> 贵贱判定 */
export function zoneOf(pct) {
  if (pct == null) return '未知'
  if (pct < 20) return '低估'
  if (pct < 40) return '偏低'
  if (pct <= 60) return '合理'
  if (pct < 80) return '偏高'
  return '高估'
}

/** 分位条颜色：分位本身就是"贵不贵"的信号，不能用一个固定渐变糊过去 */
export function valBarColor(pct) {
  if (pct == null) return '#2a3140'
  if (pct < 20) return '#17b26a'
  if (pct < 40) return '#5ec98f'
  if (pct <= 60) return '#8b93a3'
  if (pct < 80) return '#e8b339'
  return '#f5455c'
}

export function premiumText(p) {
  if (p == null || Number.isNaN(Number(p))) return '—'
  const n = Number(p)
  return n < 0 ? `折价 ${Math.abs(n * 100).toFixed(1)}%` : `溢价 ${(n * 100).toFixed(1)}%`
}
