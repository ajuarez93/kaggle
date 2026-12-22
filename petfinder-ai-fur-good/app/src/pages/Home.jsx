import { useEffect, useMemo, useState } from 'react'
import { Plus, ScrollText } from 'lucide-react'
import api from '../api/index.js'
import { trustFor } from '../lib/trustEval.js'
import { useT } from '../i18n/index.js'
import AppealCard from '../components/AppealCard.jsx'
import Button from '../components/ui/Button.jsx'
import Money from '../components/ui/Money.jsx'
import EmptyState from '../components/ui/EmptyState.jsx'
import { CardSkeleton } from '../components/ui/Skeleton.jsx'

const FILTERS = ['all', 'verified', 'review', 'blocked']
const sum = (arr, f) => arr.reduce((s, x) => s + (Number(f(x)) || 0), 0)

export default function Home() {
  const { t } = useT()
  const [campaigns, setCampaigns] = useState(null)
  const [clinics, setClinics] = useState([])
  const [filter, setFilter] = useState('all')
  const [error, setError] = useState('')
  useEffect(() => {
    let alive = true
    Promise.all([api.listCampaigns(), api.listClinics()])
      .then(([c, k]) => {
        if (!alive) return
        setClinics(k)
        setCampaigns(c)
      })
      .catch((e) => alive && setError(e.message))
    return () => { alive = false }
  }, [])
  const rows = useMemo(() => (campaigns || []).map((c) => ({ c, status: trustFor(c, clinics).result.status, clinic: clinics.find((k) => k.id === c.clinicId) })), [campaigns, clinics])
  const shown = rows.filter((r) => filter === 'all' || r.status === filter)
  const totals = useMemo(() => ({
    raised: sum(rows, (r) => sum(r.c.items, (i) => i.raised_myr)),
    verified: rows.filter((r) => r.status === 'verified').length,
    clinics: new Set(rows.filter((r) => r.status !== 'blocked').map((r) => r.c.clinicId)).size,
  }), [rows])

  return (
    <>
      <section className="hero">
        <div>
          <span className="eyebrow">{t('home.eyebrow')}</span>
          <h1>{t('home.title')}</h1>
          <p className="lede">{t('home.lede')}</p>
          <div className="row">
            <Button to="/new" icon={<Plus size={18} aria-hidden="true" />}>{t('home.start')}</Button>
            <Button to="/ledger" variant="secondary" icon={<ScrollText size={18} aria-hidden="true" />}>{t('home.ledger')}</Button>
          </div>
        </div>
      </section>
      <div className="stats" aria-label={t('home.totals')}>
        <div className="stat"><b><Money value={totals.raised} /></b><span>{t('home.raised')}</span></div>
        <div className="stat"><b>{totals.verified}</b><span>{t('home.verifiedAppeals')}</span></div>
        <div className="stat"><b>{totals.clinics}</b><span>{t('home.clinics')}</span></div>
      </div>

      <div className="filters" role="group" aria-label={t('home.filterLabel')}>
        {FILTERS.map((k) => (
          <button key={k} type="button" aria-pressed={filter === k} onClick={() => setFilter(k)}>
            {t(`home.filter.${k}`)}{campaigns && k !== 'all' && <span className="count">{rows.filter((r) => r.status === k).length}</span>}
          </button>
        ))}
      </div>

      {error && <p className="muted" role="alert">{t('home.loadError', { error })}</p>}
      {!campaigns && !error && (
        <div className="grid grid-cards" aria-busy="true" aria-label={t('home.loading')}>
          {Array.from({ length: 6 }, (_, i) => <CardSkeleton key={i} />)}
        </div>
      )}
      {campaigns && shown.length === 0 && <EmptyState>{t('home.empty')}<br /></EmptyState>}
      <div className="grid grid-cards">
        {shown.map(({ c, status, clinic }) => <AppealCard key={c.id} campaign={c} status={status} clinic={clinic} />)}
      </div>

      <hr className="divider" style={{ marginTop: 48 }} />
      <section aria-labelledby="rules-h">
        <span className="eyebrow">{t('home.howEyebrow')}</span>
        <h2 id="rules-h">{t('home.howTitle')}</h2>
        <div className="rules-strip">
          {[1, 2, 3, 4, 5, 6].map((i) => (
            <div key={i} className="rule"><b>{t(`home.rule${i}.t`)}</b>{t(`home.rule${i}.d`)}</div>
          ))}
        </div>
      </section>
    </>
  )
}
