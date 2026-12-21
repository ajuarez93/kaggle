import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ImagePlus, X, Star, Loader2, BadgeCheck, Trash2, Plus, ArrowRight, ArrowLeft, Cpu, LogIn, LogOut, CloudUpload } from 'lucide-react'
import api, { isRemote } from '../api/index.js'
import { isAuthError } from '../api/remote.js'
import { isSignedIn, signIn, signOut } from '../lib/auth.js'
import { evaluateCampaign, reference } from '../lib/trustEval.js'
import { analysePhoto, modelState } from '../lib/photoAnalysis.js'
import { COST_TOLERANCE, NEW_ACCOUNT_LIMITS, NEW_ACCOUNT_DAYS, PHASH_MAX_HAMMING } from '../lib/trustRules.js'
import { rm, sumBy } from '../lib/format.js'
import TrustPanel from '../components/TrustPanel.jsx'
import Notice from '../components/Notice.jsx'
import SimulatedTag from '../components/SimulatedTag.jsx'

const STEPS = ['Photos', 'Details', 'Costs', 'Clinic']
const newItem = () => ({ key: Math.random().toString(36).slice(2), procedure: '', name: '', amount_myr: '' })

/** Server PhotoAnalysis (backend/API.md) folded into the browser photo record; server values win. */
function mergeServerAnalysis(p, a) {
  const dup = a.duplicate || {}
  return {
    ...p,
    photoId: a.photoId,
    url: a.url,
    width: a.width ?? p.width,
    height: a.height ?? p.height,
    coach: a.coach === null || a.coach === undefined ? p.coach : +Number(a.coach).toFixed(2),
    p_cat: a.p_cat === null || a.p_cat === undefined ? p.p_cat : +Number(a.p_cat).toFixed(5),
    hamming: dup.hamming ?? p.hamming,
    matched: dup.matched ? dup.source?.ref || 'server' : null,
    dupMatched: Boolean(dup.matched),
    dupCampaignId: dup.source?.campaignId || null,
    uploading: false,
    uploadError: null,
  }
}

