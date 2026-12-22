import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { LogIn, LogOut, Building2, FlaskConical, Banknote, Inbox } from 'lucide-react'
import api, { isRemote, isDemo, DEMO_CLINIC } from '../api/index.js'
import { isAuthError, errorCode } from '../api/remote.js'
import { isSignedIn, signIn, signOut } from '../lib/auth.js'
import { trustFor } from '../lib/trustEval.js'
import { coverSrc } from '../lib/format.js'
import { useT } from '../i18n/index.js'
import Notice from '../components/Notice.jsx'
import PayoutSheet from '../components/PayoutSheet.jsx'
import Button from '../components/ui/Button.jsx'
import { TrustChip, HeldChip, ClinicChip } from '../components/ui/Badge.jsx'
import Field from '../components/ui/Field.jsx'
import Money from '../components/ui/Money.jsx'
import Hash from '../components/ui/Hash.jsx'
import Dialog from '../components/ui/Dialog.jsx'
import Skeleton from '../components/ui/Skeleton.jsx'
import EmptyState from '../components/ui/EmptyState.jsx'
import { useToast } from '../components/ui/toastContext.js'

const PAYOUT_ERRORS = { clinic_unverified: 'clinic.err.unverified', campaign_blocked: 'clinic.err.blocked', nothing_to_pay_out: 'clinic.err.nothing' }
const CLAIM_ERRORS = { registration_unknown: 'clinic.err.regUnknown', clinic_already_claimed: 'clinic.err.claimed', already_linked: 'clinic.err.alreadyLinked' }

