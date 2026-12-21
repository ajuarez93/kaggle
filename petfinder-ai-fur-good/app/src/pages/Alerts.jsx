import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { RotateCcw, LogIn, ShieldCheck } from 'lucide-react'
import api, { isRemote } from '../api/index.js'
import { isAuthError, errorCode } from '../api/remote.js'
import { isSignedIn, signIn } from '../lib/auth.js'
import { trustFor } from '../lib/trustEval.js'
import { dateShort } from '../lib/format.js'
import Notice from '../components/Notice.jsx'
import { TrustChip, HeldChip } from '../components/ui/Badge.jsx'
import Button from '../components/ui/Button.jsx'
import Skeleton from '../components/ui/Skeleton.jsx'
import EmptyState from '../components/ui/EmptyState.jsx'
import Money from '../components/ui/Money.jsx'
import { useToast } from '../components/ui/toastContext.js'

const sum = (arr, f) => arr.reduce((s, x) => s + (Number(f(x)) || 0), 0)

/** Admin alerts: review + blocked appeals with the rule that fired (GET /admin/alerts in remote mode). */
export default function Alerts() {
  const toast = useToast()
  const signedIn = !isRemote || isSignedIn()
  const [rows, setRows] = useState(null)
  const [clinics, setClinics] = useState([])
  const [error, setError] = useState('')
  const [forbidden, setForbidden] = useState(false)
  const [resetting, setResetting] = useState(false)
  const load = async () => {
    setError('')
    try {
      const [a, k] = await Promise.all([api.adminAlerts(), api.listClinics()])
      setClinics(k)
      setRows(a)
    } catch (e) {
      if (isAuthError(e) && errorCode(e) === 'forbidden') setForbidden(true)
      else setError(e.message)
      setRows([])
    }
  }
  useEffect(() => {
    if (signedIn) load()
  }, [signedIn])
  const alerts = useMemo(() => {
    const order = { blocked: 0, review: 1, verified: 2 }
    return (rows || [])
      .map((c) => ({ c, ev: trustFor(c, clinics) }))
      .filter((r) => r.ev.result.status !== 'verified')
      .sort((a, b) => order[a.ev.result.status] - order[b.ev.result.status] || String(b.c.createdAt).localeCompare(String(a.c.createdAt)))
  }, [rows, clinics])
  const reset = async () => {
    setResetting(true)
    try {
      await api.resetDemo()
      await load()
      toast?.('Demo data reset', 'ok')
    } catch (e) {
      setError(isAuthError(e) ? 'Resetting the demo data needs an admin sign-in.' : e.message)
    }
    setResetting(false)
  }

  if (!signedIn) {
    return (
      <>
        <span className="eyebrow">Admin</span>
        <h1>Alerts</h1>
        <div className="card pad gate">
          <p className="muted" style={{ marginTop: 0 }}>The alerts list and the demo reset need an admin sign-in (Cognito group <span className="mono">admin</span>). Sign-in uses Amazon Cognito: email and password on the hosted page, then you come back here.</p>
          <Button icon={<LogIn size={16} aria-hidden="true" />} onClick={() => signIn('/admin')}>Sign in</Button>
        </div>
      </>
    )
  }

  return (
    <>
      <div className="page-head">
        <div>
          <span className="eyebrow">Admin</span>
          <h1>Alerts</h1>
          <p className="lede">Appeals a rule blocked or sent to review, with the rule outputs in the words donors see.</p>
        </div>
        <Button variant="secondary" size="sm" icon={<RotateCcw size={16} aria-hidden="true" />} onClick={reset} loading={resetting}>Reset demo data</Button>
      </div>
      {forbidden && <Notice kind="warn" style={{ marginBottom: 16 }}>Your account is not in the <span className="mono">admin</span> group; the API refused the alerts list.</Notice>}
      {error && <Notice kind="bad" style={{ marginBottom: 16 }}>{error}</Notice>}
      {!isRemote && <Notice kind="info" style={{ marginBottom: 16 }}>Demo admin view, no login. Reset restores the 12 fixtures and clears appeals, payouts and the clinic link made in this browser.</Notice>}
      <div className="card pad">
        {!rows && <Skeleton count={4} height={48} />}
        {rows && alerts.length === 0 && !forbidden && <EmptyState icon={<ShieldCheck size={22} aria-hidden="true" />}>No appeal is blocked or under review.<br /></EmptyState>}
        {alerts.map(({ c, ev }) => {
          const goal = c.goal_myr ?? sum(c.items || [], (i) => i.amount_myr)
          const raised = c.raised_myr ?? sum(c.items || [], (i) => i.raised_myr)
          return (
            <div key={c.id} className="alert-row">
              <div>
                <div className="row" style={{ gap: 8 }}>
                  <TrustChip status={ev.result.status} />
                  <Link to={`/appeal/${c.id}`} style={{ fontWeight: 500 }}>{c.name}</Link>
                  <span className="mono faint">{c.id}</span>
                  <span className="sec faint">{c.rescuerAlias} · {dateShort(c.createdAt)}</span>
                </div>
                <ul>
                  {ev.result.reasons.length ? ev.result.reasons.map((r, i) => <li key={i}>{r}</li>) : <li>No rule detail was returned.</li>}
                </ul>
              </div>
              <div className="sec muted" style={{ textAlign: 'right', display: 'grid', gap: 4, justifyItems: 'end' }}>
                <span><Money value={raised} /> <span className="faint">of</span> <Money value={goal} /></span>
                {ev.result.payout_blocked ? <HeldChip size="micro">payout held</HeldChip> : <span className="faint">payout allowed</span>}
                {c.demoVariant && <span className="mono faint" style={{ fontSize: '0.75rem' }}>fixture: {c.demoVariant}</span>}
              </div>
            </div>
          )
        })}
      </div>
    </>
  )
}