export default function CreateCampaign() {
  const nav = useNavigate()
  const signedIn = !isRemote || isSignedIn()
  const [step, setStep] = useState(0)
  const [clinics, setClinics] = useState([])
  const [procedures, setProcedures] = useState([])
  const [photoIndex, setPhotoIndex] = useState([])
  const [me, setMe] = useState(null)
  const [photos, setPhotos] = useState([]) // analysed photos
  const [pending, setPending] = useState(0)
  const [cover, setCover] = useState(null)
  const [coverManual, setCoverManual] = useState(false)
  const [form, setForm] = useState({ name: '', species: 'cat', location: '', description: '' })
  const [items, setItems] = useState([newItem()])
  const [clinicId, setClinicId] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const [, force] = useState(0)
  const fileRef = useRef(null)

  useEffect(() => {
    if (!signedIn) return undefined
    let alive = true
    Promise.all([api.listClinics(), api.listProcedures(), api.getPhotoIndex(), api.getMe()])
      .then(([k, p, idx, m]) => {
        if (!alive) return
        setClinics(k)
        setProcedures(p)
        setPhotoIndex(idx)
        setMe(m)
      })
      .catch((e) => { if (alive) setError(isAuthError(e) ? 'Your session has expired. Sign in again.' : e.message) })
    return () => { alive = false }
  }, [signedIn])

  const ranked = useMemo(() => photos.slice().sort((a, b) => (b.coach ?? -1) - (a.coach ?? -1)), [photos])
  useEffect(() => {
    if (!coverManual && ranked.length) setCover(ranked[0].file)
    if (!ranked.length) setCover(null)
  }, [ranked, coverManual])

  const draft = useMemo(() => ({
    id: 'draft', name: form.name, species: form.species, location: form.location, description: form.description,
    accountAgeDays: me?.accountAgeDays ?? 0, clinicId,
    photos: photos.map((p) => ({ file: p.file, coach: p.coach, p_cat: p.p_cat, hamming: p.hamming, matched: p.matched })),
    items: items.filter((it) => it.name || it.amount_myr).map((it, k) => ({ id: `it-${k}`, name: it.name || procedures.find((p) => p.key === it.procedure)?.label || 'Item', procedure: it.procedure || null, amount_myr: Number(it.amount_myr) || 0 })),
  }), [form, me, clinicId, photos, items, procedures])
  const ev = useMemo(() => evaluateCampaign(draft, clinics), [draft, clinics])
  const goal = sumBy(draft.items, (i) => i.amount_myr)
  const newAccount = (me?.accountAgeDays ?? 0) < NEW_ACCOUNT_DAYS
  const overCap = newAccount && goal > NEW_ACCOUNT_LIMITS.max_goal_myr
  const overCampaigns = newAccount && (me?.activeCampaigns ?? 0) >= NEW_ACCOUNT_LIMITS.max_active_campaigns

  // Remote mode: upload-url -> PUT -> analyze runs while the browser model gives the instant preview;
  // when the server answers, its coach / p_cat / duplicate values replace the browser ones.
  const uploadToServer = (file, localKey) => {
    api.uploadAndAnalyze(file)
      .then((a) => setPhotos((ps) => ps.map((p) => (p.file === localKey ? mergeServerAnalysis(p, a) : p))))
      .catch((e) => {
        const msg = isAuthError(e) ? 'session expired, sign in again' : e.message
        setPhotos((ps) => ps.map((p) => (p.file === localKey ? { ...p, uploading: false, uploadError: msg } : p)))
      })
  }
  const onFiles = async (fileList) => {
    const files = Array.from(fileList || []).filter((f) => f.type.startsWith('image/')).slice(0, 8 - photos.length)
    if (!files.length) return
    setPending((n) => n + files.length)
    for (const f of files) {
      try {
        const res = await analysePhoto(f, photoIndex)
        setPhotos((ps) => [...ps, isRemote ? { ...res, uploading: true, uploadError: null } : res])
        if (isRemote) uploadToServer(f, res.file)
      } catch (e) {
        setError(`Could not read ${f.name}: ${e.message}`)
      } finally {
        setPending((n) => n - 1)
        force((x) => x + 1)
      }
    }
  }
  const uploadsPending = photos.some((p) => p.uploading)
  const uploadsFailed = photos.some((p) => p.uploadError)
  const removePhoto = (file) => {
    setPhotos((ps) => ps.filter((p) => p.file !== file))
    if (cover === file) setCoverManual(false)
  }
  const setItem = (key, patch) => setItems((xs) => xs.map((it) => (it.key === key ? { ...it, ...patch } : it)))
  const pickProcedure = (key, procKey) => {
    const p = procedures.find((x) => x.key === procKey)
    setItem(key, { procedure: procKey, name: p ? p.label : '' })
  }

  const validStep = {
    0: photos.length > 0 && pending === 0 && (!isRemote || (!uploadsPending && !uploadsFailed && photos.every((p) => p.photoId))),
    1: form.name.trim() && form.description.trim().length >= 40 && form.location.trim(),
    2: draft.items.length > 0 && draft.items.every((i) => i.amount_myr > 0) && !overCap,
    3: Boolean(clinicId),
  }
  const allValid = Object.values(validStep).every(Boolean) && !overCampaigns

  const submit = async () => {
    if (!allValid) return
    setSubmitting(true)
    setError('')
    try {
      const items = draft.items.map(({ name, procedure, amount_myr }) => ({ name, procedure, amount_myr }))
      const coverPhoto = photos.find((p) => p.file === cover) || photos[0]
      const c = isRemote
        ? await api.createCampaign({
          // CreateCampaign from backend/API.md: ids of the uploaded photos only, never data URLs.
          name: form.name, species: form.species, location: form.location, description: form.description,
          items, clinicId, photoIds: photos.map((p) => p.photoId), cover: coverPhoto.photoId,
        })
        : await api.createCampaign({
          ...form, clinicId, cover: cover || photos[0].file, items,
          photos: photos.map(({ file, width, height, coach, p_cat, hash, hamming, matched }) => ({ file, width, height, coach, p_cat, hash, hamming, matched })),
        })
      nav(`/appeal/${c.id}`)
    } catch (e) {
      setError(isAuthError(e) ? 'Your session has expired. Sign in again to publish.' : e.message)
      setSubmitting(false)
    }
  }

  if (!signedIn) {
    return (
      <>
        <div className="eyebrow">Start an appeal</div>
        <h1>One animal, one clinic, itemised costs</h1>
        <div className="card pad" style={{ maxWidth: 560 }}>
          <p className="muted" style={{ marginTop: 0 }}>Publishing an appeal needs a rescuer account: the trust rules use your account age and your active appeals. Donors never sign in.</p>
          <button type="button" className="btn btn-primary" onClick={() => signIn('/new')}><LogIn size={16} aria-hidden="true" /> Sign in</button>
        </div>
      </>
    )
  }

  const modelNotice = modelState.status === 'failed' ? (
    <Notice kind="warn" style={{ marginBottom: 12 }}>
      <b>Photo model unavailable</b> ({modelState.error}). Photos are still checked for reuse by perceptual hash, but the photo coach and the species check are skipped. Species shows as “could not be read”.
    </Notice>
  ) : null

  return (
    <>
      <div className="eyebrow">Start an appeal</div>
      <h1>One animal, one clinic, itemised costs</h1>
      <p className="muted" style={{ maxWidth: '62ch' }}>Everything you enter is checked as you type. The panel on the right shows exactly which rule would block, review or limit your appeal, and why.</p>
      {isRemote && (
        <p className="row muted" style={{ fontSize: '0.9rem', marginTop: -8 }}>
          Signed in as <b>{me?.alias || '…'}</b>
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => signOut()}><LogOut size={14} aria-hidden="true" /> Sign out</button>
        </p>
      )}

      <div className="steps" role="tablist" aria-label="Steps">
        {STEPS.map((s, i) => (
          <button key={s} type="button" role="tab" aria-selected={step === i} aria-current={step === i ? 'step' : undefined} onClick={() => setStep(i)}>
            <span className="n" aria-hidden="true">{validStep[i] && step !== i ? '✓' : i + 1}</span>{s}
          </button>
        ))}
      </div>

      {error && <Notice kind="bad" style={{ marginBottom: 16 }}>{error}</Notice>}

      <div className="two-col">
        <div className="card pad">
          {step === 0 && (
            <section aria-labelledby="s-photos">
              <h2 id="s-photos" style={{ fontSize: '1.3rem' }}>Photos and photo coach</h2>
              <p className="muted" style={{ fontSize: '0.95rem' }}>Upload up to 8 photos. Each one is scored in your browser by the photo coach (a model trained on 9,912 PetFinder.my photos with real engagement scores, RMSE 18.3) and the best is suggested as the cover. {isRemote ? 'Each photo is also uploaded to PawTrust and re-checked on the server (coach, species, reuse against the full index); the server result replaces the preview.' : 'Nothing is uploaded to a server in this demo.'}</p>
              <div className="dropzone" onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); onFiles(e.dataTransfer.files) }}>
                <ImagePlus size={28} aria-hidden="true" style={{ margin: '0 auto 8px' }} />
                <div><label htmlFor="photo-input" className="btn btn-secondary btn-sm" style={{ cursor: 'pointer' }}>Choose photos</label> or drop them here</div>
                <input ref={fileRef} id="photo-input" type="file" accept="image/*" multiple onChange={(e) => { onFiles(e.target.files); e.target.value = '' }} />
                <div className="muted" style={{ fontSize: '0.8rem', marginTop: 8 }}>
                  <Cpu size={12} aria-hidden="true" /> On-device model: EfficientNet-B0, 8 MB, loads on first photo.
                  {modelState.status === 'loading' && <> Loading…</>}
                  {modelState.status === 'ready' && <> Ready.</>}
                </div>
              </div>
              {modelNotice && <div style={{ marginTop: 12 }}>{modelNotice}</div>}
              {pending > 0 && <p className="row muted" style={{ marginTop: 12 }}><Loader2 size={16} className="spin" aria-hidden="true" /> Analysing {pending} photo{pending > 1 ? 's' : ''}…</p>}
              {ranked.length > 0 && (
                <div className="photo-grid" role="list" aria-label="Photos ranked by the photo coach">
                  {ranked.map((p, i) => (
                    <div key={p.file} role="listitem" className={`photo-card ${cover === p.file ? 'cover-pick' : ''}`}>
                      <span className="rank" aria-label={`Rank ${i + 1}`}>{i + 1}</span>
                      <button type="button" className="remove" aria-label={`Remove ${p.name}`} onClick={() => removePhoto(p.file)}><X size={14} /></button>
                      <img src={p.file} alt={`${p.name}${cover === p.file ? ', suggested cover' : ''}`} />
                      <div className="pc-body">
                        {p.coach !== null ? (
                          <>
                            <div className="row" style={{ justifyContent: 'space-between', gap: 4 }}><span>Coach score</span><b>{Math.round(Math.max(0, Math.min(100, p.coach)))}</b></div>
                            <div className="score-bar" aria-hidden="true"><span style={{ width: `${Math.max(0, Math.min(100, p.coach))}%` }} /></div>
                            <div className="muted">{p.p_cat >= 0.5 ? 'cat' : 'dog'} {Math.round(100 * Math.max(p.p_cat, 1 - p.p_cat))}%</div>
                          </>
                        ) : <div className="muted">Not scored (model unavailable)</div>}
                        {p.dupMatched || (p.hamming !== null && p.hamming <= PHASH_MAX_HAMMING) ? <div style={{ color: 'var(--bad)', fontWeight: 600 }}>Matches a published photo</div> : <div className="muted">No reuse detected{p.hamming !== null ? ` (distance ${p.hamming})` : ''}</div>}
                        {p.uploading && <div className="row muted" style={{ gap: 4 }}><Loader2 size={12} className="spin" aria-hidden="true" /> Uploading, server check pending…</div>}
                        {p.uploadError && <div style={{ color: 'var(--bad)' }}>Upload failed: {p.uploadError}</div>}
                        {p.photoId && !p.uploadError && <div className="row muted" style={{ gap: 4 }}><CloudUpload size={12} aria-hidden="true" /> Checked on the server</div>}
                        <button type="button" className="btn btn-ghost btn-sm" style={{ justifyContent: 'flex-start', padding: '2px 6px', minHeight: 28 }} onClick={() => { setCover(p.file); setCoverManual(true) }} aria-pressed={cover === p.file}>
                          <Star size={13} aria-hidden="true" /> {cover === p.file ? 'Cover' : 'Use as cover'}
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>
          )}

          {step === 1 && (
            <section aria-labelledby="s-details">
              <h2 id="s-details" style={{ fontSize: '1.3rem' }}>Details</h2>
              <div className="field">
                <label htmlFor="f-name">Animal's name</label>
                <input id="f-name" type="text" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="e.g. Oyen" autoComplete="off" />
              </div>
              <div className="field">
                <span className="label" id="f-species-l">Species</span>
                <div className="row" role="radiogroup" aria-labelledby="f-species-l">
                  {['cat', 'dog'].map((s) => (
                    <label key={s} className="row" style={{ gap: 6 }}><input type="radio" name="species" value={s} checked={form.species === s} onChange={() => setForm({ ...form, species: s })} /> {s[0].toUpperCase() + s.slice(1)}</label>
                  ))}
                </div>
                <span className="hint">The photos are checked against this. Declaring the wrong species blocks the appeal.</span>
              </div>
              <div className="field">
                <label htmlFor="f-loc">Location</label>
                <input id="f-loc" type="text" value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} placeholder="Town, State" />
              </div>
              <div className="field">
                <label htmlFor="f-desc">What happened, and what the clinic will do</label>
                <textarea id="f-desc" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} placeholder="Where you found the animal, its condition, the vet's plan. Keep payment details out: donors pay the clinic directly." aria-describedby="f-desc-h" />
                <span className="hint" id="f-desc-h">{form.description.trim().length < 40 ? `At least 40 characters (${form.description.trim().length}).` : 'Scam-pattern score '}{form.description.trim().length >= 40 && <b>{ev.signals.text_score.toFixed(3)}</b>}{form.description.trim().length >= 40 && ' (review above 0.100). Bank accounts, e-wallet numbers and countdown pressure raise it.'}</span>
              </div>
              <div className="field">
                <label htmlFor="f-age">Demo control: your account age (days)</label>
                <input id="f-age" type="range" min={0} max={400} value={me?.accountAgeDays ?? 0} onChange={async (e) => {
                  try {
                    setMe(await api.setAccountAgeDays(e.target.value))
                  } catch (err) {
                    setError(isAuthError(err) ? 'Your session has expired. Sign in again.' : `The server did not accept the demo account age (${err.message}).`)
                  }
                }} />
                <span className="hint">{me?.accountAgeDays ?? 0} days. {isRemote ? 'Read from your account on the server; this control only works when the API runs in demo mode.' : 'There is no login in this build; in S4 this comes from the Cognito account.'} Under {NEW_ACCOUNT_DAYS} days: 1 active appeal, goal capped at {rm(NEW_ACCOUNT_LIMITS.max_goal_myr)}.</span>
              </div>
            </section>
          )}

          {step === 2 && (
            <section aria-labelledby="s-costs">
              <h2 id="s-costs" style={{ fontSize: '1.3rem' }}>Cost items</h2>
              <p className="muted" style={{ fontSize: '0.95rem' }}>Pick the procedure so donors see it against the published Malaysian range ({reference.sources ? Object.keys(reference.sources).length : 5} public sources, accessed {reference.accessed}). Items without a reference are allowed and never penalised.</p>
              {items.map((it, idx) => {
                const row = ev.signals.cost[draft.items.findIndex((d) => d.name === (it.name || procedures.find((p) => p.key === it.procedure)?.label || 'Item') && d.amount_myr === (Number(it.amount_myr) || 0))]
                return (
                  <div key={it.key} className="cost-row">
                    <div className="field">
                      <label htmlFor={`proc-${it.key}`}>Procedure</label>
                      <select id={`proc-${it.key}`} value={it.procedure} onChange={(e) => pickProcedure(it.key, e.target.value)}>
                        <option value="">Other / not listed</option>
                        {procedures.filter((p) => p.species === 'any' || p.species === form.species).map((p) => <option key={p.key} value={p.key}>{p.label}</option>)}
                      </select>
                    </div>
                    <div className="field">
                      <label htmlFor={`name-${it.key}`}>Item name</label>
                      <input id={`name-${it.key}`} type="text" value={it.name} onChange={(e) => setItem(it.key, { name: e.target.value })} placeholder="As on the vet's quote" />
                    </div>
                    <div className="field">
                      <label htmlFor={`amt-${it.key}`}>Amount (RM)</label>
                      <input id={`amt-${it.key}`} type="number" inputMode="decimal" min={0} step={1} value={it.amount_myr} onChange={(e) => setItem(it.key, { amount_myr: e.target.value })} />
                    </div>
                    <button type="button" className="btn btn-ghost btn-sm" onClick={() => setItems((xs) => (xs.length > 1 ? xs.filter((x) => x.key !== it.key) : xs))} aria-label={`Remove item ${idx + 1}`} disabled={items.length === 1}><Trash2 size={16} /></button>
                    {row && row.status !== 'no_reference' && (
                      <div className={`ref-line ${row.status === 'above_range' ? 'above' : ''}`} style={{ gridColumn: '1 / -1' }}>
                        Published range {rm(row.low)}–{rm(row.high)}{row.status === 'above_range' ? ` · above range × ${COST_TOLERANCE}: sends the appeal to review` : row.status === 'below_range' ? ' · unusually low, allowed' : ' · within range'}
                      </div>
                    )}
                    {row && row.status === 'no_reference' && it.procedure === '' && it.name && <div className="ref-line" style={{ gridColumn: '1 / -1' }}>No published reference for this item; not penalised.</div>}
                  </div>
                )
              })}
              <div className="row" style={{ justifyContent: 'space-between', marginTop: 14 }}>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => setItems((xs) => [...xs, newItem()])}><Plus size={16} aria-hidden="true" /> Add item</button>
                <span>Goal <b>{rm(goal)}</b></span>
              </div>
              {overCap && <Notice kind="warn" style={{ marginTop: 12 }}>New-account limit: the goal must stay at or under {rm(NEW_ACCOUNT_LIMITS.max_goal_myr)} until your account is {NEW_ACCOUNT_DAYS} days old.</Notice>}
            </section>
          )}

          {step === 3 && (
            <section aria-labelledby="s-clinic">
              <h2 id="s-clinic" style={{ fontSize: '1.3rem' }}>Clinic</h2>
              <p className="muted" style={{ fontSize: '0.95rem' }}>Donations are paid to the clinic against your items, never to you. A clinic that is not yet verified can still be chosen: funds wait in escrow and the appeal is marked for review. All clinics here are fictional.</p>
              <div className="grid" style={{ gap: 10 }} role="radiogroup" aria-label="Clinic">
                {clinics.map((k) => (
                  <label key={k.id} className="clinic-option">
                    <input type="radio" name="clinic" value={k.id} checked={clinicId === k.id} onChange={() => setClinicId(k.id)} />
                    <div>
                      <div className="name">{k.name} {k.verified ? <span className="chip verified" style={{ marginLeft: 4 }}><BadgeCheck size={12} aria-hidden="true" /> verified</span> : <span className="chip review" style={{ marginLeft: 4 }}>not verified</span>}</div>
                      <div className="sub">{k.city}, {k.state} · reg. {k.registration}</div>
                    </div>
                  </label>
                ))}
              </div>
              {overCampaigns && <Notice kind="warn" style={{ marginTop: 12 }}>New-account limit: you already have an active appeal. Wait until it closes or your account is {NEW_ACCOUNT_DAYS} days old.</Notice>}
              <div style={{ marginTop: 16 }} className="row">
                {isRemote
                  ? <span className="tag"><CloudUpload size={12} aria-hidden="true" /> Publishing sends the appeal to the PawTrust API; the server recomputes every signal</span>
                  : <SimulatedTag>Publishing stores the appeal in this browser only</SimulatedTag>}
              </div>
            </section>
          )}

          <hr className="divider" />
          <div className="row" style={{ justifyContent: 'space-between' }}>
            <button type="button" className="btn btn-secondary" onClick={() => setStep((s) => Math.max(0, s - 1))} disabled={step === 0}><ArrowLeft size={16} aria-hidden="true" /> Back</button>
            {step < STEPS.length - 1 ? (
              <button type="button" className="btn btn-primary" onClick={() => setStep((s) => s + 1)} disabled={!validStep[step]}>Next <ArrowRight size={16} aria-hidden="true" /></button>
            ) : (
              <button type="button" className="btn btn-primary" onClick={submit} disabled={!allValid || submitting}>{submitting ? 'Publishing…' : ev.result.status === 'blocked' ? 'Publish (will be blocked)' : ev.result.status === 'review' ? 'Publish for review' : 'Publish appeal'}</button>
            )}
          </div>
        </div>

        <div className="sticky-side">
          <TrustPanel evaluation={ev} compact modelNotice={photos.length ? modelNotice : null} />
        </div>
      </div>
    </>
  )
}
