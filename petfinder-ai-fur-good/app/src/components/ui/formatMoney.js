const fmt = new Intl.NumberFormat('en-MY', { maximumFractionDigits: 0 })
const fmt2 = new Intl.NumberFormat('en-MY', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const THIN = ' '

/** "RM 1,355" as a string (thin space, tabular digits come from the CSS). */
export const money = (v, { cents = false, sign = false } = {}) => {
  const n = Number(v) || 0
  const s = (cents ? fmt2 : fmt).format(Math.abs(cents ? n : Math.round(n)))
  return `${sign && n > 0 ? '+' : n < 0 ? '-' : ''}RM${THIN}${s}`
}

/** Relative time, short: "3 days ago", "today". */
export const ago = (iso) => {
  const d = (Date.now() - new Date(iso).getTime()) / 86_400_000
  if (d < 1) return 'today'
  if (d < 2) return 'yesterday'
  if (d < 30) return `${Math.floor(d)} days ago`
  if (d < 365) return `${Math.floor(d / 30)} months ago`
  return `${Math.floor(d / 365)} years ago`
}
