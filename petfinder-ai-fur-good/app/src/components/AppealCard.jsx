import { Link } from 'react-router-dom'
import { MapPin, Stethoscope, EyeOff } from 'lucide-react'
import { coverSrc } from '../lib/format.js'
import { TrustChip } from './ui/Badge.jsx'
import Progress from './ui/Progress.jsx'
import { money, ago } from './ui/formatMoney.js'

const sum = (arr, f) => arr.reduce((s, x) => s + (Number(f(x)) || 0), 0)
/** The unfunded item with the largest remaining amount. */
const nextItem = (items) => items.map((it) => ({ it, left: it.amount_myr - it.raised_myr })).filter((x) => x.left > 0).sort((a, b) => b.left - a.left)[0]?.it || null

/**
 * Appeal card (DESIGN.md, Home): cover 4:3 with the trust chip, name + species, location and clinic,
 * one aggregate progress bar, the next unfunded item, footer with alias and age. Blocked appeals show a
 * desaturated cover, a red chip and a "Hidden from donors" ribbon, no progress bar.
 */
export default function AppealCard({ campaign: c, status, clinic, preview = false, coverUrl }) {
  const goal = sum(c.items, (i) => i.amount_myr)
  const raised = sum(c.items, (i) => i.raised_myr)
  const next = nextItem(c.items)
  const blocked = status === 'blocked'
  const Tag = preview ? 'div' : Link
  const linkProps = preview ? { 'aria-label': `Preview of the appeal card for ${c.name || 'your animal'}` } : { to: `/appeal/${c.id}`, 'aria-label': `${c.name}, ${c.species}, ${status}` }
  return (
    <Tag {...linkProps} className={`card appeal-card ${preview ? '' : 'clickable'} ${blocked ? 'blocked' : ''}`} style={{ padding: 0 }}>
      <div className="cover">
        {(coverUrl || c.cover) ? <img src={coverUrl || coverSrc(c)} alt={`${c.name || 'Animal'}, ${c.species}`} loading="lazy" /> : <div style={{ height: '100%', display: 'grid', placeItems: 'center', color: 'var(--ink-3)', fontSize: '0.8125rem' }}>No photo yet</div>}
        <TrustChip status={status} />
        {blocked && <span className="ribbon"><EyeOff size={14} aria-hidden="true" /> Hidden from donors</span>}
      </div>
      <div className="body">
        <h3>{c.name || <span className="faint">Name</span>} <span className="species">{c.species}</span></h3>
        <div className="meta">
          <span><MapPin size={14} aria-hidden="true" /> <span>{c.location || '—'}</span></span>
          <span><Stethoscope size={14} aria-hidden="true" /> <span>{clinic ? clinic.name : 'No clinic yet'}</span></span>
        </div>
        {!blocked && <Progress raised={raised} goal={goal} label={`${c.name || 'Appeal'} funded`} />}
        {!blocked && next && <div className="next">Next: <b>{next.name}</b> · {money(next.amount_myr)}</div>}
        {!blocked && !next && goal > 0 && <div className="next">All items funded</div>}
        {blocked && <div className="next">Donations closed until an admin resolves the alert.</div>}
        <div className="foot">
          <span>by {c.rescuerAlias || 'you'}</span>
          <span>{c.createdAt ? ago(c.createdAt) : 'not published'}</span>
        </div>
      </div>
    </Tag>
  )
}
