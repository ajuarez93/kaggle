import { LANGS, useT } from '../i18n/index.js'

/** EN · MS language switch (radio group, 44-px targets). Used in the nav and the footer. */
export default function LangSwitch({ size = 'md' }) {
  const { t, lang, setLang } = useT()
  return (
    <div className={`lang-switch ${size === 'sm' ? 'sm' : ''}`} role="radiogroup" aria-label={t('lang.label')}>
      {LANGS.map((l, i) => (
        <span key={l} className="row" style={{ gap: 0 }}>
          {i > 0 && <span className="sep" aria-hidden="true">·</span>}
          <button type="button" role="radio" aria-checked={lang === l} lang={l} title={t(`lang.${l}.full`)} aria-label={t(`lang.${l}.full`)} onClick={() => setLang(l)}>
            {t(`lang.${l}`)}
          </button>
        </span>
      ))}
    </div>
  )
}
