import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ImagePlus, X, Star, Loader2, Trash2, Plus, ArrowRight, ArrowLeft, Cpu, LogIn, LogOut, CloudUpload, AlertTriangle } from 'lucide-react'
import api, { isRemote } from '../api/index.js'
import { isAuthError } from '../api/remote.js'
import { isSignedIn, signIn, signOut } from '../lib/auth.js'
import { evaluateCampaign, meanPCat, reference } from '../lib/trustEval.js'
import { analysePhoto, modelState } from '../lib/photoAnalysis.js'
import { costCheck, COST_TOLERANCE, NEW_ACCOUNT_LIMITS, NEW_ACCOUNT_DAYS, PHASH_MAX_HAMMING } from '../lib/trustRules.js'
import TrustPanel from '../components/TrustPanel.jsx'
import AppealCard from '../components/AppealCard.jsx'
import Notice from '../components/Notice.jsx'
import Button from '../components/ui/Button.jsx'
import Badge, { ClinicChip, SimulatedChip } from '../components/ui/Badge.jsx'
import { Ring } from '../components/ui/Progress.jsx'
import Field from '../components/ui/Field.jsx'
import Stepper from '../components/ui/Stepper.jsx'
import Money from '../components/ui/Money.jsx'
import { money } from '../components/ui/formatMoney.js'

