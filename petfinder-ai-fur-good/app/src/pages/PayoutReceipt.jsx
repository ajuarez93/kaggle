import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import api from '../api/index.js'
import { useT } from '../i18n/index.js'
import PayoutSheet from '../components/PayoutSheet.jsx'
import Notice from '../components/Notice.jsx'
import Button from '../components/ui/Button.jsx'
import Skeleton from '../components/ui/Skeleton.jsx'
import NotFound from './NotFound.jsx'

/** Public payout receipt (GET /payouts/{id}): no identities, just the lines and the hash. */
export default function PayoutReceipt() {
  const { t } = useT()
  const { id } = useParams()
  const [payout, setPayout] = useState(undefined)
  const [clinics, setClinics] = useState([])
  const [campaign, setCampaign] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    let alive = true
    api.getPayout(id)
      .then(async (p) => {
        if (!alive) return
        setPayout(p)
        if (p) {
          const [k, c] = await Promise.all([api.listClinics(), api.getCampaign(p.campaignId)])
          if (!alive) return
          setClinics(k)
          setCampaign(c)
        }
      })
      .catch((e) => alive && setError(e.message))
    return () => { alive = false }
  }, [id])
  if (error) return <Notice kind="bad">{t('payoutPage.loadError', { error })}</Notice>
  if (payout === undefined) return <div className="gate" aria-busy="true"><Skeleton count={5} width={['40%', '100%', '100%', '80%', '60%']} /></div>
  if (payout === null) return <NotFound />
  return (
    <div className="gate">
      <span className="eyebrow">{t('payoutPage.eyebrow')}</span>
      <h1 style={{ fontSize: '2rem' }}>{t('payoutPage.title')}</h1>
      <div className="card pad">
        <PayoutSheet payout={payout} clinicName={clinics.find((k) => k.id === payout.clinicId)?.name} appealName={campaign?.name} />
        <div className="row mt-16">
          <Button variant="secondary" size="sm" to={`/ledger?q=${encodeURIComponent(payout.id)}`}>{t('common.viewLedger')}</Button>
        </div>
      </div>
    </div>
  )
}
