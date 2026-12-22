import { Link } from 'react-router-dom'
import { MapPin, Stethoscope, EyeOff } from 'lucide-react'
import { coverSrc } from '../lib/format.js'
import { useT } from '../i18n/index.js'
import { TrustChip } from './ui/Badge.jsx'
import Progress from './ui/Progress.jsx'

const sum = (arr, f) => arr.reduce((s, x) => s + (Number(f(x)) || 0), 0)
/** The unfunded item with the largest remaining amount. */
const nextItem = (items) => items.map((it) => ({ it, left: it.amount_myr - it.raised_myr })).filter((x) => x.left > 0).sort((a, b) => b.left - a.left)[0]?.it || null

/**
 * Appeal card (DESIGN.md, Home): cover 4:3 with the trust chip, name + species, location and clinic,
 * one aggregate progress bar, the next unfunded item, footer with alias and age. Blocked appeals show a
 * desaturated cover, a red chip and a "Hidden from donors" ribbon, no progress bar.
 */
export default function AppealCard({ campaign: c, status, clinic, preview = false, coverUrl }) {
  const { t, money, ago } = useT()
  const goal = sum(c.items, (i) => i.amount_myr)
  const raised = sum(c.items, (i) => i.raised_myr)
  const next = nextItem(c.items)
  const blocked = status === 'blocked'
  const Tag = preview ? 'div' : Link
  const species = c.species ? t(`species.${c.species}`) : c.species
  const linkProps = preview ? { 'aria-label': t('card.previewAria', { name: c.name || t('card.yourAnimal') }) } : { to: `/appeal/${c.id}`, 'aria-label': `${c.name}, ${species}, ${t(`status.${status}`)}` }
  return (
    <Tag {...linkProps} className={`card appeal-card ${preview ? '' : 'clickable'} ${blocked ? 'blocked' : ''}`} style={{ padding: 0 }}>
      <div className="cover">
        {(coverUrl || c.cover) ? <img src={coverUrl || coverSrc(c)} alt={`${c.name || t('card.animal')}, ${species}`} loading="lazy" /> : <div style={{ height: '100%', display: 'grid', placeItems: 'center', color: 'var(--ink-3)', fontSize: '0.8125rem' }}>{t('card.noPhoto')}</div>}
        <TrustChip status={status} />
        {blocked && <span className="ribbon"><EyeOff size={14} aria-hidden="true" /> {t('card.hidden')}</span>}
      </div>
      <div className="body">
        <h3>{c.name || <span className="faint">{t('card.name')}</span>} <span className="species">{species}</span></h3>
        <div className="meta">
          <span><MapPin size={14} aria-hidden="true" /> <span>{c.location || '—'}</span></span>
          <span><Stethoscope size={14} aria-hidden="true" /> <span>{clinic ? clinic.name : t('card.noClinic')}</span></span>
        </div>
        {!blocked && <Progress raised={raised} goal={goal} label={t('card.fundedLabel', { name: c.name || t('common.appeal') })} />}
        {!blocked && next && <div className="next">{t('card.next')} <b>{next.name}</b> · {money(next.amount_myr)}</div>}
        {!blocked && !next && goal > 0 && <div className="next">{t('card.allFunded')}</div>}
        {blocked && <div className="next">{t('card.closed')}</div>}
        <div className="foot">
          <span>{t('card.by', { alias: c.rescuerAlias || t('common.you') })}</span>
          <span>{c.createdAt ? ago(c.createdAt) : t('card.notPublished')}</span>
        </div>
      </div>
    </Tag>
  )
}
