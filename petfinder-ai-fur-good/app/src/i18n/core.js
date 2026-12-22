// Pure i18n core (no React): dictionaries, `translate`, language detection and locale-aware formatting.
// `src/lib/trustRules.js` and the Node check script import this file, so it must stay free of DOM/React.
import en from './en.js'
import ms from './ms.js'

export const LANGS = ['en', 'ms']
export const DEFAULT_LANG = 'en'
export const STORAGE_KEY = 'pawtrust.lang'
export const LOCALE = { en: 'en-MY', ms: 'ms-MY' }
const DICTS = { en, ms }

const interpolate = (s, vars) => (vars ? s.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? String(vars[k]) : m)) : s)

/** Look up `key` in `lang` (English fallback); `vars.n` picks `key.one` / `key.other` when they exist. */
export function translate(lang, key, vars) {
  const dict = DICTS[lang] || en
  let s
  if (vars && typeof vars.n === 'number') {
    const k = `${key}.${vars.n === 1 ? 'one' : 'other'}`
    s = dict[k] ?? en[k]
  }
  s ??= dict[key] ?? en[key]
  if (s === undefined) return key
  return interpolate(s, vars)
}

export const makeT = (lang) => (key, vars) => translate(lang, key, vars)
/** English translator for code that runs outside React (rule reasons, the check script). */
export const tEn = makeT(DEFAULT_LANG)

/** Saved language, else the browser language when it is Malay, else English. */
export function detectLang() {
  try {
    const saved = localStorage.getItem(STORAGE_KEY)
    if (LANGS.includes(saved)) return saved
  } catch {
    /* storage unavailable */
  }
  const nav = typeof navigator !== 'undefined' ? navigator.language || '' : ''
  return /^ms(-|$)/i.test(nav) ? 'ms' : DEFAULT_LANG
}

export function saveLang(lang) {
  try {
    localStorage.setItem(STORAGE_KEY, lang)
  } catch {
    /* ignore */
  }
}

// Formatting: Intl with the locale of the active language. "RM" stays "RM" in both languages.
const THIN = ' '
const cache = {}
const nf = (lang, cents) => {
  const k = `${lang}:${cents ? 2 : 0}`
  cache[k] ??= new Intl.NumberFormat(LOCALE[lang] || LOCALE.en, cents ? { minimumFractionDigits: 2, maximumFractionDigits: 2 } : { maximumFractionDigits: 0 })
  return cache[k]
}

/** "RM 1,355" as a string (thin space, tabular digits come from the CSS). */
export function moneyIn(lang, v, { cents = false, sign = false } = {}) {
  const n = Number(v) || 0
  const s = nf(lang, cents).format(Math.abs(cents ? n : Math.round(n)))
  return `${sign && n > 0 ? '+' : n < 0 ? '-' : ''}RM${THIN}${s}`
}

export const numberIn = (lang, v) => nf(lang, false).format(Number(v) || 0)
export const dateShortIn = (lang, iso) => new Date(iso).toLocaleDateString(LOCALE[lang] || LOCALE.en, { day: 'numeric', month: 'short', year: 'numeric' })
export const dateTimeIn = (lang, iso) => new Date(iso).toLocaleString(LOCALE[lang] || LOCALE.en, { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })

/** Relative time, short: "3 days ago", "today". */
export function agoIn(lang, iso) {
  const t = makeT(lang)
  const d = (Date.now() - new Date(iso).getTime()) / 86_400_000
  if (d < 1) return t('time.today')
  if (d < 2) return t('time.yesterday')
  if (d < 30) return t('time.days', { n: Math.floor(d) })
  if (d < 365) return t('time.months', { n: Math.floor(d / 30) })
  return t('time.years', { n: Math.floor(d / 365) })
}

/** The bundle a page gets from `useT()`: translator plus locale-bound formatters. */
export const bundleFor = (lang) => ({
  lang,
  t: makeT(lang),
  money: (v, o) => moneyIn(lang, v, o),
  number: (v) => numberIn(lang, v),
  ago: (iso) => agoIn(lang, iso),
  dateShort: (iso) => dateShortIn(lang, iso),
  dateTime: (iso) => dateTimeIn(lang, iso),
})
