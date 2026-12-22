import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { RotateCcw, LogIn, ShieldCheck } from 'lucide-react'
import api, { isRemote } from '../api/index.js'
import { isAuthError, errorCode } from '../api/remote.js'
import { isSignedIn, signIn } from '../lib/auth.js'
import { trustFor } from '../lib/trustEval.js'
import { useT } from '../i18n/index.js'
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
  const { t, dateShort } = useT()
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
  // `t` is a dependency so the rule reasons follow the language switch (server details stay as sent).
  const alerts = useMemo(() => {
    const order = { blocked: 0, review: 1, verified: 2 }
    return (rows || [])
      .map((c) => ({ c, ev: trustFor(c, clinics, t) }))
      .filter((r) => r.ev.result.status !== 'verified')
      .sort((a, b) => order[a.ev.result.status] - order[b.ev.result.status] || String(b.c.createdAt).localeCompare(String(a.c.createdAt)))
  }, [rows, clinics, t])
  const reset = async () => {
    setResetting(true)
    try {
      await api.resetDemo()
      await load()
      toast?.(t('admin.resetToast'), 'ok')
    } catch (e) {
      setError(isAuthError(e) ? t('admin.resetNeedsAdmin') : e.message)
    }
    setResetting(false)
  }

  if (!signedIn) {
    return (
      <>
        <span className="eyebrow">{t('admin.eyebrow')}</span>
        <h1>{t('admin.title')}</h1>
        <div className="card pad gate">
          <p className="muted" style={{ marginTop: 0 }}>{t('admin.gateBefore')} <span className="mono">admin</span>{t('admin.gateAfter')}</p>
          <Button icon={<LogIn size={16} aria-hidden="true" />} onClick={() => signIn('/admin')}>{t('common.signIn')}</Button>
        </div>
      </>
    )
  }

  return (
    <>
      <div className="page-head">
        <div>
          <span className="eyebrow">{t('admin.eyebrow')}</span>
          <h1>{t('admin.title')}</h1>
          <p className="lede">{t('admin.lede')}</p>
        </div>
        <Button variant="secondary" size="sm" icon={<RotateCcw size={16} aria-hidden="true" />} onClick={reset} loading={resetting}>{t('admin.reset')}</Button>
      </div>
      {forbidden && <Notice kind="warn" style={{ marginBottom: 16 }}>{t('admin.forbiddenBefore')} <span className="mono">admin</span> {t('admin.forbiddenAfter')}</Notice>}
      {error && <Notice kind="bad" style={{ marginBottom: 16 }}>{error}</Notice>}
      {!isRemote && <Notice kind="info" style={{ marginBottom: 16 }}>{t('admin.demoNote')}</Notice>}
      <div className="card pad">
        {!rows && <Skeleton count={4} height={48} />}
        {rows && alerts.length === 0 && !forbidden && <EmptyState icon={<ShieldCheck size={22} aria-hidden="true" />}>{t('admin.empty')}<br /></EmptyState>}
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
                  {ev.result.reasons.length ? ev.result.reasons.map((r, i) => <li key={i}>{r}</li>) : <li>{t('admin.noDetail')}</li>}
                </ul>
              </div>
              <div className="sec muted" style={{ textAlign: 'right', display: 'grid', gap: 4, justifyItems: 'end' }}>
                <span><Money value={raised} /> <span className="faint">{t('common.of')}</span> <Money value={goal} /></span>
                {ev.result.payout_blocked ? <HeldChip size="micro">{t('admin.payoutHeld')}</HeldChip> : <span className="faint">{t('admin.payoutAllowed')}</span>}
                {c.demoVariant && <span className="mono faint" style={{ fontSize: '0.75rem' }}>{t('admin.fixture', { v: c.demoVariant })}</span>}
              </div>
            </div>
          )
        })}
      </div>
    </>
  )
}
