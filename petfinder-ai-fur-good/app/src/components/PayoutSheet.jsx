import { Link } from 'react-router-dom'
import { Check } from 'lucide-react'
import { useT } from '../i18n/index.js'
import Money from './ui/Money.jsx'
import Hash from './ui/Hash.jsx'
import { SimulatedChip } from './ui/Badge.jsx'

/** Payout receipt: amount, appeal, lines, date, hash. Shared by the clinic panel and /payouts/:id. */
export default function PayoutSheet({ payout, clinicName, appealName, big = true }) {
  const { t, dateTime } = useT()
  return (
    <div aria-live="polite">
      {big && (
        <div className="receipt-big">
          <span className="check"><Check size={28} aria-hidden="true" /></span>
          <Money value={payout.amount_myr} size="lg" />
          <p className="muted mb-0">{t('sheet.paidTo', { clinic: clinicName || payout.clinicId })} <SimulatedChip size="micro">{t('chip.simulatedLower')}</SimulatedChip></p>
        </div>
      )}
      <div className="receipt-lines">
        <div className="summary-line"><span>{t('common.appeal')}</span><Link to={`/appeal/${payout.campaignId}`}>{appealName || payout.campaignId}</Link></div>
        {payout.lines.map((l) => <div key={l.itemId} className="summary-line"><span>{l.name}</span><Money value={l.amount_myr} /></div>)}
        <div className="summary-line total"><span>{t('common.total')}</span><Money value={payout.amount_myr} /></div>
        <div className="summary-line"><span>{t('common.date')}</span><span className="mono">{dateTime(payout.date)}</span></div>
        <div className="summary-line"><span>{t('sheet.id')}</span><span className="mono">{payout.id}</span></div>
        <div className="summary-line"><span>{t('common.receiptHash')}</span><Hash value={payout.receiptHash} /></div>
      </div>
    </div>
  )
}
