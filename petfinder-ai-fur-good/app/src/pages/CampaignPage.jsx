import { useEffect, useMemo, useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { MapPin, Stethoscope, BadgeCheck, HandCoins, Check, Info } from 'lucide-react'
import api from '../api/index.js'
import { evaluateCampaign } from '../lib/trustEval.js'
import { rm, rm2, pct, sumBy, demoUrl, dateShort } from '../lib/format.js'
import TrustChip from '../components/TrustChip.jsx'
import TrustPanel from '../components/TrustPanel.jsx'
import SimulatedTag from '../components/SimulatedTag.jsx'
import Notice from '../components/Notice.jsx'

const METHODS = [
  ['FPX', 'Online banking'],
  ['DuitNow', 'QR / transfer'],
  ['e-wallet', 'Touch ’n Go, GrabPay'],
]
const TIP_RATE = 0.05

export default function CampaignPage() {
  const { id } = useParams()
  const [c, setC] = useState(undefined)
  const [clinics, setClinics] = useState([])
  const [sponsor, setSponsor] = useState(null)
  const [photo, setPhoto] = useState(null)
  const [alloc, setAlloc] = useState({})
  const [tip, setTip] = useState(true)
  const [method, setMethod] = useState('FPX')
  const [paying, setPaying] = useState(false)
  const [receipt, setReceipt] = useState(null)
  const [matchedSoFar, setMatchedSoFar] = useState(0)

  useEffect(() => {
    let alive = true
    Promise.all([api.getCampaign(id), api.listClinics(), api.getSponsor(), api.getLedger()]).then(([camp, k, s, ledger]) => {
      if (!alive) return
      setClinics(k)
      setSponsor(s)
      setC(camp)
      setPhoto(camp?.cover || null)
      setMatchedSoFar(sumBy(ledger.filter((e) => e.campaignId === id && e.kind === 'sponsor_match'), (e) => e.amount_myr))
    })
    return () => { alive = false }
  }, [id])

  const ev = useMemo(() => (c ? evaluateCampaign(c, clinics) : null), [c, clinics])
  if (c === undefined) return <p className="muted">Loading appeal…</p>
  if (c === null) return <div className="card pad"><h1>Appeal not found</h1><Link to="/">Back to appeals</Link></div>

  const clinic = clinics.find((k) => k.id === c.clinicId)
  const goal = sumBy(c.items, (i) => i.amount_myr)
  const raised = sumBy(c.items, (i) => i.raised_myr)
  const status = ev.result.status
  const canDonate = status !== 'blocked'
  const matchEligible = status === 'verified' && sponsor
  const subtotal = sumBy(Object.values(alloc), (v) => v)
  const tipMyr = tip ? Math.round(subtotal * TIP_RATE) : 0 // whole ringgit, as recorded on the ledger
  const matchEstimate = matchEligible ? Math.min(Math.round(subtotal * sponsor.matchRate), Math.max(0, sponsor.capPerCampaignMyr - matchedSoFar)) : 0

  const setAmount = (itemId, v, maxLeft) => {
    const n = Math.max(0, Math.min(maxLeft, Math.round(Number(v) || 0)))
    setAlloc((a) => ({ ...a, [itemId]: n }))
  }

  const pay = async (e) => {
    e.preventDefault()
    if (subtotal <= 0) return
    setPaying(true)
    const allocations = Object.entries(alloc).filter(([, v]) => v > 0).map(([itemId, amount_myr]) => ({ itemId, amount_myr }))
    const res = await api.donate({ campaignId: c.id, allocations, tipMyr, method, sponsorMatch: Boolean(matchEligible), sponsor })
    const fresh = await api.getCampaign(c.id)
    setC(fresh)
    setMatchedSoFar((m) => m + sumBy(res.entries.filter((e) => e.kind === 'sponsor_match'), (e) => e.amount_myr))
    setAlloc({})
    setReceipt({ ...res, subtotal, tipMyr, method })
    setPaying(false)
  }

  return (
    <>
      <div className="row" style={{ justifyContent: 'space-between', marginBottom: 8 }}>
        <div>
          <div className="eyebrow">Appeal {c.id} · published {dateShort(c.createdAt)}</div>
          <h1 style={{ marginBottom: 4 }}>{c.name} <span className="muted" style={{ fontFamily: 'var(--font-sans)', fontSize: '1rem', fontWeight: 400 }}>· {c.species}</span></h1>
          <div className="row muted" style={{ fontSize: '0.9rem', gap: 14 }}>
            <span><MapPin size={14} aria-hidden="true" /> {c.location}</span>
            <span><Stethoscope size={14} aria-hidden="true" /> {clinic?.name || '—'}{clinic?.verified && <> <BadgeCheck size={14} aria-hidden="true" style={{ color: 'var(--ok)', verticalAlign: '-2px' }} /> verified</>}</span>
            <span>by {c.rescuerAlias}</span>
          </div>
        </div>
        <TrustChip status={status} size={16} />
      </div>

      <div className="two-col">
        <div className="grid" style={{ gap: 20 }}>
          <div className="gallery">
            <div className="main"><img src={demoUrl(photo || c.cover)} alt={`${c.name}, ${c.species}, photo`} /></div>
            {c.photos.length > 1 && c.photos.map((p, i) => (
              <button key={p.file + i} type="button" aria-pressed={photo === p.file} onClick={() => setPhoto(p.file)} aria-label={`Show photo ${i + 1}${p.file === c.cover ? ' (cover)' : ''}`}>
                <img src={demoUrl(p.file)} alt="" />
              </button>
            ))}
          </div>

          <section className="card pad" aria-labelledby="story-h">
            <h2 id="story-h" style={{ fontSize: '1.3rem' }}>The story</h2>
            <p className="desc" style={{ marginBottom: 0 }}>{c.description}</p>
          </section>

          <TrustPanel evaluation={ev} />
        </div>

        <div className="sticky-side grid" style={{ gap: 16 }}>
          <section className="card pad" aria-labelledby="donate-h">
            <div className="row" style={{ justifyContent: 'space-between' }}>
              <h2 id="donate-h" style={{ fontSize: '1.3rem', margin: 0 }}>Fund an item</h2>
              <SimulatedTag>Simulated payment</SimulatedTag>
            </div>
            <p className="muted" style={{ fontSize: '0.9rem', margin: '6px 0 12px' }}>
              <b style={{ color: 'var(--ink)' }}>{rm(raised)}</b> of {rm(goal)} · {pct(raised, goal)}%
            </p>
            <div className={`progress ${raised >= goal ? 'done' : ''}`} role="progressbar" aria-valuenow={pct(raised, goal)} aria-valuemin={0} aria-valuemax={100} aria-label="Total funded"><span style={{ width: `${pct(raised, goal)}%` }} /></div>

            {!canDonate && (
              <Notice kind="bad" style={{ marginTop: 14 }}>This appeal is blocked. Donations are closed until an admin resolves the alert.</Notice>
            )}
            {canDonate && ev.result.payout_blocked && (
              <Notice kind="warn" style={{ marginTop: 14 }}>You can still give: funds stay in escrow until the clinic is verified.</Notice>
            )}

            {receipt ? (
              <div className="receipt" style={{ marginTop: 14 }}>
                <div className="row" style={{ gap: 8 }}><Check size={18} aria-hidden="true" style={{ color: 'var(--ok)' }} /> <b>Thank you. Recorded on the public ledger.</b></div>
                <div className="summary-line"><span>Items</span><span>{rm2(receipt.subtotal)}</span></div>
                {receipt.tipMyr > 0 && <div className="summary-line"><span>Tip to PetFinder.my</span><span>{rm2(receipt.tipMyr)}</span></div>}
                {receipt.entries.filter((e) => e.kind === 'sponsor_match').length > 0 && (
                  <div className="summary-line"><span>Sponsor match ({sponsor.name})</span><span>{rm(sumBy(receipt.entries.filter((e) => e.kind === 'sponsor_match'), (e) => e.amount_myr))}</span></div>
                )}
                <div className="summary-line"><span>Method</span><span>{receipt.method} <SimulatedTag>simulated</SimulatedTag></span></div>
                <div className="summary-line"><span>Receipt hash</span><span className="mono">{receipt.receiptHash}</span></div>
                <div className="row" style={{ marginTop: 10 }}>
                  <Link className="btn btn-secondary btn-sm" to="/ledger">View ledger</Link>
                  <button type="button" className="btn btn-ghost btn-sm" onClick={() => setReceipt(null)}>Give again</button>
                </div>
              </div>
            ) : (
              <form onSubmit={pay} aria-disabled={!canDonate}>
                <fieldset disabled={!canDonate || paying} style={{ border: 0, padding: 0, margin: '8px 0 0' }}>
                  <legend className="sr-only">Choose items and amounts</legend>
                  {c.items.map((it) => {
                    const left = Math.max(0, it.amount_myr - it.raised_myr)
                    const p = pct(it.raised_myr, it.amount_myr)
                    const v = alloc[it.id] ?? ''
                    return (
                      <div key={it.id} className="donate-item">
                        <input type="checkbox" id={`chk-${it.id}`} checked={Boolean(v)} disabled={left === 0} onChange={(e) => setAmount(it.id, e.target.checked ? Math.min(left, 50) : 0, left)} aria-label={`Fund ${it.name}`} />
                        <div>
                          <label htmlFor={`amt-${it.id}`} style={{ fontWeight: 600, display: 'block' }}>{it.name}</label>
                          <div className="muted" style={{ fontSize: '0.82rem' }}>{rm(it.raised_myr)} of {rm(it.amount_myr)} · {left === 0 ? 'fully funded' : `${rm(left)} left`}</div>
                          <div className={`progress ${p >= 100 ? 'done' : ''}`} style={{ margin: '6px 0' }} role="progressbar" aria-valuenow={p} aria-valuemin={0} aria-valuemax={100} aria-label={`${it.name} funded ${p}%`}><span style={{ width: `${p}%` }} /></div>
                          {left > 0 && (
                            <div className="amt">
                              <span className="muted">RM</span>
                              <input id={`amt-${it.id}`} type="number" inputMode="numeric" min={0} max={left} step={1} value={v} placeholder="0" onChange={(e) => setAmount(it.id, e.target.value, left)} />
                              <button type="button" className="btn btn-ghost btn-sm" onClick={() => setAmount(it.id, left, left)}>Fund all</button>
                            </div>
                          )}
                        </div>
                      </div>
                    )
                  })}

                  <div className="field" style={{ marginTop: 14 }}>
                    <span className="label">Payment method</span>
                    <div className="pay-methods" role="radiogroup" aria-label="Payment method (simulated)">
                      {METHODS.map(([m, sub]) => (
                        <label key={m}>
                          <input type="radio" name="method" value={m} checked={method === m} onChange={() => setMethod(m)} />
                          <span>{m}</span>
                          <span className="muted" style={{ fontWeight: 400, fontSize: '0.75rem' }}>{sub}</span>
                        </label>
                      ))}
                    </div>
                    <span className="hint"><Info size={12} aria-hidden="true" /> Simulated: nothing is charged. Stripe test mode (card 4242 4242 4242 4242) arrives in the next sprint.</span>
                  </div>

                  <label className="row" style={{ gap: 8, fontSize: '0.95rem' }}>
                    <input type="checkbox" checked={tip} onChange={(e) => setTip(e.target.checked)} />
                    Add a 5% tip to PetFinder.my to keep the platform free for rescuers
                  </label>

                  <div style={{ marginTop: 12 }}>
                    <div className="summary-line"><span>Items</span><span>{rm2(subtotal)}</span></div>
                    {tip && <div className="summary-line"><span>Tip (5%)</span><span>{rm2(tipMyr)}</span></div>}
                    {matchEligible && (
                      <div className="summary-line" style={{ color: 'var(--accent-2)' }}>
                        <span><HandCoins size={14} aria-hidden="true" style={{ verticalAlign: '-2px' }} /> {sponsor.name} matches 50% <SimulatedTag>simulated</SimulatedTag></span>
                        <span>+{rm(matchEstimate)}</span>
                      </div>
                    )}
                    <div className="summary-line total"><span>You pay</span><span>{rm2(subtotal + tipMyr)}</span></div>
                  </div>
                  <button type="submit" className="btn btn-primary" style={{ width: '100%', marginTop: 10 }} disabled={subtotal <= 0 || paying}>
                    {paying ? 'Processing (simulated)…' : `Pay ${rm2(subtotal + tipMyr)} · simulated`}
                  </button>
                  {matchEligible && <p className="muted" style={{ fontSize: '0.8rem', margin: '8px 0 0' }}>{sponsor.note} Sponsor is fictional.</p>}
                </fieldset>
              </form>
            )}
          </section>

          <section className="card pad" aria-labelledby="clinic-h">
            <h3 id="clinic-h" style={{ fontSize: '1.05rem' }}>Where the money goes</h3>
            {clinic ? (
              <>
                <div style={{ fontWeight: 600 }}>{clinic.name} {clinic.verified ? <span className="chip verified" style={{ marginLeft: 6 }}><BadgeCheck size={12} aria-hidden="true" /> verified</span> : <span className="chip review" style={{ marginLeft: 6 }}>not verified</span>}</div>
                <div className="muted" style={{ fontSize: '0.9rem' }}>{clinic.city}, {clinic.state} · reg. {clinic.registration} <span className="tag">fictional</span></div>
                <p className="muted" style={{ fontSize: '0.85rem', margin: '8px 0 0' }}>Payouts go to the clinic's account against this appeal's items. The rescuer never receives funds directly.</p>
              </>
            ) : <p className="muted">No clinic selected.</p>}
          </section>
        </div>
      </div>
    </>
  )
}
