import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { LogIn, LogOut, Building2, FlaskConical, Banknote, Inbox } from 'lucide-react'
import api, { isRemote, isDemo, DEMO_CLINIC } from '../api/index.js'
import { isAuthError, errorCode } from '../api/remote.js'
import { isSignedIn, signIn, signOut } from '../lib/auth.js'
import { trustFor } from '../lib/trustEval.js'
import { dateTime, coverSrc } from '../lib/format.js'
import Notice from '../components/Notice.jsx'
import PayoutSheet from '../components/PayoutSheet.jsx'
import Button from '../components/ui/Button.jsx'
import { TrustChip, HeldChip, ClinicChip } from '../components/ui/Badge.jsx'
import Field from '../components/ui/Field.jsx'
import Money from '../components/ui/Money.jsx'
import { money } from '../components/ui/formatMoney.js'
import Hash from '../components/ui/Hash.jsx'
import Dialog from '../components/ui/Dialog.jsx'
import Skeleton from '../components/ui/Skeleton.jsx'
import EmptyState from '../components/ui/EmptyState.jsx'
import { useToast } from '../components/ui/toastContext.js'

/** Clinic panel (/clinic): claim, verify, appeals with payouts, payout history. */
export default function Clinic() {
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
      toast?.(`${money(p.amount_myr)} paid out`, 'ok')
      await load()
    } catch (e) {
      const code = errorCode(e)
      const msg = code === 'clinic_unverified' ? 'Verify the clinic before paying out.' : code === 'campaign_blocked' ? 'Blocked appeals cannot be paid out.' : code === 'nothing_to_pay_out' ? 'Nothing is available to pay out on this appeal.' : e.message
      setError(msg)
      setPayoutFor(null)
    }
    setPaying(false)
  }

  if (!signedIn) {
    return (
      <>
        <span className="eyebrow">Clinic panel</span>
        <h1>Payouts for your appeals</h1>
        <div className="card pad gate">
          <p className="muted" style={{ marginTop: 0 }}>The clinic panel shows the appeals assigned to your clinic and lets you pay out funded items. It needs a clinic sign-in. Sign-in uses Amazon Cognito: email and password on the hosted page, then you come back here.</p>
          <Button icon={<LogIn size={16} aria-hidden="true" />} onClick={() => signIn('/clinic')}>Sign in</Button>
        </div>
      </>
    )
  }

  if (me === undefined) {
    return (
      <div aria-busy="true" aria-label="Loading clinic panel">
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
          <span className="eyebrow">Clinic panel</span>
          {clinic ? (
            <>
              <h1>{clinic.name}</h1>
              <div className="meta-line">
                <span>Registration <span className="mono">{clinic.registration}</span></span>
                <ClinicChip verified={clinic.verified} />
                <span className="faint">{clinic.city}, {clinic.state} · fictional</span>
              </div>
            </>
          ) : (
            <>
              <h1>Link your clinic</h1>
              <p className="lede">No clinic is linked to this account yet. Enter the clinic's registration number to claim it.</p>
            </>
          )}
        </div>
        <div className="row">
          {clinic && isDemo && <Button variant="ghost" size="sm" onClick={() => setClaimOpen((o) => !o)}>Link another clinic</Button>}
          {isRemote && <Button variant="secondary" size="sm" icon={<LogOut size={14} aria-hidden="true" />} onClick={() => signOut()}>Sign out</Button>}
        </div>
      </div>

      {forbidden && <Notice kind="warn" style={{ marginBottom: 16 }}>Your sign-in token does not carry the <span className="mono">clinic</span> group. Outside demo mode an admin has to add your account to the group; sign out and in again afterwards.</Notice>}
      {error && <Notice kind="bad" style={{ marginBottom: 16 }}>{error}</Notice>}

      {(!clinic || claimOpen) && !forbidden && <ClaimCard onClaimed={() => { setClaimOpen(false); load() }} />}

      {clinic && !clinic.verified && <VerifyCard clinic={clinic} hint={me.registryHint} onVerified={load} />}

      {clinic && sheet && (
        <section className="card pad mb-24" aria-labelledby="sheet-h">
          <div className="card-h"><h2 id="sheet-h" style={{ fontSize: '1.5rem' }}>Payout recorded</h2><Button variant="ghost" size="sm" onClick={() => setSheet(null)}>Close</Button></div>
          <PayoutSheet payout={sheet.payout} clinicName={clinic.name} appealName={sheet.appealName} />
          <div className="row mt-16"><Button variant="secondary" size="sm" to={`/payouts/${sheet.payout.id}`}>Public receipt</Button><Button variant="ghost" size="sm" to={`/ledger?q=${encodeURIComponent(sheet.payout.id)}`}>View on the ledger</Button></div>
        </section>
      )}

      {clinic && (
        <section aria-labelledby="appeals-h" className="mb-24">
          <h2 id="appeals-h" style={{ fontSize: '1.5rem' }}>Appeals assigned to this clinic</h2>
          {rows.length === 0 ? (
            <div className="card"><EmptyState icon={<Inbox size={22} aria-hidden="true" />}>No appeal names this clinic yet.<br /></EmptyState></div>
          ) : (
            <div className="card table-wrap" style={{ padding: 0 }}>
              <table className="tbl stacked">
                <thead>
                  <tr><th>Appeal</th><th>Items</th><th className="num">Raised</th><th className="num">Paid out</th><th className="num">Held</th><th className="num">Available</th><th><span className="sr-only">Action</span></th></tr>
                </thead>
                <tbody>
                  {rows.map(({ a, status }) => {
                    const items = a.items || []
                    const fundedItems = items.filter((i) => i.raised_myr >= i.amount_myr).length
                    const canPay = clinic.verified && status !== 'blocked' && a.available_myr > 0
                    const img = a.coverUrl || (a.cover ? coverSrc(a) : null)
                    return (
                      <tr key={a.id}>
                        <td data-label="Appeal">
                          <span className="row" style={{ gap: 10, display: 'inline-flex', flexWrap: 'nowrap' }}>
                            {img && <img src={img} alt="" width={36} height={36} style={{ width: 36, height: 36, borderRadius: 8, objectFit: 'cover', flex: 'none' }} />}
                            <span style={{ display: 'grid' }}>
                              <Link to={`/appeal/${a.id}`} style={{ fontWeight: 500 }}>{a.name}</Link>
                              <span className="sec faint" style={{ textTransform: 'capitalize' }}>{a.species} · <TrustChip status={status} size="micro" /></span>
                            </span>
                          </span>
                        </td>
                        <td data-label="Items">{items.length ? `${fundedItems} of ${items.length} funded` : '—'}<span className="cell-sub">{money(a.raised_myr)} of {money(a.goal_myr)}</span></td>
                        <td data-label="Raised" className="num"><Money value={a.raised_myr} /></td>
                        <td data-label="Paid out" className="num"><Money value={a.paidOut_myr} /></td>
                        <td data-label="Held" className="num">{a.held_myr > 0 ? <span className="row" style={{ gap: 6, display: 'inline-flex' }}><HeldChip size="micro">held</HeldChip><Money value={a.held_myr} /></span> : <span className="faint">—</span>}</td>
                        <td data-label="Available" className="num" style={{ fontWeight: 600 }}><Money value={a.available_myr} /></td>
                        <td className="actions">
                          <Button size="sm" variant={canPay ? 'primary' : 'secondary'} disabled={!canPay} onClick={() => setPayoutFor({ a, status })} icon={<Banknote size={16} aria-hidden="true" />} title={!clinic.verified ? 'Verify the clinic first' : status === 'blocked' ? 'Blocked appeals cannot be paid out' : a.available_myr <= 0 ? 'Nothing available yet' : undefined}>
                            Pay out {money(a.available_myr)}
                          </Button>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
          {clinic && !clinic.verified && rows.length > 0 && <p className="sec faint mt-8">Payouts open once the clinic is verified; held amounts are released at the same time.</p>}
        </section>
      )}

      {clinic && (
        <section aria-labelledby="history-h">
          <h2 id="history-h" style={{ fontSize: '1.5rem' }}>Payout history</h2>
          {me.payouts.length === 0 ? (
            <div className="card"><EmptyState icon={<Banknote size={22} aria-hidden="true" />}>No payout yet.<br /></EmptyState></div>
          ) : (
            <div className="card table-wrap" style={{ padding: 0 }}>
              <table className="tbl stacked">
                <thead><tr><th>Date</th><th>Appeal</th><th>Lines</th><th className="num">Amount</th><th>Receipt</th></tr></thead>
                <tbody>
                  {me.payouts.map((p) => (
                    <tr key={p.id}>
                      <td data-label="Date" className="mono nowrap">{dateTime(p.date)}</td>
                      <td data-label="Appeal"><Link to={`/appeal/${p.campaignId}`}>{rows.find((r) => r.a.id === p.campaignId)?.a.name || p.campaignId}</Link></td>
                      <td data-label="Lines">{p.lines.length} item{p.lines.length > 1 ? 's' : ''}</td>
                      <td data-label="Amount" className="num"><Money value={p.amount_myr} /></td>
                      <td data-label="Receipt"><span className="row" style={{ gap: 6, display: 'inline-flex' }}><Hash value={p.receiptHash} /><Link to={`/payouts/${p.id}`} className="sec">receipt</Link></span></td>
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
        title={payoutFor ? `Pay out ${money(payoutFor.a.available_myr)}?` : ''}
        confirmLabel={payoutFor ? `Pay out ${money(payoutFor.a.available_myr)}` : 'Pay out'}
        onConfirm={doPayout}
        onClose={() => !paying && setPayoutFor(null)}
        loading={paying}
      >
        {payoutFor && (
          <>
            <p>Records a payout to {clinic?.name} for <b>{payoutFor.a.name}</b>: one line per item with funds available (held and tips excluded). The payout appears on the public ledger with its receipt hash.</p>
            <p className="mb-0"><FlaskConical size={14} aria-hidden="true" style={{ verticalAlign: '-2px' }} /> Simulated: no bank transfer happens.</p>
          </>
        )}
      </Dialog>
    </>
  )
}

/** Claim a clinic by registration; in DemoMode a one-click "Use the demo clinic". */
function ClaimCard({ onClaimed }) {
  const toast = useToast()
  const [reg, setReg] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const claim = async (registration) => {
    setBusy(true)
    setErr('')
    try {
      const r = await api.clinicClaim({ registration })
      toast?.(`Linked to ${r.clinic.name}`, 'ok')
      onClaimed()
    } catch (e) {
      const code = errorCode(e)
      setErr(code === 'registration_unknown' ? 'No clinic has that registration number.' : code === 'clinic_already_claimed' ? 'That clinic is already linked to another account.' : code === 'already_linked' ? 'This account is already linked to another clinic.' : e.message)
    }
    setBusy(false)
  }
  return (
    <section className="card pad mb-24" aria-labelledby="claim-h">
      <div className="card-h"><h2 id="claim-h" style={{ fontSize: '1.5rem' }}><Building2 size={20} aria-hidden="true" style={{ verticalAlign: '-3px' }} /> Claim a clinic</h2></div>
      <form onSubmit={(e) => { e.preventDefault(); if (reg.trim()) claim(reg.trim()) }} className="grid" style={{ gap: 12, maxWidth: 520 }}>
        <Field id="claim-reg" label="Clinic registration number" help="Format VC/123/2026 (fictional, Malaysian Veterinary Council style). Seed clinics are listed on each appeal page." error={err}>
          {(p) => <input {...p} type="text" value={reg} onChange={(e) => setReg(e.target.value)} placeholder="VC/109/2026" autoComplete="off" className="mono" />}
        </Field>
        <div className="row">
          <Button type="submit" loading={busy} disabled={!reg.trim()}>Claim</Button>
          {isDemo && <Button variant="secondary" loading={busy} onClick={() => claim(DEMO_CLINIC.registration)} icon={<FlaskConical size={16} aria-hidden="true" />}>Use the demo clinic</Button>}
        </div>
        {isDemo && <p className="sec faint mb-0">The demo clinic is Klinik Haiwan Subang Mewah, registration <span className="mono">{DEMO_CLINIC.registration}</span>: unverified, with one appeal (Milo), so the verify and payout flow can be shown end to end.</p>}
      </form>
    </section>
  )
}

/** Verify an unverified clinic against the demo registry. */
function VerifyCard({ clinic, hint, onVerified }) {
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
      toast?.(`Clinic verified. ${r.released} held entr${r.released === 1 ? 'y' : 'ies'} released, ${r.reevaluated ?? 0} appeal${r.reevaluated === 1 ? '' : 's'} re-evaluated`, 'ok')
      onVerified()
    } catch (e) {
      const code = errorCode(e)
      if (code === 'registration_not_in_registry') {
        setErr(`${registration} is not in the registry.`)
        if (e.body?.hint) setHintShown(e.body.hint)
      } else setErr(e.message)
    }
    setBusy(false)
  }
  return (
    <section className="card pad mb-24" aria-labelledby="verify-h">
      <div className="card-h"><h2 id="verify-h" style={{ fontSize: '1.5rem' }}>Verify this clinic</h2><ClinicChip verified={false} /></div>
      <p className="muted sec">Donations to this clinic's appeals are held in escrow and its appeals stay under review until the registration is found in the registry. The registry here is a demo copy in the Malaysian Veterinary Council format; this clinic's own number is not in it, so verifying with it fails.</p>
      <form onSubmit={(e) => { e.preventDefault(); if (reg.trim()) verify(reg.trim()) }} className="grid" style={{ gap: 12, maxWidth: 520 }}>
        <Field id="verify-reg" label="Registration number to check" error={err}>
          {(p) => <input {...p} type="text" value={reg} onChange={(e) => setReg(e.target.value)} autoComplete="off" className="mono" />}
        </Field>
        <div className="row">
          <Button type="submit" loading={busy} disabled={!reg.trim()}>Verify</Button>
          {hintShown && isDemo && <Button variant="secondary" size="sm" onClick={() => { setReg(hintShown); verify(hintShown) }} disabled={busy} icon={<FlaskConical size={14} aria-hidden="true" />}>Use registry number {hintShown}</Button>}
        </div>
        {hintShown && isDemo && <p className="sec faint mb-0">Demo: <span className="mono">{hintShown}</span> is in the registry. Verifying releases the held entries and re-evaluates the clinic's appeals.</p>}
      </form>
    </section>
  )
}
