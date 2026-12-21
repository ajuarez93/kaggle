import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Search, Download, Receipt } from 'lucide-react'
import api, { isRemote } from '../api/index.js'
import { dateTime } from '../lib/format.js'
import Notice from '../components/Notice.jsx'
import Badge, { HeldChip, SimulatedChip } from '../components/ui/Badge.jsx'
import Hash from '../components/ui/Hash.jsx'
import Money from '../components/ui/Money.jsx'
import { money } from '../components/ui/formatMoney.js'
import Button from '../components/ui/Button.jsx'
import Skeleton from '../components/ui/Skeleton.jsx'
import EmptyState from '../components/ui/EmptyState.jsx'
import { useToast } from '../components/ui/toastContext.js'

const KIND = { donation: ['Donation', 'green'], sponsor_match: ['Sponsor match', 'blue'], tip: ['Tip', 'neutral'], payout: ['Payout', 'amber'] }
const METHOD = { card: 'card', fpx: 'FPX', duitnow: 'DuitNow', ewallet: 'e-wallet', sponsor: 'sponsor', payout: 'payout' }
const TYPES = [['all', 'All'], ['donation', 'Donations'], ['sponsor_match', 'Sponsor match'], ['tip', 'Tips'], ['payout', 'Payouts'], ['held', 'Held']]
const sum = (arr, f) => arr.reduce((s, x) => s + (Number(f(x)) || 0), 0)
const csvCell = (v) => {
  const s = String(v ?? '')
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s
}

