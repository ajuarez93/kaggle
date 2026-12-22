import { useT } from '../../i18n/index.js'
import Money from './Money.jsx'

/**
 * Progress: 6-px bar, never over 100 %. raised >= goal fills 100 % and reads "funded";
 * over-funding shows "+RM 15 extra" in ink-3. `label` is the accessible name.
 */
export default function Progress({ raised, goal, label, showLine = true, size = 'md' }) {
  const { t, money } = useT()
  const r = Number(raised) || 0
  const g = Number(goal) || 0
  const p = g > 0 ? Math.min(100, Math.round((100 * r) / g)) : 0
  const funded = g > 0 && r >= g
  const extra = funded ? r - g : 0
  const name = label ?? t('progress.funded')
  return (
    <div className="progress-wrap">
      {showLine && (
        <div className="progress-line">
          <span className="num" style={{ color: 'var(--ink)' }}>
            {funded ? t('progress.funded') : <><Money value={r} /> <span className="faint">{t('common.of')}</span> <Money value={g} /></>}
            {extra > 0 && <span className="faint"> · {t('progress.extra', { amount: money(extra, { sign: true }) })}</span>}
          </span>
          <span className="faint num">{p}%</span>
        </div>
      )}
      <div className="progress" role="progressbar" aria-valuenow={p} aria-valuemin={0} aria-valuemax={100} aria-label={t('progress.aria', { label: name, raised: money(r), goal: money(g), pct: p })} style={size === 'sm' ? { height: 4 } : undefined}>
        <span style={{ width: `${p}%` }} />
      </div>
    </div>
  )
}

/** Small ring gauge (0..100) for the photo coach score. */
export function Ring({ value, size = 44, stroke = 4, label }) {
  const { t } = useT()
  const v = Math.max(0, Math.min(100, Math.round(Number(value) || 0)))
  const r = (size - stroke) / 2
  const c = 2 * Math.PI * r
  return (
    <span className="ring" style={{ width: size, height: size }} role="img" aria-label={t('ring.aria', { label: label ?? t('ring.score'), value: v })}>
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} aria-hidden="true">
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--paper-3)" strokeWidth={stroke} />
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--green)" strokeWidth={stroke} strokeLinecap="round" strokeDasharray={c} strokeDashoffset={c * (1 - v / 100)} />
      </svg>
      <span className="ring-val">{v}</span>
    </span>
  )
}
