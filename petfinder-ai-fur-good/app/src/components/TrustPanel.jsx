import { Check, AlertTriangle, Ban, Scale, ChevronDown, CircleDashed } from 'lucide-react'
import { RULES, RULE_META, PHASH_MAX_HAMMING, TEXT_THRESHOLD } from '../lib/trustRules.js'
import { TrustChip } from './ui/Badge.jsx'
import Notice from './Notice.jsx'

const EFFECT_ICON = { blocked: Ban, review: AlertTriangle, limits: Scale }
const INDEX_SIZE = '68,223'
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
function reason(rule, hit, evaluation) {
  const { signals, scenario, details } = evaluation
  if (rule === 'reused_photo') {
    const ham = (signals.photos || []).map((p) => p.hamming).filter((h) => h !== null && h !== undefined)
    if (hit) {
      const m = ham.length ? Math.min(...ham) : null
      return details?.[rule] || `A photo matches one already published${m !== null ? ` (perceptual-hash distance ${m}, limit ${PHASH_MAX_HAMMING})` : ''}.`
    }
    if (!(signals.photos || []).length) return `Add photos to run the check against ${INDEX_SIZE} indexed photos and every published appeal.`
    return `Checked against ${INDEX_SIZE} indexed photos and every published appeal: no match.`
  }
  return details?.[rule] ?? RULE_META[rule].explain(signals, scenario)
}

/** A few words per rule for the compact summary; the long explanation stays in the detailed panel only. */
function shortReason(rule, hit, evaluation) {
  const { signals, scenario } = evaluation
  const photos = signals.photos || []
  switch (rule) {
    case 'reused_photo': {
      if (hit) return 'Matches a published photo'
      return photos.length ? `No match in ${INDEX_SIZE} photos` : 'No photos yet'
    }
    case 'species_mismatch': {
      if (isNeutral(rule, evaluation)) return 'Choose the species'
      const p = signals.species?.p_cat
      if (p === null || p === undefined) return photos.length ? 'Not read from the photos' : 'No photos yet'
      const pred = p >= 0.5 ? 'cat' : 'dog'
      const conf = pct(Math.max(p, 1 - p))
      return hit ? `Photos look like a ${pred} (${conf}%)` : `Photos agree: ${pred} (${conf}%)`
    }
    case 'text_anomalous':
      return `Score ${Number(signals.text_score || 0).toFixed(3)}, ${hit ? 'above' : 'under'} ${TEXT_THRESHOLD.toFixed(3)}`
    case 'cost_out_of_range': {
      const cost = signals.cost || []
      if (!cost.length) return 'No items yet'
      const high = cost.filter((c) => c.status === 'above_range').length
      return hit ? `${high} item${high > 1 ? 's' : ''} above range` : 'Within published ranges'
    }
    case 'clinic_unverified':
      return hit ? 'Not verified: funds held' : 'Verified clinic'
    case 'new_account': {
      const d = Number(scenario.account_age_days || 0)
      return hit ? `${d} days old: limits apply` : `${d} days old`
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
  const { result } = evaluation
  const hits = RULES.filter((r) => result.rules[r]).length
  const headline = hits === 0 ? 'All six checks passed' : `${hits} of six checks flagged`
  return (
    <section className="card trust-summary" aria-labelledby="trust-sum-h">
      <div className="head">
        <TrustChip status={result.status} size="lg" />
        <h2 id="trust-sum-h">{headline}</h2>
        <a href="#trust-h">How this appeal was checked</a>
      </div>
      <ul className="rows">
        {RULES.map((rule) => {
          const st = rowState(rule, evaluation)
          return (
            <li key={rule} className={st.cls}>
              <span className="icon" aria-hidden="true"><st.Icon size={16} /></span>
              <b>{st.meta.label}</b>
              <span title={reason(rule, st.hit, evaluation)}>{shortReason(rule, st.hit, evaluation)}</span>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

/** Explicit, hand-weighted rules; each row: status icon, title, one-line reason, effect. */
export default function TrustPanel({ evaluation, compact = false, modelNotice = null, title }) {
  const { result } = evaluation
  return (
    <section className="card pad trust-panel" aria-labelledby="trust-h">
      <div className="card-h">
        <div>
          <span className="eyebrow" style={{ marginBottom: 4 }}>Trust signals</span>
          <h3 id="trust-h" style={{ fontSize: '1.25rem' }}>{title || (compact ? 'What donors will see' : 'How this appeal was checked')}</h3>
        </div>
        <TrustChip status={result.status} size="lg" />
      </div>
      {result.payout_blocked && result.status !== 'blocked' && (
        <Notice kind="held" style={{ marginBottom: 12 }}>Donations are held in escrow; the payout waits until the clinic is verified.</Notice>
      )}
      {modelNotice}
      <div>
        {RULES.map((rule) => {
          const st = rowState(rule, evaluation)
          return (
            <div key={rule} className={`trust-rule ${st.cls}`}>
              <span className="icon" aria-hidden="true"><st.Icon size={18} /></span>
              <div>
                <div className="t">{st.meta.label}</div>
                <div className="d">{reason(rule, st.hit, evaluation)}</div>
              </div>
              <span className="effect">{st.effect}</span>
            </div>
          )
        })}
      </div>
      <details className="disclosure" style={{ marginTop: 8 }}>
        <summary>Why these rules <ChevronDown size={16} aria-hidden="true" /></summary>
        <div className="body">
          Rules are explicit and hand-weighted, not a trained score: a reused photo or a species mismatch blocks; anomalous text,
          an out-of-range cost or an unverified clinic sends the appeal to review; a new account gets limits. Validated on 60 labelled
          synthetic appeals (status accuracy 0.95); no accuracy is claimed on real scams. The reused-photo check compares a perceptual
          hash and an image embedding against the indexed PetFinder.my photos and every appeal published here.
        </div>
      </details>
    </section>
  )
}
