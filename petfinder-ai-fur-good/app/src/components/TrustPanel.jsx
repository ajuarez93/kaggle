import { Check, AlertTriangle, Ban, Scale, ChevronDown, CircleDashed } from 'lucide-react'
import { RULES, RULE_META, PHASH_MAX_HAMMING, TEXT_THRESHOLD } from '../lib/trustRules.js'
import { useT } from '../i18n/index.js'
import { TrustChip } from './ui/Badge.jsx'
import Notice from './Notice.jsx'

const EFFECT_ICON = { blocked: Ban, review: AlertTriangle, limits: Scale }
const INDEX_SIZE = 68_223
const pct = (x) => Math.round(100 * x)

/** A rule with nothing to judge yet: no species chosen (the form blocks publishing; the rule stays neutral, not blocked). */
const isNeutral = (rule, evaluation) => rule === 'species_mismatch' && !evaluation.scenario?.species_declared

/** Row presentation shared by the detailed panel and the compact summary. */
function rowState(rule, evaluation) {
  const meta = RULE_META[rule]
  const hit = Boolean(evaluation.result.rules[rule])
  if (isNeutral(rule, evaluation)) return { meta, hit: false, cls: 'neutral', Icon: CircleDashed, effect: 'choose' }
  return { meta, hit, cls: hit ? `hit ${meta.effect}` : 'pass', Icon: hit ? EFFECT_ICON[meta.effect] : Check, effect: hit ? meta.effect : 'pass' }
}

/** One-line reason per rule; the reused-photo copy follows DESIGN.md (never "could not be checked yet"). */
function reason(rule, hit, evaluation, t, number) {
  const { signals, scenario, details } = evaluation
  const index = number(INDEX_SIZE)
  if (rule === 'reused_photo') {
    const ham = (signals.photos || []).map((p) => p.hamming).filter((h) => h !== null && h !== undefined)
    if (hit) {
      const m = ham.length ? Math.min(...ham) : null
      return details?.[rule] || t('trust.reason.reusedHit', { dist: m !== null ? t('trust.reason.reusedDist', { m, limit: PHASH_MAX_HAMMING }) : '' })
    }
    if (!(signals.photos || []).length) return t('trust.reason.addPhotos', { index })
    return t('trust.reason.noMatch', { index })
  }
  return details?.[rule] ?? RULE_META[rule].explain(signals, scenario, t)
}

/** A few words per rule for the compact summary; the long explanation stays in the detailed panel only. */
function shortReason(rule, hit, evaluation, t, number) {
  const { signals, scenario } = evaluation
  const photos = signals.photos || []
  switch (rule) {
    case 'reused_photo': {
      if (hit) return t('trust.short.reusedHit')
      return photos.length ? t('trust.short.noMatchIn', { index: number(INDEX_SIZE) }) : t('trust.short.noPhotos')
    }
    case 'species_mismatch': {
      if (isNeutral(rule, evaluation)) return t('trust.short.chooseSpecies')
      const p = signals.species?.p_cat
      if (p === null || p === undefined) return photos.length ? t('trust.short.notRead') : t('trust.short.noPhotos')
      const pred = t(`species.${p >= 0.5 ? 'cat' : 'dog'}`)
      const conf = pct(Math.max(p, 1 - p))
      return t(hit ? 'trust.short.lookLike' : 'trust.short.agree', { pred, conf })
    }
    case 'text_anomalous':
      return t('trust.short.text', { score: Number(signals.text_score || 0).toFixed(3), rel: t(hit ? 'trust.short.above' : 'trust.short.under'), threshold: TEXT_THRESHOLD.toFixed(3) })
    case 'cost_out_of_range': {
      const cost = signals.cost || []
      if (!cost.length) return t('trust.short.noItems')
      const high = cost.filter((c) => c.status === 'above_range').length
      return hit ? t('trust.short.aboveRange', { n: high }) : t('trust.short.within')
    }
    case 'clinic_unverified':
      return t(hit ? 'trust.short.clinicHit' : 'trust.short.clinicOk')
    case 'new_account': {
      const d = Number(scenario.account_age_days || 0)
      return t(hit ? 'trust.short.newAccount' : 'trust.short.age', { d })
    }
    default:
      return ''
  }
}

/**
 * Compact summary for the appeal page: status chip, headline, six one-line rows (icon, rule, short reason) and a link to
 * the detailed panel. Full width above the two-column grid so it is visible without scrolling at 1080p.
 */
export function TrustSummary({ evaluation }) {
  const { t, number } = useT()
  const { result } = evaluation
  const hits = RULES.filter((r) => result.rules[r]).length
  const headline = hits === 0 ? t('trust.summary.allPassed') : t('trust.summary.flagged', { n: hits })
  return (
    <section className="card trust-summary" aria-labelledby="trust-sum-h">
      <div className="head">
        <TrustChip status={result.status} size="lg" />
        <h2 id="trust-sum-h">{headline}</h2>
        <a href="#trust-h">{t('trust.summary.link')}</a>
      </div>
      <ul className="rows">
        {RULES.map((rule) => {
          const st = rowState(rule, evaluation)
          return (
            <li key={rule} className={st.cls}>
              <span className="icon" aria-hidden="true"><st.Icon size={16} /></span>
              <b>{t(`rules.${rule}.label`)}</b>
              <span title={reason(rule, st.hit, evaluation, t, number)}>{shortReason(rule, st.hit, evaluation, t, number)}</span>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

/** Explicit, hand-weighted rules; each row: status icon, title, one-line reason, effect. */
export default function TrustPanel({ evaluation, compact = false, modelNotice = null, title }) {
  const { t, number } = useT()
  const { result } = evaluation
  return (
    <section className="card pad trust-panel" aria-labelledby="trust-h">
      <div className="card-h">
        <div>
          <span className="eyebrow" style={{ marginBottom: 4 }}>{t('trust.panel.eyebrow')}</span>
          <h3 id="trust-h" style={{ fontSize: '1.25rem' }}>{title || t(compact ? 'trust.panel.titleCompact' : 'trust.panel.title')}</h3>
        </div>
        <TrustChip status={result.status} size="lg" />
      </div>
      {result.payout_blocked && result.status !== 'blocked' && (
        <Notice kind="held" style={{ marginBottom: 12 }}>{t('trust.panel.held')}</Notice>
      )}
      {modelNotice}
      <div>
        {RULES.map((rule) => {
          const st = rowState(rule, evaluation)
          return (
            <div key={rule} className={`trust-rule ${st.cls}`}>
              <span className="icon" aria-hidden="true"><st.Icon size={18} /></span>
              <div>
                <div className="t">{t(`rules.${rule}.label`)}</div>
                <div className="d">{reason(rule, st.hit, evaluation, t, number)}</div>
              </div>
              <span className="effect">{t(`trust.effect.${st.effect}`)}</span>
            </div>
          )
        })}
      </div>
      <details className="disclosure" style={{ marginTop: 8 }}>
        <summary>{t('trust.panel.why')} <ChevronDown size={16} aria-hidden="true" /></summary>
        <div className="body">{t('trust.panel.whyBody')}</div>
      </details>
    </section>
  )
}
