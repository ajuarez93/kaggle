import { rm, pct } from '../lib/format.js'

export default function ItemProgress({ items, max = 3 }) {
  const shown = items.slice(0, max)
  const rest = items.length - shown.length
  return (
    <div className="item-progress">
      {shown.map((it) => {
        const p = pct(it.raised_myr, it.amount_myr)
        return (
          <div key={it.id}>
            <div className="line">
              <span>{it.name}</span>
              <span>{rm(it.raised_myr)} / {rm(it.amount_myr)}</span>
            </div>
            <div className={`progress ${p >= 100 ? 'done' : ''}`} role="progressbar" aria-valuenow={p} aria-valuemin={0} aria-valuemax={100} aria-label={`${it.name}: ${p}% funded`}>
              <span style={{ width: `${p}%` }} />
            </div>
          </div>
        )
      })}
      {rest > 0 && <div className="muted" style={{ fontSize: '0.8rem' }}>+{rest} more item{rest > 1 ? 's' : ''}</div>}
    </div>
  )
}
