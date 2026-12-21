import { Link } from 'react-router-dom'
import { Check } from 'lucide-react'
import { dateTime } from '../lib/format.js'
import Money from './ui/Money.jsx'
import Hash from './ui/Hash.jsx'
import { SimulatedChip } from './ui/Badge.jsx'

/** Payout receipt: amount, appeal, lines, date, hash. Shared by the clinic panel and /payouts/:id. */
export default function PayoutSheet({ payout, clinicName, appealName, big = true }) {
  return (
    <div aria-live="polite">
      {big && (
        <div className="receipt-big">
          <span className="check"><Check size={28} aria-hidden="true" /></span>
          <Money value={payout.amount_myr} size="lg" />
          <p className="muted mb-0">paid out to {clinicName || payout.clinicId} <SimulatedChip size="micro">simulated</SimulatedChip></p>
        </div>
      )}
      <div className="receipt-lines">
        <div className="summary-line"><span>Appeal</span><Link to={`/appeal/${payout.campaignId}`}>{appealName || payout.campaignId}</Link></div>
        {payout.lines.map((l) => <div key={l.itemId} className="summary-line"><span>{l.name}</span><Money value={l.amount_myr} /></div>)}
        <div className="summary-line total"><span>Total</span><Money value={payout.amount_myr} /></div>
        <div className="summary-line"><span>Date</span><span className="mono">{dateTime(payout.date)}</span></div>
        <div className="summary-line"><span>Payout id</span><span className="mono">{payout.id}</span></div>
        <div className="summary-line"><span>Receipt hash</span><Hash value={payout.receiptHash} /></div>
      </div>
    </div>
  )
}
