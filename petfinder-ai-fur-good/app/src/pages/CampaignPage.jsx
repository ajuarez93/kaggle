import { useEffect, useMemo, useState } from 'react'
import { useParams, Link, useSearchParams } from 'react-router-dom'
import { MapPin, Stethoscope, HandCoins, Check, Sparkles, ChevronDown, Loader2 } from 'lucide-react'
import api, { isRemote } from '../api/index.js'
import { trustFor } from '../lib/trustEval.js'
import { dateShort, photoKey, photoSrc, photoSrcIn } from '../lib/format.js'
import TrustPanel, { TrustSummary } from '../components/TrustPanel.jsx'
import Notice from '../components/Notice.jsx'
import NotFound from './NotFound.jsx'
import Button from '../components/ui/Button.jsx'
import Badge, { SimulatedChip, HeldChip, ClinicChip } from '../components/ui/Badge.jsx'
import Progress from '../components/ui/Progress.jsx'
import Money from '../components/ui/Money.jsx'
import { money } from '../components/ui/formatMoney.js'
import Hash from '../components/ui/Hash.jsx'
import Segmented from '../components/ui/Segmented.jsx'
import Skeleton from '../components/ui/Skeleton.jsx'

const METHODS = [
  { value: 'card', label: 'Card', by: 'by card' },
  { value: 'fpx', label: 'FPX', by: 'by FPX' },
  { value: 'duitnow', label: 'DuitNow', by: 'by DuitNow' },
  { value: 'ewallet', label: 'e-wallet', by: 'by e-wallet' },
]
const TIP_RATE = 0.05
const SESSION_POLL_MS = 2000
const SESSION_TIMEOUT_MS = 60_000
const sum = (arr, f) => arr.reduce((s, x) => s + (Number(f(x)) || 0), 0)

function PageSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading appeal">
      <Skeleton width="30%" height={12} />
      <Skeleton width="55%" height={40} style={{ marginTop: 10 }} />
      <Skeleton width="70%" height={14} style={{ marginTop: 10, marginBottom: 24 }} />
      <div className="appeal-grid">
        <div className="grid">
          <Skeleton height={0} style={{ aspectRatio: '16 / 10', borderRadius: 16 }} />
          <Skeleton count={4} width={['100%', '95%', '90%', '60%']} />
        </div>
        <Skeleton height={420} radius={16} />
      </div>
    </div>
  )
}

