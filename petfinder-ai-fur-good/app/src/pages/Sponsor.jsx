import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { HandCoins } from 'lucide-react'
import api from '../api/index.js'
import Notice from '../components/Notice.jsx'
import { SimulatedChip } from '../components/ui/Badge.jsx'
import Money from '../components/ui/Money.jsx'
import Progress from '../components/ui/Progress.jsx'
import Skeleton from '../components/ui/Skeleton.jsx'
import EmptyState from '../components/ui/EmptyState.jsx'
import Button from '../components/ui/Button.jsx'

/** Public sponsor page: who the fictional sponsor is, the rule, totals, per-appeal progress against the cap. */
export default function Sponsor() {
  const [s, setS] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    let alive = true
    api.getSponsor().then((x) => alive && setS(x)).catch((e) => alive && setError(e.message))
    return () => { alive = false }
  }, [])
  if (error) return <Notice kind="bad">The sponsor could not be loaded: {error}</Notice>
  if (!s) return <div aria-busy="true"><Skeleton width="30%" height={12} /><Skeleton width="50%" height={40} style={{ marginTop: 10, marginBottom: 24 }} /><Skeleton count={4} height={60} /></div>
  const pct = Math.round(100 * (s.matchRate || 0))
  const matches = (s.matches || []).slice().sort((a, b) => b.matched_myr - a.matched_myr)
  return (
    <>
      <div className="page-head">
        <div>
          <span className="eyebrow">Sponsor match</span>
          <h1>{s.name}</h1>
          <p className="lede">A fictional pet-supplies retailer created for this demo. Its match is a rule in the code, not a payment: no money changes hands.</p>
        </div>
        <SimulatedChip size="lg">Fictional sponsor, simulated</SimulatedChip>
      </div>

      <section className="card pad mb-24" aria-labelledby="rule-h">
        <h2 id="rule-h" style={{ fontSize: '1.5rem' }}>The rule</h2>
        <p className="mb-0">{s.name} matches {pct}% of every donation to an appeal whose trust status is verified, up to <Money value={s.capPerCampaignMyr} /> per appeal and never past an item's goal.</p>
      </section>

      <div className="kpis mb-24">
        <div className="kpi"><span className="label">Matched so far</span><Money value={s.matchedTotal_myr || 0} size="lg" /></div>
        <div className="kpi"><span className="label">Appeals matched</span><span className="money lg">{s.appealsMatched || 0}</span></div>
        <div className="kpi"><span className="label">Cap per appeal</span><Money value={s.capPerCampaignMyr} size="lg" /></div>
      </div>

      <section aria-labelledby="matches-h">
        <h2 id="matches-h" style={{ fontSize: '1.5rem' }}>Matched appeals</h2>
        {matches.length === 0 ? (
          <div className="card"><EmptyState icon={<HandCoins size={22} aria-hidden="true" />}>No donation to a verified appeal has been matched yet.<br /></EmptyState></div>
        ) : (
          <div className="card table-wrap" style={{ padding: 0 }}>
            <table className="tbl stacked">
              <thead>
                <tr><th>Appeal</th><th>Progress to cap</th><th className="num">Matched</th><th className="num">Cap</th></tr>
              </thead>
              <tbody>
                {matches.map((m) => (
                  <tr key={m.campaignId}>
                    <td data-label="Appeal"><Link to={`/appeal/${m.campaignId}`}>{m.name}</Link><span className="cell-sub">{m.campaignId}</span></td>
                    <td data-label="Progress" style={{ minWidth: 160 }}><div style={{ width: '100%' }}><Progress raised={m.matched_myr} goal={m.cap_myr} label={`${m.name} match`} showLine={false} /></div></td>
                    <td data-label="Matched" className="num"><Money value={m.matched_myr} /></td>
                    <td data-label="Cap" className="num"><Money value={m.cap_myr} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div className="row mt-16">
          <Button variant="secondary" size="sm" to="/ledger?q=sponsor">Sponsor entries on the ledger</Button>
        </div>
      </section>
    </>
  )
}
