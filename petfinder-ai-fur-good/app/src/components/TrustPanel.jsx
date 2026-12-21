import { Check, AlertTriangle, Ban, Scale, ChevronDown } from 'lucide-react'
import { RULES, RULE_META, PHASH_MAX_HAMMING } from '../lib/trustRules.js'
import { TrustChip } from './ui/Badge.jsx'
import Notice from './Notice.jsx'

const EFFECT_ICON = { blocked: Ban, review: AlertTriangle, limits: Scale }
const INDEX_SIZE = '68,223'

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
          const meta = RULE_META[rule]
          const hit = result.rules[rule]
          const Icon = hit ? EFFECT_ICON[meta.effect] : Check
          return (
            <div key={rule} className={`trust-rule ${hit ? `hit ${meta.effect}` : 'pass'}`}>
              <span className="icon" aria-hidden="true"><Icon size={18} /></span>
              <div>
                <div className="t">{meta.label}</div>
                <div className="d">{reason(rule, hit, evaluation)}</div>
              </div>
              <span className="effect">{hit ? (meta.effect === 'limits' ? 'limits' : meta.effect) : 'pass'}</span>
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
