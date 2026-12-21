import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { RotateCcw, LogIn } from 'lucide-react'
import api, { isRemote } from '../api/index.js'
import { isAuthError } from '../api/remote.js'
import { isSignedIn, signIn } from '../lib/auth.js'
import { trustFor } from '../lib/trustEval.js'
import { dateShort } from '../lib/format.js'
import TrustChip from '../components/TrustChip.jsx'
import Notice from '../components/Notice.jsx'

export default function Alerts() {
  const [campaigns, setCampaigns] = useState(null)
  const [clinics, setClinics] = useState([])
  const [error, setError] = useState('')
  const load = () => Promise.all([api.listCampaigns(), api.listClinics()]).then(([c, k]) => { setClinics(k); setCampaigns(c) })
  useEffect(() => { load() }, [])
  const alerts = useMemo(() => (campaigns || []).map((c) => ({ c, ev: trustFor(c, clinics) })).filter((r) => r.ev.result.status !== 'verified' || r.ev.result.limits), [campaigns, clinics])
  const reset = async () => {
    setError('')
    try {
      await api.resetDemo()
      await load()
    } catch (e) {
      setError(isAuthError(e) ? 'Resetting the demo data needs an admin sign-in.' : e.message)
    }
  }
  const order = { blocked: 0, review: 1, verified: 2 }
  alerts.sort((a, b) => order[a.ev.result.status] - order[b.ev.result.status])

  return (
    <>
      <div className="eyebrow">Admin</div>
      <h1>Alerts</h1>
      <p className="muted" style={{ maxWidth: '60ch' }}>Appeals that a rule blocked, sent to review, or limited. Reasons are the rule outputs, in the words donors see. In S4 this list is behind a Cognito login and feeds the moderation queue.</p>
      {isRemote
        ? <Notice kind="info" style={{ marginBottom: 16 }}>The list is public (blocked appeals are never listed by the API). “Reset demo data” reseeds the 12 demo appeals on the server and needs an admin sign-in.</Notice>
        : <Notice kind="info" style={{ marginBottom: 16 }}>Demo admin view, no login. The “Reset demo data” button restores the fixtures and clears appeals you created in this browser.</Notice>}
      {error && <Notice kind="warn" style={{ marginBottom: 16 }}>{error}</Notice>}
      <div className="card pad">
        {!campaigns && <p className="muted">Loading…</p>}
        {campaigns && alerts.length === 0 && <p className="muted">No alerts.</p>}
        {alerts.map(({ c, ev }) => (
          <div key={c.id} className="alert-row">
            <div>
              <div className="row" style={{ gap: 8 }}>
                <TrustChip status={ev.result.status} />
                <Link to={`/appeal/${c.id}`}><b>{c.name}</b></Link>
                <span className="muted mono">{c.id}</span>
                <span className="muted" style={{ fontSize: '0.85rem' }}>· {c.rescuerAlias} · {dateShort(c.createdAt)}</span>
              </div>
              <ul>
                {ev.result.reasons.map((r, i) => <li key={i}>{r}</li>)}
              </ul>
            </div>
            <div style={{ fontSize: '0.85rem', color: 'var(--ink-2)', textAlign: 'right' }}>
              {ev.result.payout_blocked ? 'Payout held' : 'Payout allowed'}
              {c.demoVariant && <div className="muted mono" style={{ fontSize: '0.75rem' }}>fixture: {c.demoVariant}</div>}
            </div>
          </div>
        ))}
      </div>
      <div style={{ marginTop: 16 }} className="row">
        {isRemote && !isSignedIn() ? (
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => signIn('/admin')}>
            <LogIn size={16} aria-hidden="true" /> Sign in
          </button>
        ) : (
          <button type="button" className="btn btn-secondary btn-sm" onClick={reset}>
            <RotateCcw size={16} aria-hidden="true" /> Reset demo data
          </button>
        )}
      </div>
    </>
  )
}
