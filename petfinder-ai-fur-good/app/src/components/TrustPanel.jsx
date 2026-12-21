import { Check, AlertTriangle, Ban, Info, Scale } from 'lucide-react'
import { RULES, RULE_META } from '../lib/trustRules.js'
import TrustChip from './TrustChip.jsx'

const EFFECT_ICON = { blocked: Ban, review: AlertTriangle, limits: Scale }

/** Explicit, hand-weighted rules; every signal gets a one-line plain-English explanation. */
export default function TrustPanel({ evaluation, compact = false, modelNotice = null }) {
  const { signals, scenario, result, details } = evaluation
  return (
    <section className="card pad trust-panel" aria-labelledby="trust-h">
      <div className="head">
        <div>
          <div className="eyebrow">Trust signals</div>
          <h3 id="trust-h" style={{ margin: 0 }}>{compact ? 'Why this status' : 'How this appeal was checked'}</h3>
        </div>
        <TrustChip status={result.status} />
      </div>
      {result.payout_blocked && result.status !== 'blocked' && (
        <p className="notice warn" style={{ marginBottom: 12 }}><Info size={18} aria-hidden="true" /> Donations are held in escrow; payout waits until the clinic is verified.</p>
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
                <div className="d">{details?.[rule] ?? meta.explain(signals, scenario)}</div>
              </div>
              <span className="effect">{hit ? (meta.effect === 'limits' ? 'limits' : `→ ${meta.effect}`) : 'pass'}</span>
            </div>
          )
        })}
      </div>
      {!compact && (
        <p className="muted" style={{ fontSize: '0.8rem', marginTop: 12, marginBottom: 0 }}>
          Rules are explicit and hand-weighted (not a trained score): a reused photo or a species mismatch blocks; anomalous text,
          out-of-range cost or an unverified clinic sends the appeal to review; a new account gets limits. Validated on 60 labelled
          synthetic appeals (status accuracy 0.95); no accuracy is claimed on real scams.
        </p>
      )}
    </section>
  )
}