export default function Ledger() {
  const [params] = useSearchParams()
  const toast = useToast()
  const [rows, setRows] = useState(null)
  const [campaigns, setCampaigns] = useState([])
  const [clinics, setClinics] = useState([])
  const [error, setError] = useState('')
  const [q, setQ] = useState(params.get('q') || '')
  const [type, setType] = useState('all')
  const [csv, setCsv] = useState(null)
  useEffect(() => {
    let alive = true
    Promise.all([api.getLedger(), api.listCampaigns(), api.listClinics()])
      .then(([l, c, k]) => {
        if (!alive) return
        setRows(l)
        setCampaigns(c)
        setClinics(k)
      })
      .catch((e) => alive && setError(e.message))
    return () => { alive = false }
  }, [])
  const byC = useMemo(() => Object.fromEntries(campaigns.map((c) => [c.id, c])), [campaigns])
  const byK = useMemo(() => Object.fromEntries(clinics.map((k) => [k.id, k])), [clinics])
  const view = useMemo(() => {
    const needle = q.trim().toLowerCase()
    return (rows || [])
      .map((r) => {
        const c = byC[r.campaignId]
        const item = c?.items.find((i) => i.id === r.itemId)
        const clinic = r.clinicId ? byK[r.clinicId]?.name || r.clinicId : 'PetFinder.my'
        return { r, c, item: item ? item.name : r.kind === 'tip' ? 'Tip to PetFinder.my' : r.kind === 'payout' ? 'All funded items' : '—', clinic }
      })
      .filter(({ r, c, item, clinic }) => {
        if (type === 'held' && !r.held) return false
        if (type !== 'all' && type !== 'held' && r.kind !== type) return false
        if (!needle) return true
        return [c?.name, r.campaignId, item, clinic, r.receiptHash, r.id].some((s) => String(s || '').toLowerCase().includes(needle))
      })
  }, [rows, byC, byK, q, type])
  const total = rows ? sum(rows.filter((r) => r.kind === 'donation' || r.kind === 'sponsor_match'), (r) => r.amount_myr) : 0

  const downloadCsv = () => {
    const head = ['date', 'appeal_id', 'appeal', 'item', 'type', 'method', 'held', 'amount_myr', 'clinic', 'receipt_hash']
    const lines = view.map(({ r, c, item, clinic }) => [r.date, r.campaignId, c?.name || '', item, r.kind, r.method, r.held ? 'yes' : 'no', r.amount_myr, clinic, r.receiptHash].map(csvCell).join(','))
    const text = [head.join(','), ...lines].join('\n')
    setCsv(text)
    try {
      const url = URL.createObjectURL(new Blob([text], { type: 'text/csv;charset=utf-8' }))
      const a = document.createElement('a')
      a.href = url
      a.download = `pawtrust-ledger-${new Date().toISOString().slice(0, 10)}.csv`
      document.body.appendChild(a)
      a.click()
      a.remove()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
      toast?.(`CSV with ${view.length} rows prepared`, 'ok')
    } catch {
      toast?.('Download blocked here; copy the CSV from the text box', 'bad')
    }
  }

  return (
    <>
      <div className="page-head">
        <div>
          <span className="eyebrow">Public ledger</span>
          <h1>Every ringgit, item by item</h1>
          <p className="lede">Each entry is a payment earmarked to one cost item of one appeal and assigned to its clinic.{rows ? ` ${rows.length} entries, ${money(total)} to clinics.` : ''}</p>
        </div>
      </div>
      <Notice kind="info" style={{ marginBottom: 16 }}>
        <b>Redacted under the Personal Data Protection Act 2010.</b> No donor or rescuer names, emails or documents; rescuers appear by alias. {isRemote ? <SimulatedChip size="micro">non-card payments simulated</SimulatedChip> : <SimulatedChip size="micro">all payments simulated</SimulatedChip>}
      </Notice>

      <div className="toolbar">
        <div className="search">
          <Search size={16} aria-hidden="true" />
          <label htmlFor="ledger-q" className="sr-only">Search appeal, clinic or receipt hash</label>
          <input id="ledger-q" type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search appeal, clinic, hash" />
        </div>
        <div className="filters" role="group" aria-label="Filter by type">
          {TYPES.map(([k, label]) => <button key={k} type="button" aria-pressed={type === k} onClick={() => setType(k)}>{label}</button>)}
        </div>
        <Button variant="secondary" size="sm" icon={<Download size={16} aria-hidden="true" />} onClick={downloadCsv} disabled={!rows || view.length === 0}>CSV ({view.length})</Button>
      </div>
      {csv !== null && (
        <div className="csv-fallback field mb-16">
          <label htmlFor="csv-text">CSV of the rows on screen. If the download did not start, copy it from here.</label>
          <textarea id="csv-text" readOnly value={csv} onFocus={(e) => e.target.select()} />
          <div className="row"><Button variant="ghost" size="sm" onClick={() => setCsv(null)}>Hide</Button></div>
        </div>
      )}

      {error && <Notice kind="bad">The ledger could not be loaded: {error}</Notice>}
      {!rows && !error && <div className="card pad" aria-busy="true"><Skeleton count={8} height={20} /></div>}
      {rows && view.length === 0 && <div className="card"><EmptyState icon={<Receipt size={22} aria-hidden="true" />}>No entries match this search.</EmptyState></div>}
      {rows && view.length > 0 && (
        <div className="card table-wrap" style={{ padding: 0 }}>
          <table className="tbl stacked">
            <thead>
              <tr>
                <th>Date</th>
                <th>Appeal</th>
                <th>Item</th>
                <th>Type</th>
                <th className="num">Amount</th>
                <th>Clinic</th>
                <th>Receipt</th>
              </tr>
            </thead>
            <tbody>
              {view.map(({ r, c, item, clinic }) => {
                const [label, tone] = KIND[r.kind] || [r.kind, 'neutral']
                return (
                  <tr key={r.id}>
                    <td data-label="Date" className="mono nowrap">{dateTime(r.date)}</td>
                    <td data-label="Appeal">{c ? <Link to={`/appeal/${c.id}`}>{c.name}</Link> : r.campaignId}<span className="cell-sub">{r.campaignId}</span></td>
                    <td data-label="Item">{item}</td>
                    <td data-label="Type">
                      <span className="row" style={{ gap: 6, display: 'inline-flex', flexWrap: 'nowrap', whiteSpace: 'nowrap' }}>
                        <Badge tone={tone} size="micro">{label}</Badge>
                        {r.held && <HeldChip size="micro">held</HeldChip>}
                        {r.kind === 'donation' && <span className="faint sec">{METHOD[r.method] || r.method}</span>}
                      </span>
                    </td>
                    <td data-label="Amount" className="num"><Money value={r.amount_myr} /></td>
                    <td data-label="Clinic">{r.clinicId ? clinic : <span className="faint">{clinic}</span>}</td>
                    <td data-label="Receipt">
                      <span className="row" style={{ gap: 6, display: 'inline-flex' }}>
                        <Hash value={r.receiptHash} />
                        {r.kind === 'payout' && <Link to={`/payouts/${r.id}`} className="sec">receipt</Link>}
                      </span>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
      <p className="sec faint mt-16">
        {isRemote
          ? 'Card receipts are the SHA-256 of the Stripe payment intent, so anyone can verify an entry without revealing who paid; simulated entries carry a placeholder hash. Entries marked "held" wait in escrow until the clinic is verified; payouts link to their receipt.'
          : 'Receipt hashes are placeholders generated locally; against the API they are the SHA-256 of the payment provider\'s receipt so anyone can verify an entry without revealing who paid. Entries marked "held" wait in escrow until the clinic is verified.'}
      </p>
    </>
  )
}
