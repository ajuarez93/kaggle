// React side of the i18n layer: provider + `useT()`. No JSX so the file stays `.js`.
import { createContext, createElement, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { LANGS, DEFAULT_LANG, bundleFor, detectLang, saveLang } from './core.js'

export { LANGS, DEFAULT_LANG, translate, makeT, tEn } from './core.js'

const FALLBACK = { ...bundleFor(DEFAULT_LANG), setLang: () => {} }
export const I18nContext = createContext(FALLBACK)

/** Holds the active language (persisted in localStorage, default from navigator.language) and sets <html lang>. */
export function I18nProvider({ children }) {
  const [lang, setLangState] = useState(detectLang)
  const setLang = useCallback((next) => {
    if (!LANGS.includes(next)) return
    setLangState(next)
    saveLang(next)
  }, [])
  useEffect(() => {
    document.documentElement.lang = lang
  }, [lang])
  const value = useMemo(() => ({ ...bundleFor(lang), setLang }), [lang, setLang])
  return createElement(I18nContext.Provider, { value }, children)
}

/** `{ t, lang, setLang, money, number, ago, dateShort, dateTime }` for the active language. */
export const useT = () => useContext(I18nContext)
