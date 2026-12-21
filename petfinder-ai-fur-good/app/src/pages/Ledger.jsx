import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Lock } from 'lucide-react'
import api, { isRemote } from '../api/index.js'
import { rm, dateTime, sumBy } from '../lib/format.js'
import SimulatedTag from '../components/SimulatedTag.jsx'
import Notice from '../components/Notice.jsx'

const KIND = { donation: 'Donation', sponsor_match: 'Sponsor match', tip: 'Tip to PetFinder.my' }

export default function Ledger() {
  const [rows, setRows] = useState(null)
  const [campaigns, setCampaigns] = useState([])
  const [clinics, setClinics] = useState([])
  useEffect(() => {
    let alive = true
    Promise.all([api.getLedger(), api.listCampaigns(), api.listClinics()]).then(([l, c, k]) => {
      if (!alive) return
      setRows(l)
      setCampaigns(c)
      setClinics(k)
    })
    return () => { alive = false }
  }, [])
  const byC = useMemo(() => Object.fromEntries(campaigns.map((c) => [c.id, c])), [campaigns])
  const byK = useMemo(() => Object.fromEntries(clinics.map((k) => [k.id, k])), [clinics])
  const total = rows ? sumBy(rows.filter((r) => r.kind !== 'tip'), (r) => r.amount_myr) : 0

  return (
    <>
      <div className="eyebrow">Public ledger</div>
      <h1>Every ringgit, item by item</h1>
      <p className="lede muted" style={{ maxWidth: '62ch' }}>
        Each entry is a payment earmarked to one cost item of one appeal and assigned to its clinic. {rows ? `${rows.length} entries, ${rm(total)} to clinics.` : ''}
      </p>
      <Notice kind="info" style={{ marginBottom: 16 }}>
        <b>Redacted under the Personal Data Protection Act 2010.</b> The ledger never shows donor or rescuer names, emails or documents; rescuers appear by alias. {isRemote ? <SimulatedTag>Non-card payments simulated</SimulatedTag> : <SimulatedTag>All payments simulated</SimulatedTag>}
      </Notice>
      <div className="card table-wrap">
        <table>
          <thead>
            <tr>
              <th>Date</th>
              <th>Appeal</th>
              <th>Item</th>
              <th>Type</th>
              <th className="num">Amount</th>
              <th>Clinic</th>
              <th>Receipt hash</th>
            </tr>
          </thead>
          <tbody>
            {!rows && <tr><td colSpan={7} className="muted">Loading…</td></tr>}
            {rows?.map((r) => {
              const c = byC[r.campaignId]
              const item = c?.items.find((i) => i.id === r.itemId)
              return (
                <tr key={r.id}>
                  <td style={{ whiteSpace: 'nowrap' }}>{dateTime(r.date)}</td>
                  <td>{c ? <Link to={`/appeal/${c.id}`}>{c.name}</Link> : r.campaignId} <span className="muted mono">{r.campaignId}</span></td>
                  <td>{item ? item.name : r.kind === 'tip' ? 'Platform tip' : '—'}</td>
                  <td>{KIND[r.kind] || r.kind} <span className="muted" style={{ fontSize: '0.8rem' }}>· {r.method}</span>{r.held && <> <span className="tag">held (clinic pending verification)</span></>}</td>
                  <td className="num">{rm(r.amount_myr)}</td>
                  <td>{r.clinicId ? (byK[r.clinicId]?.name || r.clinicId) : <span className="muted">PetFinder.my</span>}</td>
                  <td className="mono" title={r.simulated === false ? 'SHA-256 of the Stripe payment intent' : 'Hash of the simulated receipt; the real one is issued by the payment provider in S4'}><Lock size={12} aria-hidden="true" style={{ verticalAlign: '-1px' }} /> {r.receiptHash}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <p className="ledger-note" style={{ marginTop: 12 }}>
        {isRemote
          ? 'Card receipts are the SHA-256 of the Stripe payment intent, so anyone can verify an entry without revealing who paid; simulated entries carry a placeholder hash. Entries marked "held" wait in escrow until the clinic is verified.'
          : 'Receipt hashes are placeholders generated locally; in S4 they are the SHA-256 of the payment provider\'s receipt so anyone can verify an entry without revealing who paid.'}
      </p>
    </>
  )
}