export default function CampaignPage() {
  const { id } = useParams()
  const [searchParams, setSearchParams] = useSearchParams()
  const sessionId = isRemote ? searchParams.get('session') : null
  const [c, setC] = useState(undefined)
  const [clinics, setClinics] = useState([])
  const [sponsor, setSponsor] = useState(null)
  const [photo, setPhoto] = useState(null)
  const [alloc, setAlloc] = useState({})
  const [tip, setTip] = useState(true)
  const [method, setMethod] = useState('card')
  const [paying, setPaying] = useState(false)
  const [payError, setPayError] = useState('')
  const [receipt, setReceipt] = useState(null)
  const [matchedSoFar, setMatchedSoFar] = useState(0)
  const [heldTotal, setHeldTotal] = useState(0)
  const [session, setSession] = useState(null) // null | 'pending' | 'expired' | 'timeout'
  const [loadError, setLoadError] = useState('')

  const applyLedger = (ledger) => {
    const mine = ledger.filter((e) => e.campaignId === id)
    setMatchedSoFar(sum(mine.filter((e) => e.kind === 'sponsor_match'), (e) => e.amount_myr))
    setHeldTotal(sum(mine.filter((e) => e.held), (e) => e.amount_myr))
  }

  useEffect(() => {
    let alive = true
    setC(undefined)
    setReceipt(null)
    setAlloc({})
    Promise.all([api.getCampaign(id), api.listClinics(), api.getSponsor(), api.getLedger()])
      .then(([camp, k, s, ledger]) => {
        if (!alive) return
        setClinics(k)
        setSponsor(s)
        setC(camp)
        setPhoto(camp?.cover || null)
        applyLedger(ledger)
      })
      .catch((e) => alive && setLoadError(e.message))
    return () => { alive = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- applyLedger only closes over `id`
  }, [id])

  // Back from Stripe Checkout (/appeal/{id}?session=…): poll the session every 2 s for up to 60 s.
  useEffect(() => {
    if (!sessionId) return undefined
    let alive = true
    let timer = null
    const started = Date.now()
    setSession('pending')
    const done = (state) => {
      setSession(state)
      setSearchParams({}, { replace: true })
    }
    const tick = async () => {
      try {
        const d = await api.getDonation(sessionId)
        if (!alive) return
        if (d.status === 'paid') {
          const [fresh, ledger] = await Promise.all([api.getCampaign(id), api.getLedger()])
          if (!alive) return
          const entries = d.entries || []
          setC(fresh)
          applyLedger(ledger)
          setAlloc({})
          setReceipt({ receiptHash: d.receiptHash, entries, method: 'card', simulated: entries.length > 0 && entries.every((e) => e.simulated) })
          done(null)
          return
        }
        if (d.status === 'expired') {
          done('expired')
          return
        }
      } catch {
        /* transient error: keep polling until the deadline */
      }
      if (!alive) return
      if (Date.now() - started >= SESSION_TIMEOUT_MS) {
        done('timeout')
        return
      }
      timer = setTimeout(tick, SESSION_POLL_MS)
    }
    timer = setTimeout(tick, 0)
    return () => {
      alive = false
      clearTimeout(timer)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- applyLedger only closes over `id`
  }, [id, sessionId, setSearchParams])

  const ev = useMemo(() => (c ? trustFor(c, clinics) : null), [c, clinics])
  if (loadError) return <Notice kind="bad">The appeal could not be loaded: {loadError}</Notice>
  if (c === undefined) return <PageSkeleton />
  if (c === null) return <NotFound />

  const clinic = clinics.find((k) => k.id === c.clinicId)
  const goal = sum(c.items, (i) => i.amount_myr)
  const raised = sum(c.items, (i) => i.raised_myr)
  const status = ev.result.status
  const canDonate = status !== 'blocked' && c.status === 'open'
  const matchEligible = status === 'verified' && sponsor
  const subtotal = sum(Object.values(alloc), (v) => v)
  const tipMyr = tip ? Math.round(subtotal * TIP_RATE) : 0 // whole ringgit, as recorded on the ledger
  const matchEstimate = matchEligible ? Math.min(Math.round(subtotal * sponsor.matchRate), Math.max(0, sponsor.capPerCampaignMyr - matchedSoFar)) : 0
  const total = subtotal + tipMyr
  const cardIsReal = isRemote && method === 'card'
  const coachPick = c.photos.slice().sort((a, b) => (b.coach ?? -1) - (a.coach ?? -1))[0]
  const shownKey = photo || c.cover
  const openItems = c.items.filter((it) => it.amount_myr - it.raised_myr > 0)
  const fundedItems = c.items.filter((it) => it.amount_myr - it.raised_myr <= 0)
  const methodMeta = METHODS.find((m) => m.value === method)

  const setAmount = (itemId, v, maxLeft) => {
    const n = Math.max(0, Math.min(maxLeft, Math.round(Number(v) || 0)))
    setAlloc((a) => ({ ...a, [itemId]: n }))
  }

  const pay = async (e) => {
    e.preventDefault()
    if (subtotal <= 0) return
    setPaying(true)
    setPayError('')
    const allocations = Object.entries(alloc).filter(([, v]) => v > 0).map(([itemId, amount_myr]) => ({ itemId, amount_myr }))
    try {
      const res = await api.donate({ campaignId: c.id, allocations, tipMyr, method, sponsorMatch: Boolean(matchEligible), sponsor })
      if (res.checkoutUrl) {
        window.location.assign(res.checkoutUrl) // Stripe sends the donor back to /appeal/{id}?session=…
        return
      }
      const [fresh, ledger] = await Promise.all([api.getCampaign(c.id), api.getLedger()])
      setC(fresh)
      applyLedger(ledger)
      setAlloc({})
      const entries = res.entries || []
      setReceipt({ receiptHash: res.receiptHash, entries, method, simulated: !isRemote || res.simulated || entries.some((x) => x.simulated) })
    } catch (err) {
      setPayError(err.message)
    }
    setPaying(false)
  }

  return (
    <>
      <div className="page-head">
        <div>
          <span className="eyebrow">Appeal {c.id} · published {dateShort(c.createdAt)}</span>
          <div className="appeal-title">
            <h1 style={{ margin: 0 }}>{c.name}</h1>
            <span className="species">{c.species}</span>
          </div>
          <div className="meta-line">
            <span><MapPin size={14} aria-hidden="true" /> {c.location}</span>
            <span><Stethoscope size={14} aria-hidden="true" /> {clinic?.name || '—'}{clinic && <ClinicChip verified={clinic.verified} size="micro" />}</span>
            <span>by {c.rescuerAlias}</span>
          </div>
        </div>
      </div>

      <TrustSummary evaluation={ev} />

      <div className="appeal-grid">
        <div className="grid" style={{ gap: 24 }}>
          <div className="gallery">
            <div className="main">
              <img src={photoSrcIn(c, shownKey)} alt={`${c.name}, ${c.species}`} />
              {coachPick && photoKey(coachPick) === shownKey && c.photos.length > 1 && (
                <Badge tone="neutral" size="micro" className="coach-pick" icon={<Sparkles aria-hidden="true" />} title="The photo coach ranked this photo first">coach pick</Badge>
              )}
            </div>
            {c.photos.length > 1 && (
              <div className="thumbs">
                {c.photos.map((p, i) => (
                  <button key={photoKey(p) + i} type="button" aria-pressed={shownKey === photoKey(p)} onClick={() => setPhoto(photoKey(p))} aria-label={`Show photo ${i + 1}${photoKey(p) === c.cover ? ' (cover)' : ''}`}>
                    <img src={photoSrc(p)} alt="" />
                  </button>
                ))}
              </div>
            )}
          </div>

          <section className="card pad" aria-labelledby="story-h">
            <h2 id="story-h" style={{ fontSize: '1.5rem' }}>The story</h2>
            <p className="desc mb-0">{c.description}</p>
          </section>

          <TrustPanel evaluation={ev} />
        </div>

        <div className="side grid" style={{ gap: 16 }}>
          <section className="card pad" aria-labelledby="donate-h">
            {receipt ? (
              <ReceiptPanel receipt={receipt} clinic={clinic} sponsor={sponsor} items={c.items} onAgain={() => setReceipt(null)} />
            ) : (
              <>
                <div className="card-h" style={{ marginBottom: 12 }}>
                  <h2 id="donate-h" style={{ fontSize: '1.5rem' }}>Fund an item</h2>
                  {isRemote ? <Badge tone="outline">Stripe test mode</Badge> : <SimulatedChip>Simulated payment</SimulatedChip>}
                </div>
                <Progress raised={raised} goal={goal} label="Total funded" />
                {heldTotal > 0 && <p className="sec faint mt-8 mb-0"><HeldChip size="micro" /> <Money value={heldTotal} /> held in escrow until the clinic is verified</p>}

                {!canDonate && <Notice kind="bad" style={{ marginTop: 16 }}>This appeal is blocked. Donations are closed until an admin resolves the alert.</Notice>}
                {canDonate && ev.result.payout_blocked && <Notice kind="held" style={{ marginTop: 16 }}>You can still give: funds stay in escrow until the clinic is verified.</Notice>}
                {session === 'pending' && <Notice kind="info" style={{ marginTop: 16 }}><span className="row" style={{ gap: 6 }}><Loader2 size={14} className="spin" aria-hidden="true" /> Confirming your card payment with Stripe…</span></Notice>}
                {session === 'expired' && <Notice kind="warn" style={{ marginTop: 16 }}>The checkout session expired before payment; nothing was charged.</Notice>}
                {session === 'timeout' && <Notice kind="warn" style={{ marginTop: 16 }}>Payment still pending after 60 seconds. If you completed the checkout, it will appear on the public ledger once Stripe confirms it.</Notice>}
                {payError && <Notice kind="bad" style={{ marginTop: 16 }}>{payError}</Notice>}

                <form onSubmit={pay} aria-disabled={!canDonate}>
                  <fieldset disabled={!canDonate || paying} style={{ border: 0, padding: 0, margin: '12px 0 0', minWidth: 0 }}>
                    <legend className="sr-only">Choose items and amounts</legend>
                    {openItems.map((it) => {
                      const left = Math.max(0, it.amount_myr - it.raised_myr)
                      const v = alloc[it.id] ?? ''
                      return (
                        <div key={it.id} className="pay-item">
                          <input type="checkbox" id={`chk-${it.id}`} checked={Boolean(v)} onChange={(e) => setAmount(it.id, e.target.checked ? Math.min(left, 50) : 0, left)} aria-label={`Fund ${it.name}`} />
                          <div>
                            <div className="pi-main">
                              <label htmlFor={`amt-${it.id}`}>{it.name}</label>
                              <span className="num sec faint nowrap">{money(left)} left</span>
                            </div>
                            <div className="pi-sub">{money(it.raised_myr)} of {money(it.amount_myr)}</div>
                          </div>
                          <div className="amt">
                            <div className="input-affix">
                              <span className="affix" aria-hidden="true">RM</span>
                              <input id={`amt-${it.id}`} type="number" inputMode="numeric" min={0} max={left} step={1} value={v} placeholder="0" onChange={(e) => setAmount(it.id, e.target.value, left)} />
                            </div>
                            <Button variant="ghost" size="sm" onClick={() => setAmount(it.id, left, left)}>Fund all</Button>
                          </div>
                        </div>
                      )
                    })}
                    {fundedItems.length > 0 && (
                      <details className="disclosure" style={{ borderTop: openItems.length ? '1px solid var(--line)' : 0 }}>
                        <summary><Check size={16} aria-hidden="true" /> {fundedItems.length} item{fundedItems.length > 1 ? 's' : ''} funded <ChevronDown size={16} aria-hidden="true" /></summary>
                        <div className="body">
                          {fundedItems.map((it) => (
                            <div key={it.id} className="summary-line" style={{ padding: '4px 0' }}><span>{it.name}</span><Money value={it.amount_myr} /></div>
                          ))}
                        </div>
                      </details>
                    )}
                    {openItems.length === 0 && <p className="muted sec mt-16">Every item of this appeal is funded.</p>}

                    <div className="field" style={{ marginTop: 16 }}>
                      <span className="label-text" id="method-l">Payment method</span>
                      <Segmented
                        name="method"
                        label="Payment method"
                        value={method}
                        onChange={setMethod}
                        options={METHODS.map((m) => ({ value: m.value, label: m.label, chip: m.value !== 'card' ? <SimulatedChip size="micro">simulated</SimulatedChip> : (isRemote ? <span className="faint" style={{ fontSize: '0.6875rem', fontWeight: 500 }}>Stripe test</span> : <SimulatedChip size="micro">simulated</SimulatedChip>) }))}
                      />
                      <span className="help">
                        {cardIsReal ? 'Stripe Checkout in test mode: card 4242 4242 4242 4242, any future date, any CVC. No real money moves.' : 'Nothing is charged in this build.'}
                      </span>
                    </div>

                    {matchEligible && (
                      <div className="summary-line" style={{ color: 'var(--green-ink)' }}>
                        <span className="row" style={{ gap: 6 }}><HandCoins size={14} aria-hidden="true" /> <Link to="/sponsor" style={{ color: 'inherit' }}>{sponsor.name}</Link> matches 50% <SimulatedChip size="micro">simulated</SimulatedChip></span>
                        <Money value={matchEstimate} sign />
                      </div>
                    )}
                    <label className="check" htmlFor="tip">
                      <input id="tip" type="checkbox" checked={tip} onChange={(e) => setTip(e.target.checked)} />
                      <span>Add a 5% tip to PetFinder.my to keep the platform free for rescuers</span>
                    </label>

                    <div style={{ marginTop: 4 }}>
                      <div className="summary-line"><span>Items</span><Money value={subtotal} /></div>
                      {tip && <div className="summary-line"><span>Tip to PetFinder.my (5%)</span><Money value={tipMyr} /></div>}
                      <div className="summary-line total"><span>Total</span><Money value={total} /></div>
                    </div>
                    <Button type="submit" block loading={paying} disabled={total <= 0} style={{ marginTop: 12 }}>
                      {paying ? (cardIsReal ? 'Redirecting to Stripe' : 'Recording payment') : `Pay ${money(total)} ${methodMeta.by}`}
                    </Button>
                  </fieldset>
                </form>
              </>
            )}
          </section>

          <section className="card pad" aria-labelledby="clinic-h">
            <h3 id="clinic-h" style={{ fontSize: '1.125rem' }}>Where the money goes</h3>
            {clinic ? (
              <>
                <div className="row" style={{ gap: 8, fontWeight: 500 }}>{clinic.name} <ClinicChip verified={clinic.verified} size="micro" /></div>
                <div className="sec faint">{clinic.city}, {clinic.state} · reg. <span className="mono">{clinic.registration}</span> · fictional</div>
                <p className="sec muted mb-0 mt-8">Payouts go to the clinic against this appeal's items. The rescuer never receives funds directly.</p>
              </>
            ) : <p className="muted mb-0">No clinic selected.</p>}
          </section>
        </div>
      </div>
    </>
  )
}

/** Receipt after a payment: big check, "RM 16 earmarked to <clinic>", lines, hash, ledger link, held notice. */
function ReceiptPanel({ receipt, clinic, sponsor, items, onAgain }) {
  const donations = receipt.entries.filter((e) => e.kind === 'donation')
  const matches = receipt.entries.filter((e) => e.kind === 'sponsor_match')
  const tips = receipt.entries.filter((e) => e.kind === 'tip')
  const earmarked = sum(donations, (e) => e.amount_myr)
  const held = receipt.entries.some((e) => e.held)
  const methodLabel = METHODS.find((m) => m.value === receipt.method)?.label || receipt.method
  return (
    <div aria-live="polite">
      <div className="receipt-big">
        <span className="check"><Check size={28} aria-hidden="true" /></span>
        <Money value={earmarked} size="lg" />
        <p className="muted mb-0">earmarked to {clinic?.name || 'the clinic'}</p>
      </div>
      <div className="receipt-lines">
        {donations.map((e) => <div key={e.id} className="summary-line"><span>{items.find((i) => i.id === e.itemId)?.name || e.itemId}</span><Money value={e.amount_myr} /></div>)}
        {matches.length > 0 && <div className="summary-line"><span>Sponsor match ({sponsor?.name || 'sponsor'}) <SimulatedChip size="micro">simulated</SimulatedChip></span><Money value={sum(matches, (e) => e.amount_myr)} sign /></div>}
        {tips.length > 0 && <div className="summary-line"><span>Tip to PetFinder.my</span><Money value={sum(tips, (e) => e.amount_myr)} /></div>}
        <div className="summary-line"><span>Method</span><span className="row" style={{ gap: 6 }}>{methodLabel} {receipt.simulated ? <SimulatedChip size="micro">simulated</SimulatedChip> : <Badge tone="outline" size="micro">Stripe test mode</Badge>}</span></div>
        <div className="summary-line"><span>Receipt hash</span><Hash value={receipt.receiptHash} /></div>
      </div>
      {held && <Notice kind="held" style={{ marginTop: 12 }}>Held in escrow: the clinic is not verified yet. The money is released to the clinic once it is.</Notice>}
      <div className="row mt-16">
        <Button variant="secondary" size="sm" to={`/ledger?q=${encodeURIComponent(receipt.receiptHash)}`}>View on the ledger</Button>
        <Button variant="ghost" size="sm" onClick={onAgain}>Give again</Button>
      </div>
    </div>
  )
}
