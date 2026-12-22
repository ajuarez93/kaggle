import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { HandCoins } from 'lucide-react'
import api from '../api/index.js'
import { useT } from '../i18n/index.js'
import Notice from '../components/Notice.jsx'
import { SimulatedChip } from '../components/ui/Badge.jsx'
import Money from '../components/ui/Money.jsx'
import Progress from '../components/ui/Progress.jsx'
import Skeleton from '../components/ui/Skeleton.jsx'
import EmptyState from '../components/ui/EmptyState.jsx'
import Button from '../components/ui/Button.jsx'

/** Public sponsor page: who the fictional sponsor is, the rule, totals, per-appeal progress against the cap. */
export default function Sponsor() {
  const { t } = useT()
  const [s, setS] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    let alive = true
    api.getSponsor().then((x) => alive && setS(x)).catch((e) => alive && setError(e.message))
    return () => { alive = false }
  }, [])
  if (error) return <Notice kind="bad">{t('sponsor.loadError', { error })}</Notice>
  if (!s) return <div aria-busy="true"><Skeleton width="30%" height={12} /><Skeleton width="50%" height={40} style={{ marginTop: 10, marginBottom: 24 }} /><Skeleton count={4} height={60} /></div>
  const pct = Math.round(100 * (s.matchRate || 0))
  const matches = (s.matches || []).slice().sort((a, b) => b.matched_myr - a.matched_myr)
  return (
    <>
      <div className="page-head">
        <div>
          <span className="eyebrow">{t('sponsor.eyebrow')}</span>
          <h1>{s.name}</h1>
          <p className="lede">{t('sponsor.lede')}</p>
        </div>
        <SimulatedChip size="lg">{t('sponsor.chip')}</SimulatedChip>
      </div>

      <section className="card pad mb-24" aria-labelledby="rule-h">
        <h2 id="rule-h" style={{ fontSize: '1.5rem' }}>{t('sponsor.rule')}</h2>
        <p className="mb-0">{t('sponsor.ruleBefore', { name: s.name, pct })} <Money value={s.capPerCampaignMyr} /> {t('sponsor.ruleAfter')}</p>
      </section>

      <div className="kpis mb-24">
        <div className="kpi"><span className="label">{t('sponsor.matchedSoFar')}</span><Money value={s.matchedTotal_myr || 0} size="lg" /></div>
        <div className="kpi"><span className="label">{t('sponsor.appealsMatched')}</span><span className="money lg">{s.appealsMatched || 0}</span></div>
        <div className="kpi"><span className="label">{t('sponsor.cap')}</span><Money value={s.capPerCampaignMyr} size="lg" /></div>
      </div>

      <section aria-labelledby="matches-h">
        <h2 id="matches-h" style={{ fontSize: '1.5rem' }}>{t('sponsor.matched')}</h2>
        {matches.length === 0 ? (
          <div className="card"><EmptyState icon={<HandCoins size={22} aria-hidden="true" />}>{t('sponsor.empty')}<br /></EmptyState></div>
        ) : (
          <div className="card table-wrap" style={{ padding: 0 }}>
            <table className="tbl stacked">
              <thead>
                <tr><th>{t('common.appeal')}</th><th>{t('sponsor.th.progress')}</th><th className="num">{t('sponsor.th.matched')}</th><th className="num">{t('sponsor.th.cap')}</th></tr>
              </thead>
              <tbody>
                {matches.map((m) => (
                  <tr key={m.campaignId}>
                    <td data-label={t('common.appeal')}><Link to={`/appeal/${m.campaignId}`}>{m.name}</Link><span className="cell-sub">{m.campaignId}</span></td>
                    <td data-label={t('sponsor.th.progress')} style={{ minWidth: 160 }}><div style={{ width: '100%' }}><Progress raised={m.matched_myr} goal={m.cap_myr} label={t('sponsor.matchLabel', { name: m.name })} showLine={false} /></div></td>
                    <td data-label={t('sponsor.th.matched')} className="num"><Money value={m.matched_myr} /></td>
                    <td data-label={t('sponsor.th.cap')} className="num"><Money value={m.cap_myr} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div className="row mt-16">
          <Button variant="secondary" size="sm" to="/ledger?q=sponsor">{t('sponsor.ledger')}</Button>
        </div>
      </section>
    </>
  )
}