const STEPS = ['Animal & photos', 'Costs & clinic', 'Review']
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
  const [photos, setPhotos] = useState([])
  const [pending, setPending] = useState(0)
  const [cover, setCover] = useState(null)
  const [coverManual, setCoverManual] = useState(false)
  const [form, setForm] = useState({ name: '', species: '', location: '', description: '' }) // species starts empty: the photos pre-select it
  const [speciesManual, setSpeciesManual] = useState(false)
  const [items, setItems] = useState([newItem()])
  const [clinicId, setClinicId] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const [over, setOver] = useState(false)
  const [touched, setTouched] = useState({})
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

  // Species the model reads from the photos (mean p_cat over photos; server values win in remote mode). Pre-selects the radio
  // until the rescuer picks one by hand; publishing with no species is blocked by validation, not by the trust rule.
  const detected = useMemo(() => { const p = meanPCat(photos); return p === null ? '' : p >= 0.5 ? 'cat' : 'dog' }, [photos])
  useEffect(() => {
    if (speciesManual) return
    setForm((f) => (f.species === detected ? f : { ...f, species: detected }))
  }, [detected, speciesManual])
  const speciesAuto = Boolean(form.species) && !speciesManual

  const procFor = (it) => procedures.find((p) => p.key === it.procedure)
  const draft = useMemo(() => ({
    id: 'draft', name: form.name, species: form.species, location: form.location, description: form.description,
    accountAgeDays: me?.accountAgeDays ?? 0, clinicId, rescuerAlias: me?.alias || 'you', createdAt: null,
    photos: photos.map((p) => ({ file: p.file, coach: p.coach, p_cat: p.p_cat, hamming: p.hamming, matched: p.matched })),
    items: items.filter((it) => it.name || it.amount_myr).map((it, k) => ({ id: `it-${k}`, name: it.name || procFor(it)?.label || 'Item', procedure: it.procedure || null, amount_myr: Number(it.amount_myr) || 0, raised_myr: 0 })),
    cover,
    // eslint-disable-next-line react-hooks/exhaustive-deps -- procFor only reads `procedures`, already listed
  }), [form, me, clinicId, photos, items, procedures, cover])
  const ev = useMemo(() => evaluateCampaign(draft, clinics), [draft, clinics])
  const goal = draft.items.reduce((s, i) => s + i.amount_myr, 0)
  const newAccount = (me?.accountAgeDays ?? 0) < NEW_ACCOUNT_DAYS
  const overCap = newAccount && goal > NEW_ACCOUNT_LIMITS.max_goal_myr
  const overCampaigns = newAccount && (me?.activeCampaigns ?? 0) >= NEW_ACCOUNT_LIMITS.max_active_campaigns
  const clinic = clinics.find((k) => k.id === clinicId)

  // Remote mode: upload-url -> PUT -> analyze runs while the browser model gives the instant preview.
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
  /** Autocomplete: when the typed name equals a procedure label, the row gets its key (and the range check). */
  const typeItem = (key, value) => {
    const p = procedures.find((x) => x.label.toLowerCase() === value.trim().toLowerCase() && (x.species === 'any' || x.species === form.species))
    setItem(key, { name: value, procedure: p ? p.key : '' })
  }

  const descLen = form.description.trim().length
  const valid = [
    photos.length > 0 && pending === 0 && (!isRemote || (!uploadsPending && !uploadsFailed && photos.every((p) => p.photoId))) && form.name.trim() && form.species && form.location.trim() && descLen >= 40,
    draft.items.length > 0 && draft.items.every((i) => i.amount_myr > 0 && i.name) && !overCap && Boolean(clinicId),
    true,
  ].map(Boolean)
  const allValid = valid[0] && valid[1] && !overCampaigns
  const fieldError = (k, cond, msg) => (touched[k] && cond ? msg : undefined)

  const submit = async () => {
    if (!allValid) return
    setSubmitting(true)
    setError('')
    try {
      const its = draft.items.map(({ name, procedure, amount_myr }) => ({ name, procedure, amount_myr }))
      const coverPhoto = photos.find((p) => p.file === cover) || photos[0]
      const c = isRemote
        ? await api.createCampaign({ name: form.name, species: form.species, location: form.location, description: form.description, items: its, clinicId, photoIds: photos.map((p) => p.photoId), cover: coverPhoto.photoId })
        : await api.createCampaign({ ...form, clinicId, cover: cover || photos[0].file, items: its, photos: photos.map(({ file, width, height, coach, p_cat, hash, hamming, matched }) => ({ file, width, height, coach, p_cat, hash, hamming, matched })) })
      nav(`/appeal/${c.id}`)
    } catch (e) {
      setError(isAuthError(e) ? 'Your session has expired. Sign in again to publish.' : e.message)
      setSubmitting(false)
    }
  }

  if (!signedIn) {
    return (
      <>
        <span className="eyebrow">Start an appeal</span>
        <h1>One animal, one clinic, itemised costs</h1>
        <div className="card pad gate">
          <p className="muted" style={{ marginTop: 0 }}>Publishing an appeal needs a rescuer account: the trust rules use your account age and your active appeals. Donors never sign in.</p>
          <p className="sec faint">Sign-in uses Amazon Cognito: email and password on the hosted page, then you come back here with a session token.</p>
          <Button icon={<LogIn size={16} aria-hidden="true" />} onClick={() => signIn('/new')}>Sign in</Button>
        </div>
      </>
    )
  }

  const modelNotice = modelState.status === 'failed' ? (
    <Notice kind="warn" style={{ marginBottom: 12 }}>
      <b>Photo model unavailable</b> ({modelState.error}). Photos are still checked for reuse by perceptual hash, but the photo coach and the species check are skipped.
    </Notice>
  ) : null

  return (
    <>
      <div className="page-head">
        <div>
          <span className="eyebrow">Start an appeal</span>
          <h1>One animal, one clinic, itemised costs</h1>
          <p className="lede">Everything you enter is checked as you type. The panel shows which rule would block, review or limit your appeal, and why.</p>
        </div>
        {isRemote && (
          <div className="row sec muted">Signed in as <b>{me?.alias || '…'}</b><Button variant="ghost" size="sm" icon={<LogOut size={14} aria-hidden="true" />} onClick={() => signOut()}>Sign out</Button></div>
        )}
      </div>

      <Stepper steps={STEPS} current={step} done={valid} onGo={setStep} canGo={(i) => i <= step || valid.slice(0, i).every(Boolean)} />
      {error && <Notice kind="bad" style={{ marginBottom: 16 }}>{error}</Notice>}

      <div className="create-grid">
        <div className="card pad">
          {step === 0 && (
            <section aria-labelledby="s-photos">
              <h2 id="s-photos" style={{ fontSize: '1.5rem' }}>Photos</h2>
              <p className="muted sec">Up to 8 photos. Each is scored in your browser by the photo coach (trained on 9,912 PetFinder.my photos with real engagement) and the best is suggested as the cover. {isRemote ? 'Each photo is also uploaded and re-checked on the server; the server result replaces the preview.' : 'Nothing leaves this browser in the demo.'}</p>
              <div className={`dropzone ${over ? 'over' : ''}`} onDragOver={(e) => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)} onDrop={(e) => { e.preventDefault(); setOver(false); onFiles(e.dataTransfer.files) }}>
                <ImagePlus size={28} aria-hidden="true" style={{ margin: '0 auto 8px' }} />
                <div><label htmlFor="photo-input" className="btn btn-secondary btn-sm" style={{ cursor: 'pointer' }}>Choose photos</label> or drop them here</div>
                <input ref={fileRef} id="photo-input" type="file" accept="image/*" multiple onChange={(e) => { onFiles(e.target.files); e.target.value = '' }} />
                <div className="faint" style={{ fontSize: '0.75rem', marginTop: 8 }}>
                  <Cpu size={12} aria-hidden="true" style={{ verticalAlign: '-2px' }} /> On-device model: EfficientNet-B0, 8 MB, loads on first photo.
                  {modelState.status === 'loading' && ' Loading…'}
                  {modelState.status === 'ready' && ' Ready.'}
                </div>
              </div>
              {modelNotice && <div className="mt-16">{modelNotice}</div>}
              {pending > 0 && <p className="row muted mt-16" style={{ gap: 6 }}><Loader2 size={16} className="spin" aria-hidden="true" /> Analysing {pending} photo{pending > 1 ? 's' : ''}…</p>}
              {ranked.length > 0 && (
                <div className="photo-grid" role="list" aria-label="Photos ranked by the photo coach">
                  {ranked.map((p, i) => {
                    const dup = p.dupMatched || (p.hamming !== null && p.hamming <= PHASH_MAX_HAMMING)
                    const isCover = cover === p.file
                    const species = p.p_cat === null ? null : p.p_cat >= 0.5 ? 'cat' : 'dog'
                    return (
                      <div key={p.file} role="listitem" className={`tile ${isCover ? 'cover-pick' : ''}`}>
                        <div className="img">
                          <img src={p.file} alt={`${p.name}${isCover ? ', suggested cover' : ''}`} />
                          <span className="rank" aria-label={`Rank ${i + 1}`}>{i + 1}</span>
                          <button type="button" className="remove" aria-label={`Remove ${p.name}`} onClick={() => removePhoto(p.file)}><X size={14} aria-hidden="true" /></button>
                          {p.uploading && <div className="skeleton" role="status">Checking on the server…</div>}
                          {dup && <div className="dup" role="alert"><AlertTriangle size={14} aria-hidden="true" /> Matches a published photo</div>}
                        </div>
                        <div className="tb">
                          <div className="score">
                            {p.coach !== null ? <Ring value={p.coach} label="Coach score" /> : <span className="faint">Not scored</span>}
                            {species ? <Badge tone="neutral" size="micro">{species} {Math.round(100 * Math.max(p.p_cat, 1 - p.p_cat))}%</Badge> : <Badge tone="outline" size="micro">species unread</Badge>}
                          </div>
                          {!dup && <span className="faint">No reuse{p.hamming !== null ? ` · distance ${p.hamming}` : ''}</span>}
                          {p.uploadError && <span style={{ color: 'var(--red)' }}>Upload failed: {p.uploadError}</span>}
                          {p.photoId && !p.uploadError && <span className="faint row" style={{ gap: 4 }}><CloudUpload size={12} aria-hidden="true" /> Checked on the server</span>}
                          <Button variant="ghost" size="sm" icon={<Star size={13} aria-hidden="true" />} onClick={() => { setCover(p.file); setCoverManual(true) }} aria-pressed={isCover}>{isCover ? 'Cover' : 'Use as cover'}</Button>
                        </div>
                      </div>
                    )
                  })}
                </div>
              )}

              <hr className="divider" />
              <h2 style={{ fontSize: '1.5rem' }}>The animal</h2>
              <div className="grid" style={{ gap: 16 }}>
                <Field id="f-name" label="Animal's name" error={fieldError('name', !form.name.trim(), 'Give the animal a name.')}>
                  {(p) => <input {...p} type="text" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} onBlur={() => setTouched({ ...touched, name: true })} placeholder="e.g. Oyen" autoComplete="off" />}
                </Field>
                <div className="field">
                  <span className="label-text" id="f-species-l">Species</span>
                  <div className="row" role="radiogroup" aria-labelledby="f-species-l">
                    {['cat', 'dog'].map((s) => (
                      <label key={s} className="check" htmlFor={`sp-${s}`}><input id={`sp-${s}`} type="radio" name="species" value={s} checked={form.species === s} onChange={() => { setSpeciesManual(true); setForm({ ...form, species: s }) }} onBlur={() => setTouched({ ...touched, species: true })} aria-describedby="f-species-h" /> {s[0].toUpperCase() + s.slice(1)}</label>
                    ))}
                  </div>
                  <span className="help" id="f-species-h">{speciesAuto ? 'Detected from the photos, change if wrong.' : 'The photos are checked against this. Declaring the wrong species blocks the appeal.'}</span>
                  {fieldError('species', !form.species, 'Choose the species.') && <span className="error" role="alert">Choose the species.</span>}
                </div>
                <Field id="f-loc" label="Location" error={fieldError('location', !form.location.trim(), 'Town and state help donors nearby.')}>
                  {(p) => <input {...p} type="text" value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} onBlur={() => setTouched({ ...touched, location: true })} placeholder="Town, State" />}
                </Field>
                <Field
                  id="f-desc"
                  label="What happened, and what the clinic will do"
                  help={descLen < 40 ? `At least 40 characters (${descLen}).` : `Scam-pattern score ${ev.signals.text_score.toFixed(3)} (review above 0.100). Bank accounts, e-wallet numbers and countdown pressure raise it.`}
                  error={fieldError('description', descLen < 40, 'Write at least 40 characters.')}
                >
                  {(p) => <textarea {...p} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} onBlur={() => setTouched({ ...touched, description: true })} placeholder="Where you found the animal, its condition, the vet's plan. Keep payment details out: donors pay the clinic directly." />}
                </Field>
                <Field id="f-age" label="Demo control: your account age (days)" help={`${me?.accountAgeDays ?? 0} days. ${isRemote ? 'Read from your account on the server; this control only works when the API runs in demo mode.' : 'No login in this build; against the API it comes from the Cognito account.'} Under ${NEW_ACCOUNT_DAYS} days: 1 active appeal, goal capped at ${money(NEW_ACCOUNT_LIMITS.max_goal_myr)}.`}>
                  {(p) => <input {...p} type="range" min={0} max={400} value={me?.accountAgeDays ?? 0} onChange={async (e) => {
                    try {
                      setMe(await api.setAccountAgeDays(e.target.value))
                    } catch (err) {
                      setError(isAuthError(err) ? 'Your session has expired. Sign in again.' : `The server did not accept the demo account age (${err.message}).`)
                    }
                  }} />}
                </Field>
              </div>
            </section>
          )}

          {step === 1 && (
            <section aria-labelledby="s-costs">
              <h2 id="s-costs" style={{ fontSize: '1.5rem' }}>Cost items</h2>
              <p className="muted sec">Type the procedure as on the vet's quote; known procedures are checked against the published Malaysian range ({reference.sources ? Object.keys(reference.sources).length : 5} public sources, accessed {reference.accessed}). Items without a reference are allowed and never penalised.</p>
              <datalist id="proc-list">
                {procedures.filter((p) => p.species === 'any' || p.species === form.species).map((p) => <option key={p.key} value={p.label} />)}
              </datalist>
              <table className="items-table">
                <thead><tr><th style={{ width: '60%' }}>Item</th><th>Amount</th><th><span className="sr-only">Remove</span></th></tr></thead>
                <tbody>
                  {items.map((it, idx) => {
                    const check = it.procedure ? costCheck([{ name: it.name, procedure: it.procedure, amount_myr: Number(it.amount_myr) || 0 }], form.species, reference)[0] : null
                    const hint = check && check.status !== 'no_reference'
                      ? check.status === 'above_range' ? `Above the published range ${money(check.low)}–${money(check.high)} × ${COST_TOLERANCE}: sends the appeal to review` : check.status === 'below_range' ? `Unusually low for ${money(check.low)}–${money(check.high)}; allowed` : `Within the published range ${money(check.low)}–${money(check.high)}`
                      : it.name ? 'No published reference for this item; not penalised' : ''
                    const cls = check?.status === 'above_range' ? 'above' : check?.status === 'ok' ? 'ok' : ''
                    return [
                      <tr key={it.key} className="item-row">
                        <td>
                          <Field id={`name-${it.key}`} label={`Item ${idx + 1}`} hideLabel>
                            {(p) => <input {...p} type="text" list="proc-list" value={it.name} onChange={(e) => typeItem(it.key, e.target.value)} placeholder="Procedure or item, e.g. Spay (female cat)" autoComplete="off" />}
                          </Field>
                        </td>
                        <td style={{ minWidth: 150 }}>
                          <Field id={`amt-${it.key}`} label={`Amount of item ${idx + 1}`} hideLabel prefix="RM">
                            {(p) => <input {...p} type="number" inputMode="decimal" min={0} step={1} value={it.amount_myr} onChange={(e) => setItem(it.key, { amount_myr: e.target.value })} placeholder="0" />}
                          </Field>
                        </td>
                        <td><Button variant="ghost" size="sm" className="btn-icon" onClick={() => setItems((xs) => (xs.length > 1 ? xs.filter((x) => x.key !== it.key) : xs))} aria-label={`Remove item ${idx + 1}`} disabled={items.length === 1} icon={<Trash2 size={16} aria-hidden="true" />} /></td>
                      </tr>,
                      hint ? <tr key={`${it.key}-h`} className={`hint-row ${cls}`}><td colSpan={3}>{hint}</td></tr> : null,
                    ]
                  })}
                </tbody>
              </table>
              <div className="row between mt-16">
                <Button variant="secondary" size="sm" icon={<Plus size={16} aria-hidden="true" />} onClick={() => setItems((xs) => [...xs, newItem()])}>Add item</Button>
                <span>Goal <b><Money value={goal} /></b></span>
              </div>
              {overCap && <Notice kind="warn" style={{ marginTop: 12 }}>New-account limit: the goal must stay at or under {money(NEW_ACCOUNT_LIMITS.max_goal_myr)} until your account is {NEW_ACCOUNT_DAYS} days old.</Notice>}

              <hr className="divider" />
              <h2 style={{ fontSize: '1.5rem' }}>Clinic</h2>
              <p className="muted sec">Donations are paid to the clinic against your items, never to you. An unverified clinic can still be chosen: funds wait in escrow and the appeal is marked for review. All clinics here are fictional.</p>
              <Field id="f-clinic" label="Clinic" help={clinic ? `${clinic.city}, ${clinic.state} · reg. ${clinic.registration}` : 'Pick the clinic that will treat the animal.'}>
                {(p) => (
                  <select {...p} value={clinicId} onChange={(e) => setClinicId(e.target.value)}>
                    <option value="">Choose a clinic</option>
                    {clinics.map((k) => <option key={k.id} value={k.id}>{k.name}{k.verified ? '' : ' (not verified)'}</option>)}
                  </select>
                )}
              </Field>
              {clinic && <div className="row mt-8"><ClinicChip verified={clinic.verified} /></div>}
              {overCampaigns && <Notice kind="warn" style={{ marginTop: 12 }}>New-account limit: you already have an active appeal. Wait until it closes or your account is {NEW_ACCOUNT_DAYS} days old.</Notice>}
            </section>
          )}

          {step === 2 && (
            <section aria-labelledby="s-review">
              <h2 id="s-review" style={{ fontSize: '1.5rem' }}>Review</h2>
              <p className="muted sec">This is the card donors will see on the home page; the panel beside it is the trust panel of the appeal page.</p>
              <div className="preview-card">
                <AppealCard campaign={{ ...draft, id: 'preview' }} status={ev.result.status} clinic={clinic} preview coverUrl={cover || photos[0]?.file} />
              </div>
              <hr className="divider" />
              <div className="receipt-lines">
                {draft.items.map((i) => <div key={i.id} className="summary-line"><span>{i.name}</span><Money value={i.amount_myr} /></div>)}
                <div className="summary-line total"><span>Goal</span><Money value={goal} /></div>
              </div>
              <div className="row mt-16">
                {isRemote
                  ? <span className="tag"><CloudUpload size={12} aria-hidden="true" /> Publishing sends the appeal to the PawTrust API; the server recomputes every signal</span>
                  : <SimulatedChip size="micro">Publishing stores the appeal in this browser only</SimulatedChip>}
              </div>
            </section>
          )}

          <hr className="divider" />
          <div className="row between">
            <Button variant="secondary" icon={<ArrowLeft size={16} aria-hidden="true" />} onClick={() => setStep((s) => Math.max(0, s - 1))} disabled={step === 0}>Back</Button>
            {step < STEPS.length - 1 ? (
              <Button onClick={() => { setTouched({ name: true, species: true, location: true, description: true }); if (valid[step]) setStep((s) => s + 1) }} disabled={!valid[step] && step !== 0}>Next <ArrowRight size={16} aria-hidden="true" /></Button>
            ) : (
              <Button onClick={submit} disabled={!allValid} loading={submitting}>{ev.result.status === 'blocked' ? 'Publish (will be blocked)' : ev.result.status === 'review' ? 'Publish for review' : 'Publish appeal'}</Button>
            )}
          </div>
        </div>

        <div className="side">
          <TrustPanel evaluation={ev} compact modelNotice={photos.length ? modelNotice : null} />
        </div>
      </div>
    </>
  )
}