/** Clinic panel (/clinic): claim, verify, appeals with payouts, payout history. */
export default function Clinic() {
  const { t, money, dateTime } = useT()
  const toast = useToast()
  const signedIn = !isRemote || isSignedIn()
  const [me, setMe] = useState(undefined) // undefined loading | null not linked | {clinic, appeals, payouts, registryHint}
  const [clinics, setClinics] = useState([])
  const [error, setError] = useState('')
  const [forbidden, setForbidden] = useState(false)
  const [claimOpen, setClaimOpen] = useState(false)
  const [payoutFor, setPayoutFor] = useState(null) // appeal row awaiting confirmation
  const [paying, setPaying] = useState(false)
  const [sheet, setSheet] = useState(null) // last payout receipt

  const load = async () => {
    setError('')
    try {
      const [m, k] = await Promise.all([api.clinicMe(), api.listClinics()])
      setClinics(k)
      setMe(m)
    } catch (e) {
      if (isAuthError(e) && errorCode(e) === 'forbidden') setForbidden(true)
      else setError(e.message)
      setMe(null)
    }
  }
  useEffect(() => {
    if (signedIn) load()
  }, [signedIn])

  const rows = useMemo(() => (me?.appeals || []).map((a) => ({ a, status: a.trust ? trustFor(a, clinics).result.status : trustFor({ ...a, clinicId: me.clinic.id }, clinics).result.status })), [me, clinics])

  const doPayout = async () => {
    if (!payoutFor) return
    setPaying(true)
    try {
      const p = await api.clinicPayout({ campaignId: payoutFor.a.id, blocked: payoutFor.status === 'blocked' })
      setSheet({ payout: p, appealName: payoutFor.a.name })
      setPayoutFor(null)
      toast?.(t('clinic.paidToast', { amount: money(p.amount_myr) }), 'ok')
      await load()
    } catch (e) {
      const key = PAYOUT_ERRORS[errorCode(e)]
      setError(key ? t(key) : e.message)
      setPayoutFor(null)
    }
    setPaying(false)
  }

  if (!signedIn) {
    return (
      <>
        <span className="eyebrow">{t('clinic.eyebrow')}</span>
        <h1>{t('clinic.gateTitle')}</h1>
        <div className="card pad gate">
          <p className="muted" style={{ marginTop: 0 }}>{t('clinic.gateBody')}</p>
          <Button icon={<LogIn size={16} aria-hidden="true" />} onClick={() => signIn('/clinic')}>{t('common.signIn')}</Button>
        </div>
      </>
    )
  }

  if (me === undefined) {
    return (
      <div aria-busy="true" aria-label={t('clinic.loading')}>
        <Skeleton width="30%" height={12} />
        <Skeleton width="50%" height={40} style={{ marginTop: 10, marginBottom: 24 }} />
        <Skeleton count={5} height={44} />
      </div>
    )
  }

  const clinic = me?.clinic
  return (
    <>
      <div className="page-head">
        <div>
          <span className="eyebrow">{t('clinic.eyebrow')}</span>
          {clinic ? (
            <>
              <h1>{clinic.name}</h1>
              <div className="meta-line">
                <span>{t('clinic.registration')} <span className="mono">{clinic.registration}</span></span>
                <ClinicChip verified={clinic.verified} />
                <span className="faint">{t('clinic.meta', { city: clinic.city, state: clinic.state })}</span>
              </div>
            </>
          ) : (
            <>
              <h1>{t('clinic.linkTitle')}</h1>
              <p className="lede">{t('clinic.linkLede')}</p>
            </>
          )}
        </div>
        <div className="row">
          {clinic && isDemo && <Button variant="ghost" size="sm" onClick={() => setClaimOpen((o) => !o)}>{t('clinic.linkAnother')}</Button>}
          {isRemote && <Button variant="secondary" size="sm" icon={<LogOut size={14} aria-hidden="true" />} onClick={() => signOut()}>{t('common.signOut')}</Button>}
        </div>
      </div>

      {forbidden && <Notice kind="warn" style={{ marginBottom: 16 }}>{t('clinic.forbiddenBefore')} <span className="mono">clinic</span> {t('clinic.forbiddenAfter')}</Notice>}
      {error && <Notice kind="bad" style={{ marginBottom: 16 }}>{error}</Notice>}

      {(!clinic || claimOpen) && !forbidden && <ClaimCard onClaimed={() => { setClaimOpen(false); load() }} />}

      {clinic && !clinic.verified && <VerifyCard clinic={clinic} hint={me.registryHint} onVerified={load} />}

      {clinic && sheet && (
        <section className="card pad mb-24" aria-labelledby="sheet-h">
          <div className="card-h"><h2 id="sheet-h" style={{ fontSize: '1.5rem' }}>{t('clinic.payoutRecorded')}</h2><Button variant="ghost" size="sm" onClick={() => setSheet(null)}>{t('clinic.close')}</Button></div>
          <PayoutSheet payout={sheet.payout} clinicName={clinic.name} appealName={sheet.appealName} />
          <div className="row mt-16"><Button variant="secondary" size="sm" to={`/payouts/${sheet.payout.id}`}>{t('clinic.publicReceipt')}</Button><Button variant="ghost" size="sm" to={`/ledger?q=${encodeURIComponent(sheet.payout.id)}`}>{t('common.viewLedger')}</Button></div>
        </section>
      )}

      {clinic && (
        <section aria-labelledby="appeals-h" className="mb-24">
          <h2 id="appeals-h" style={{ fontSize: '1.5rem' }}>{t('clinic.assigned')}</h2>
          {rows.length === 0 ? (
            <div className="card"><EmptyState icon={<Inbox size={22} aria-hidden="true" />}>{t('clinic.noAppeals')}<br /></EmptyState></div>
          ) : (
            <div className="card table-wrap" style={{ padding: 0 }}>
              <table className="tbl stacked">
                <thead>
                  <tr><th>{t('common.appeal')}</th><th>{t('common.items')}</th><th className="num">{t('clinic.th.raised')}</th><th className="num">{t('clinic.th.paidOut')}</th><th className="num">{t('clinic.th.held')}</th><th className="num">{t('clinic.th.available')}</th><th><span className="sr-only">{t('clinic.th.action')}</span></th></tr>
                </thead>
                <tbody>
                  {rows.map(({ a, status }) => {
                    const items = a.items || []
                    const fundedItems = items.filter((i) => i.raised_myr >= i.amount_myr).length
                    const canPay = clinic.verified && status !== 'blocked' && a.available_myr > 0
                    const img = a.coverUrl || (a.cover ? coverSrc(a) : null)
                    return (
                      <tr key={a.id}>
                        <td data-label={t('common.appeal')}>
                          <span className="row" style={{ gap: 10, display: 'inline-flex', flexWrap: 'nowrap' }}>
                            {img && <img src={img} alt="" width={36} height={36} style={{ width: 36, height: 36, borderRadius: 8, objectFit: 'cover', flex: 'none' }} />}
                            <span style={{ display: 'grid' }}>
                              <Link to={`/appeal/${a.id}`} style={{ fontWeight: 500 }}>{a.name}</Link>
                              <span className="sec faint" style={{ textTransform: 'capitalize' }}>{t(`species.${a.species}`)} · <TrustChip status={status} size="micro" /></span>
                            </span>
                          </span>
                        </td>
                        <td data-label={t('common.items')}>{items.length ? t('clinic.itemsFunded', { funded: fundedItems, total: items.length }) : '—'}<span className="cell-sub">{t('clinic.ofGoal', { raised: money(a.raised_myr), goal: money(a.goal_myr) })}</span></td>
                        <td data-label={t('clinic.th.raised')} className="num"><Money value={a.raised_myr} /></td>
                        <td data-label={t('clinic.th.paidOut')} className="num"><Money value={a.paidOut_myr} /></td>
                        <td data-label={t('clinic.th.held')} className="num">{a.held_myr > 0 ? <span className="row" style={{ gap: 6, display: 'inline-flex' }}><HeldChip size="micro">{t('chip.heldLower')}</HeldChip><Money value={a.held_myr} /></span> : <span className="faint">—</span>}</td>
                        <td data-label={t('clinic.th.available')} className="num" style={{ fontWeight: 600 }}><Money value={a.available_myr} /></td>
                        <td className="actions">
                          <Button size="sm" variant={canPay ? 'primary' : 'secondary'} disabled={!canPay} onClick={() => setPayoutFor({ a, status })} icon={<Banknote size={16} aria-hidden="true" />} title={!clinic.verified ? t('clinic.verifyFirst') : status === 'blocked' ? t('clinic.blockedNoPay') : a.available_myr <= 0 ? t('clinic.nothingYet') : undefined}>
                            {t('clinic.payOut', { amount: money(a.available_myr) })}
                          </Button>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
          {clinic && !clinic.verified && rows.length > 0 && <p className="sec faint mt-8">{t('clinic.payoutsOpen')}</p>}
        </section>
      )}

      {clinic && (
        <section aria-labelledby="history-h">
          <h2 id="history-h" style={{ fontSize: '1.5rem' }}>{t('clinic.history')}</h2>
          {me.payouts.length === 0 ? (
            <div className="card"><EmptyState icon={<Banknote size={22} aria-hidden="true" />}>{t('clinic.noPayout')}<br /></EmptyState></div>
          ) : (
            <div className="card table-wrap" style={{ padding: 0 }}>
              <table className="tbl stacked">
                <thead><tr><th>{t('common.date')}</th><th>{t('common.appeal')}</th><th>{t('clinic.th.lines')}</th><th className="num">{t('common.amount')}</th><th>{t('common.receipt')}</th></tr></thead>
                <tbody>
                  {me.payouts.map((p) => (
                    <tr key={p.id}>
                      <td data-label={t('common.date')} className="mono nowrap">{dateTime(p.date)}</td>
                      <td data-label={t('common.appeal')}><Link to={`/appeal/${p.campaignId}`}>{rows.find((r) => r.a.id === p.campaignId)?.a.name || p.campaignId}</Link></td>
                      <td data-label={t('clinic.th.lines')}>{t('clinic.lines', { n: p.lines.length })}</td>
                      <td data-label={t('common.amount')} className="num"><Money value={p.amount_myr} /></td>
                      <td data-label={t('common.receipt')}><span className="row" style={{ gap: 6, display: 'inline-flex' }}><Hash value={p.receiptHash} /><Link to={`/payouts/${p.id}`} className="sec">{t('common.receiptLink')}</Link></span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      <Dialog
        open={Boolean(payoutFor)}
        title={payoutFor ? t('clinic.dialogTitle', { amount: money(payoutFor.a.available_myr) }) : ''}
        confirmLabel={payoutFor ? t('clinic.payOut', { amount: money(payoutFor.a.available_myr) }) : t('clinic.payOutPlain')}
        onConfirm={doPayout}
        onClose={() => !paying && setPayoutFor(null)}
        loading={paying}
      >
        {payoutFor && (
          <>
            <p>{t('clinic.dialogBefore', { clinic: clinic?.name })} <b>{payoutFor.a.name}</b>{t('clinic.dialogAfter')}</p>
            <p className="mb-0"><FlaskConical size={14} aria-hidden="true" style={{ verticalAlign: '-2px' }} /> {t('clinic.dialogSim')}</p>
          </>
        )}
      </Dialog>
    </>
  )
}

/** Claim a clinic by registration; in DemoMode a one-click "Use the demo clinic". */
function ClaimCard({ onClaimed }) {
  const { t } = useT()
  const toast = useToast()
  const [reg, setReg] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const claim = async (registration) => {
    setBusy(true)
    setErr('')
    try {
      const r = await api.clinicClaim({ registration })
      toast?.(t('clinic.linked', { name: r.clinic.name }), 'ok')
      onClaimed()
    } catch (e) {
      const key = CLAIM_ERRORS[errorCode(e)]
      setErr(key ? t(key) : e.message)
    }
    setBusy(false)
  }
  return (
    <section className="card pad mb-24" aria-labelledby="claim-h">
      <div className="card-h"><h2 id="claim-h" style={{ fontSize: '1.5rem' }}><Building2 size={20} aria-hidden="true" style={{ verticalAlign: '-3px' }} /> {t('clinic.claim')}</h2></div>
      <form onSubmit={(e) => { e.preventDefault(); if (reg.trim()) claim(reg.trim()) }} className="grid" style={{ gap: 12, maxWidth: 520 }}>
        <Field id="claim-reg" label={t('clinic.claimReg')} help={t('clinic.claimHelp')} error={err}>
          {(p) => <input {...p} type="text" value={reg} onChange={(e) => setReg(e.target.value)} placeholder="VC/109/2026" autoComplete="off" className="mono" />}
        </Field>
        <div className="row">
          <Button type="submit" loading={busy} disabled={!reg.trim()}>{t('clinic.claimBtn')}</Button>
          {isDemo && <Button variant="secondary" loading={busy} onClick={() => claim(DEMO_CLINIC.registration)} icon={<FlaskConical size={16} aria-hidden="true" />}>{t('clinic.useDemo')}</Button>}
        </div>
        {isDemo && <p className="sec faint mb-0">{t('clinic.demoNoteBefore')} <span className="mono">{DEMO_CLINIC.registration}</span>{t('clinic.demoNoteAfter')}</p>}
      </form>
    </section>
  )
}

/** Verify an unverified clinic against the demo registry. */
function VerifyCard({ clinic, hint, onVerified }) {
  const { t } = useT()
  const toast = useToast()
  const [reg, setReg] = useState(clinic.registration)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [hintShown, setHintShown] = useState(hint || null)
  const verify = async (registration) => {
    setBusy(true)
    setErr('')
    try {
      const r = await api.clinicVerify({ registration })
      toast?.(t('clinic.verifiedToast', { released: t('clinic.released', { n: r.released }), reeval: t('clinic.reeval', { n: r.reevaluated ?? 0 }) }), 'ok')
      onVerified()
    } catch (e) {
      const code = errorCode(e)
      if (code === 'registration_not_in_registry') {
        setErr(t('clinic.notInRegistry', { reg: registration }))
        if (e.body?.hint) setHintShown(e.body.hint)
      } else setErr(e.message)
    }
    setBusy(false)
  }
  return (
    <section className="card pad mb-24" aria-labelledby="verify-h">
      <div className="card-h"><h2 id="verify-h" style={{ fontSize: '1.5rem' }}>{t('clinic.verifyTitle')}</h2><ClinicChip verified={false} /></div>
      <p className="muted sec">{t('clinic.verifyHelp')}</p>
      <form onSubmit={(e) => { e.preventDefault(); if (reg.trim()) verify(reg.trim()) }} className="grid" style={{ gap: 12, maxWidth: 520 }}>
        <Field id="verify-reg" label={t('clinic.verifyReg')} error={err}>
          {(p) => <input {...p} type="text" value={reg} onChange={(e) => setReg(e.target.value)} autoComplete="off" className="mono" />}
        </Field>
        <div className="row">
          <Button type="submit" loading={busy} disabled={!reg.trim()}>{t('clinic.verifyBtn')}</Button>
          {hintShown && isDemo && <Button variant="secondary" size="sm" onClick={() => { setReg(hintShown); verify(hintShown) }} disabled={busy} icon={<FlaskConical size={14} aria-hidden="true" />}>{t('clinic.useRegistry', { n: hintShown })}</Button>}
        </div>
        {hintShown && isDemo && <p className="sec faint mb-0">{t('clinic.demoHintBefore')} <span className="mono">{hintShown}</span> {t('clinic.demoHintAfter')}</p>}
      </form>
    </section>
  )
}
