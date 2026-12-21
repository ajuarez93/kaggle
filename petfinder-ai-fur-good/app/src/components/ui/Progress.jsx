import Money from './Money.jsx'
import { money } from './formatMoney.js'

/**
 * Progress: 6-px bar, never over 100 %. raised >= goal fills 100 % and reads "funded";
 * over-funding shows "+RM 15 extra" in ink-3. `label` is the accessible name.
 */
export default function Progress({ raised, goal, label = 'Funded', showLine = true, size = 'md' }) {
  const r = Number(raised) || 0
  const g = Number(goal) || 0
  const p = g > 0 ? Math.min(100, Math.round((100 * r) / g)) : 0
  const funded = g > 0 && r >= g
  const extra = funded ? r - g : 0
  return (
    <div className="progress-wrap">
      {showLine && (
        <div className="progress-line">
          <span className="num" style={{ color: 'var(--ink)' }}>
            {funded ? 'Funded' : <><Money value={r} /> <span className="faint">of</span> <Money value={g} /></>}
            {extra > 0 && <span className="faint"> · {money(extra, { sign: true })} extra</span>}
          </span>
          <span className="faint num">{p}%</span>
        </div>
      )}
      <div className="progress" role="progressbar" aria-valuenow={p} aria-valuemin={0} aria-valuemax={100} aria-label={`${label}: ${money(r)} of ${money(g)}, ${p}%`} style={size === 'sm' ? { height: 4 } : undefined}>
        <span style={{ width: `${p}%` }} />
      </div>
    </div>
  )
}

/** Small ring gauge (0..100) for the photo coach score. */
export function Ring({ value, size = 44, stroke = 4, label = 'Score' }) {
  const v = Math.max(0, Math.min(100, Math.round(Number(value) || 0)))
  const r = (size - stroke) / 2
  const c = 2 * Math.PI * r
  return (
    <span className="ring" style={{ width: size, height: size }} role="img" aria-label={`${label} ${v} of 100`}>
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} aria-hidden="true">
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--paper-3)" strokeWidth={stroke} />
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--green)" strokeWidth={stroke} strokeLinecap="round" strokeDasharray={c} strokeDashoffset={c * (1 - v / 100)} />
      </svg>
      <span className="ring-val">{v}</span>
    </span>
  )
}
