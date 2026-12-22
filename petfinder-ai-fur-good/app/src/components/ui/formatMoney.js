// English-locale formatters kept for code outside React. Components use `useT()` (money, ago) so the
// active language's locale applies; the implementation lives in src/i18n/core.js.
import { moneyIn, agoIn, DEFAULT_LANG } from '../../i18n/core.js'

/** "RM 1,355" as a string (thin space, tabular digits come from the CSS). */
export const money = (v, opts) => moneyIn(DEFAULT_LANG, v, opts)

/** Relative time, short: "3 days ago", "today". */
export const ago = (iso) => agoIn(DEFAULT_LANG, iso)
