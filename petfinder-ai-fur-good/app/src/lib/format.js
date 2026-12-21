const myr = new Intl.NumberFormat('en-MY', { style: 'currency', currency: 'MYR', maximumFractionDigits: 0 })
const myr2 = new Intl.NumberFormat('en-MY', { style: 'currency', currency: 'MYR', minimumFractionDigits: 2, maximumFractionDigits: 2 })
export const rm = (v) => myr.format(Math.round(Number(v) || 0))
export const rm2 = (v) => myr2.format(Number(v) || 0)
export const dateShort = (iso) => new Date(iso).toLocaleDateString('en-MY', { day: 'numeric', month: 'short', year: 'numeric' })
export const dateTime = (iso) => new Date(iso).toLocaleString('en-MY', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })
export const pct = (a, b) => (b > 0 ? Math.min(100, Math.round((100 * a) / b)) : 0)
export const sumBy = (arr, f) => arr.reduce((s, x) => s + (Number(f(x)) || 0), 0)
export const demoUrl = (file) => (file.startsWith('data:') || file.startsWith('blob:') ? file : `${import.meta.env.BASE_URL}demo/${file}`)

// Photos come in two shapes: mock/fixtures `{file}` (a file under public/demo or a data URL) and the
// S4 API `{photoId, url}` (served by CloudFront under /media/<key>). These helpers accept both.
const MEDIA_BASE = (import.meta.env.VITE_MEDIA_BASE || '').replace(/\/$/, '')
const isAbsolute = (u) => /^(https?:|data:|blob:)/.test(u)
export const photoKey = (p) => p.photoId ?? p.file
export const photoSrc = (p) => (p.url ? (isAbsolute(p.url) ? p.url : MEDIA_BASE + p.url) : demoUrl(p.file))
/** Source for the photo identified by `key` (photoId or file) in a campaign; falls back to the key as a demo file. */
export const photoSrcIn = (campaign, key) => {
  const p = (campaign.photos || []).find((x) => photoKey(x) === key)
  return p ? photoSrc(p) : demoUrl(String(key || ''))
}
export const coverSrc = (campaign) => photoSrcIn(campaign, campaign.cover)
