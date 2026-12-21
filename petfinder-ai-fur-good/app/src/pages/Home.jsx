import { useEffect, useMemo, useState } from 'react'
import { Plus, ScrollText } from 'lucide-react'
import api from '../api/index.js'
import { trustFor } from '../lib/trustEval.js'
import AppealCard from '../components/AppealCard.jsx'
import Button from '../components/ui/Button.jsx'
import Money from '../components/ui/Money.jsx'
import EmptyState from '../components/ui/EmptyState.jsx'
import { CardSkeleton } from '../components/ui/Skeleton.jsx'

const FILTERS = [
  ['all', 'All'],
  ['verified', 'Verified'],
  ['review', 'Under review'],
  ['blocked', 'Blocked'],
]
const sum = (arr, f) => arr.reduce((s, x) => s + (Number(f(x)) || 0), 0)

export default function Home() {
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
          <span className="eyebrow">Rescue appeals, Malaysia</span>
          <h1>Give to the vet bill, not to a screenshot.</h1>
          <p className="lede">
            One animal per appeal, costs itemised by procedure, money earmarked to a verified clinic and recorded on a public ledger.
            Six explicit checks explain why each appeal can be trusted.
          </p>
          <div className="row">
            <Button to="/new" icon={<Plus size={18} aria-hidden="true" />}>Start an appeal</Button>
            <Button to="/ledger" variant="secondary" icon={<ScrollText size={18} aria-hidden="true" />}>Public ledger</Button>
          </div>
        </div>
      </section>
      <div className="stats" aria-label="Totals">
        <div className="stat"><b><Money value={totals.raised} /></b><span>raised, simulated</span></div>
        <div className="stat"><b>{totals.verified}</b><span>verified appeals</span></div>
        <div className="stat"><b>{totals.clinics}</b><span>clinics receiving funds</span></div>
      </div>

      <div className="filters" role="group" aria-label="Filter by trust status">
        {FILTERS.map(([k, label]) => (
          <button key={k} type="button" aria-pressed={filter === k} onClick={() => setFilter(k)}>
            {label}{campaigns && k !== 'all' && <span className="count">{rows.filter((r) => r.status === k).length}</span>}
          </button>
        ))}
      </div>

      {error && <p className="muted" role="alert">Appeals could not be loaded: {error}</p>}
      {!campaigns && !error && (
        <div className="grid grid-cards" aria-busy="true" aria-label="Loading appeals">
          {Array.from({ length: 6 }, (_, i) => <CardSkeleton key={i} />)}
        </div>
      )}
      {campaigns && shown.length === 0 && <EmptyState>No appeals with this status.<br /></EmptyState>}
      <div className="grid grid-cards">
        {shown.map(({ c, status, clinic }) => <AppealCard key={c.id} campaign={c} status={status} clinic={clinic} />)}
      </div>

      <hr className="divider" style={{ marginTop: 48 }} />
      <section aria-labelledby="rules-h">
        <span className="eyebrow">How trust works</span>
        <h2 id="rules-h">Six explicit checks, each with its reason</h2>
        <div className="rules-strip">
          <div className="rule"><b>Reused photo</b>Perceptual hash and image embedding against 68,223 indexed photos and every published appeal. Match: blocked.</div>
          <div className="rule"><b>Species check</b>The photos say cat or dog; the appeal must agree (80%+ confidence). Mismatch: blocked.</div>
          <div className="rule"><b>Description text</b>Character n-gram model trained on 12 documented scam templates in EN, MS and ZH. Above threshold: review.</div>
          <div className="rule"><b>Cost plausibility</b>Each item against published Malaysian vet price ranges. Over range × 1.2: review.</div>
          <div className="rule"><b>Verified clinic</b>Funds go to the clinic, never to a personal account. Unverified: escrow, payout held.</div>
          <div className="rule"><b>New account</b>Under 30 days: one active appeal, goal capped at RM 2,000.</div>
        </div>
      </section>
    </>
  )
}
