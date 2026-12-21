import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { MapPin, Stethoscope, Plus, ScrollText } from 'lucide-react'
import api from '../api/index.js'
import { evaluateCampaign } from '../lib/trustEval.js'
import { rm, sumBy, demoUrl } from '../lib/format.js'
import TrustChip from '../components/TrustChip.jsx'
import ItemProgress from '../components/ItemProgress.jsx'

const FILTERS = [
  ['all', 'All'],
  ['verified', 'Verified'],
  ['review', 'Under review'],
  ['blocked', 'Blocked'],
]

export default function Home() {
  const [campaigns, setCampaigns] = useState(null)
  const [clinics, setClinics] = useState([])
  const [filter, setFilter] = useState('all')
  useEffect(() => {
    let alive = true
    Promise.all([api.listCampaigns(), api.listClinics()]).then(([c, k]) => {
      if (!alive) return
      setClinics(k)
      setCampaigns(c)
    })
    return () => { alive = false }
  }, [])
  const rows = useMemo(() => (campaigns || []).map((c) => ({ c, ev: evaluateCampaign(c, clinics), clinic: clinics.find((k) => k.id === c.clinicId) })), [campaigns, clinics])
  const shown = rows.filter((r) => filter === 'all' || r.ev.result.status === filter)
  const totals = useMemo(() => ({
    raised: sumBy(rows, (r) => sumBy(r.c.items, (i) => i.raised_myr)),
    verified: rows.filter((r) => r.ev.result.status === 'verified').length,
    clinics: new Set(rows.map((r) => r.c.clinicId)).size,
  }), [rows])

  return (
    <>
      <section className="hero">
        <div>
          <div className="eyebrow">Rescue appeals, Malaysia</div>
          <h1>Give to the vet bill, not to a screenshot.</h1>
          <p className="lede">
            Each appeal is for one animal, itemised by procedure, paid straight to a verified clinic and recorded on a public ledger.
            Before it goes live, six explicit checks explain why you can trust it.
          </p>
          <div className="row">
            <Link to="/new" className="btn btn-primary"><Plus size={18} aria-hidden="true" /> Start an appeal</Link>
            <Link to="/ledger" className="btn btn-secondary"><ScrollText size={18} aria-hidden="true" /> Public ledger</Link>
          </div>
        </div>
        <div className="card pad" style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 12 }}>
          <div className="stat"><b>{rm(totals.raised)}</b><span>raised (simulated)</span></div>
          <div className="stat"><b>{totals.verified}</b><span>verified appeals</span></div>
          <div className="stat"><b>{totals.clinics}</b><span>clinics receiving funds</span></div>
        </div>
      </section>

      <div className="filters" role="group" aria-label="Filter by trust status">
        {FILTERS.map(([k, label]) => (
          <button key={k} type="button" aria-pressed={filter === k} onClick={() => setFilter(k)}>
            {label}{campaigns && k !== 'all' ? ` · ${rows.filter((r) => r.ev.result.status === k).length}` : ''}
          </button>
        ))}
      </div>

      {!campaigns && <p className="muted">Loading appeals…</p>}
      {campaigns && shown.length === 0 && <p className="muted">No appeals with this status.</p>}
      <div className="grid grid-cards">
        {shown.map(({ c, ev, clinic }) => {
          const goal = sumBy(c.items, (i) => i.amount_myr)
          const raised = sumBy(c.items, (i) => i.raised_myr)
          return (
            <Link key={c.id} to={`/appeal/${c.id}`} className="card appeal-card" aria-label={`${c.name}, ${c.species}, ${ev.result.status}`}>
              <div className="cover">
                <img src={demoUrl(c.cover)} alt={`${c.name}, ${c.species}`} loading="lazy" />
                <TrustChip status={ev.result.status} />
              </div>
              <div className="body">
                <h3>{c.name} <span className="muted" style={{ fontFamily: 'var(--font-sans)', fontSize: '0.85rem', fontWeight: 400 }}>· {c.species}</span></h3>
                <div className="meta">
                  <span><MapPin size={13} aria-hidden="true" /> {c.location}</span>
                  <span><Stethoscope size={13} aria-hidden="true" /> {clinic ? clinic.name : '—'}</span>
                </div>
                <ItemProgress items={c.items} />
                <div className="row" style={{ justifyContent: 'space-between', marginTop: 'auto', fontSize: '0.9rem' }}>
                  <span><b>{rm(raised)}</b> <span className="muted">of {rm(goal)}</span></span>
                  <span className="muted">{c.rescuerAlias}</span>
                </div>
              </div>
            </Link>
          )
        })}
      </div>

      <hr className="divider" />
      <section aria-labelledby="rules-h">
        <div className="eyebrow">How trust works</div>
        <h2 id="rules-h">Six explicit checks, each with its reason</h2>
        <div className="rules-strip">
          <div className="rule"><b>Reused photo</b>Perceptual hash against every published photo. Match → blocked.</div>
          <div className="rule"><b>Species check</b>The photos say cat or dog; the appeal must agree (80%+ confidence). Mismatch → blocked.</div>
          <div className="rule"><b>Description text</b>Character n-gram model trained on 12 documented scam templates in EN, MS and ZH. Above threshold → review.</div>
          <div className="rule"><b>Cost plausibility</b>Each item against published Malaysian vet price ranges. Over range × 1.2 → review.</div>
          <div className="rule"><b>Verified clinic</b>Funds go to the clinic, never to a personal account. Unverified → escrow, payout held.</div>
          <div className="rule"><b>New account</b>Under 30 days: one active appeal, goal capped at RM 2,000.</div>
        </div>
      </section>
    </>
  )
}
