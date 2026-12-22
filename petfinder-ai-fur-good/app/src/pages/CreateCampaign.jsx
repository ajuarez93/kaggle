import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ImagePlus, X, Star, Loader2, Trash2, Plus, ArrowRight, ArrowLeft, Cpu, LogIn, LogOut, CloudUpload, AlertTriangle } from 'lucide-react'
import api, { isRemote } from '../api/index.js'
import { isAuthError } from '../api/remote.js'
import { isSignedIn, signIn, signOut } from '../lib/auth.js'
import { evaluateCampaign, meanPCat, reference } from '../lib/trustEval.js'
import { analysePhoto, modelState } from '../lib/photoAnalysis.js'
import { costCheck, COST_TOLERANCE, NEW_ACCOUNT_LIMITS, NEW_ACCOUNT_DAYS, PHASH_MAX_HAMMING } from '../lib/trustRules.js'
import { useT } from '../i18n/index.js'
import TrustPanel from '../components/TrustPanel.jsx'
import AppealCard from '../components/AppealCard.jsx'
import Notice from '../components/Notice.jsx'
import Button from '../components/ui/Button.jsx'
import Badge, { ClinicChip, SimulatedChip } from '../components/ui/Badge.jsx'
import { Ring } from '../components/ui/Progress.jsx'
import Field from '../components/ui/Field.jsx'
import Stepper from '../components/ui/Stepper.jsx'
import Money from '../components/ui/Money.jsx'

const STEP_KEYS = ['create.step.photos', 'create.step.costs', 'create.step.review']
const newItem = () => ({ key: Math.random().toString(36).slice(2), procedure: '', name: '', amount_myr: '' })
const cap = (s) => s[0].toUpperCase() + s.slice(1)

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
  const { t, money } = useT()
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
  const STEPS = STEP_KEYS.map((k) => t(k))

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
      .catch((e) => { if (alive) setError(isAuthError(e) ? t('create.sessionExpired') : e.message) })
    return () => { alive = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `t` only labels the error message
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
    accountAgeDays: me?.accountAgeDays ?? 0, clinicId, rescuerAlias: me?.alias || t('common.you'), createdAt: null,
    photos: photos.map((p) => ({ file: p.file, coach: p.coach, p_cat: p.p_cat, hamming: p.hamming, matched: p.matched })),
    items: items.filter((it) => it.name || it.amount_myr).map((it, k) => ({ id: `it-${k}`, name: it.name || procFor(it)?.label || t('create.item'), procedure: it.procedure || null, amount_myr: Number(it.amount_myr) || 0, raised_myr: 0 })),
    cover,
    // eslint-disable-next-line react-hooks/exhaustive-deps -- procFor only reads `procedures`, already listed
  }), [form, me, clinicId, photos, items, procedures, cover, t])
  const ev = useMemo(() => evaluateCampaign(draft, clinics, t), [draft, clinics, t])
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
        const msg = isAuthError(e) ? t('create.sessionExpiredShort') : e.message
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
        setError(t('create.readFail', { name: f.name, error: e.message }))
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
      setError(isAuthError(e) ? t('create.sessionExpiredPublish') : e.message)
      setSubmitting(false)
    }
  }

  if (!signedIn) {
    return (
      <>
        <span className="eyebrow">{t('create.eyebrow')}</span>
        <h1>{t('create.title')}</h1>
        <div className="card pad gate">
          <p className="muted" style={{ marginTop: 0 }}>{t('create.gate1')}</p>
          <p className="sec faint">{t('create.gate2')}</p>
          <Button icon={<LogIn size={16} aria-hidden="true" />} onClick={() => signIn('/new')}>{t('common.signIn')}</Button>
        </div>
      </>
    )
  }

  const modelNotice = modelState.status === 'failed' ? (
    <Notice kind="warn" style={{ marginBottom: 12 }}>
      <b>{t('create.modelUnavailable')}</b> ({modelState.error}). {t('create.modelBody')}
    </Notice>
  ) : null

  return (
    <>
      <div className="page-head">
        <div>
          <span className="eyebrow">{t('create.eyebrow')}</span>
          <h1>{t('create.title')}</h1>
          <p className="lede">{t('create.lede')}</p>
        </div>
        {isRemote && (
          <div className="row sec muted">{t('create.signedAs')} <b>{me?.alias || '…'}</b><Button variant="ghost" size="sm" icon={<LogOut size={14} aria-hidden="true" />} onClick={() => signOut()}>{t('common.signOut')}</Button></div>
        )}
      </div>

      <Stepper steps={STEPS} current={step} done={valid} onGo={setStep} canGo={(i) => i <= step || valid.slice(0, i).every(Boolean)} />
      {error && <Notice kind="bad" style={{ marginBottom: 16 }}>{error}</Notice>}

      <div className="create-grid">
        <div className="card pad">
          {step === 0 && (
            <section aria-labelledby="s-photos">
              <h2 id="s-photos" style={{ fontSize: '1.5rem' }}>{t('create.photos')}</h2>
              <p className="muted sec">{t('create.photosHelp')} {isRemote ? t('create.photosRemote') : t('create.photosMock')}</p>
              <div className={`dropzone ${over ? 'over' : ''}`} onDragOver={(e) => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)} onDrop={(e) => { e.preventDefault(); setOver(false); onFiles(e.dataTransfer.files) }}>
                <ImagePlus size={28} aria-hidden="true" style={{ margin: '0 auto 8px' }} />
                <div><label htmlFor="photo-input" className="btn btn-secondary btn-sm" style={{ cursor: 'pointer' }}>{t('create.choose')}</label> {t('create.orDrop')}</div>
                <input ref={fileRef} id="photo-input" type="file" accept="image/*" multiple onChange={(e) => { onFiles(e.target.files); e.target.value = '' }} />
                <div className="faint" style={{ fontSize: '0.75rem', marginTop: 8 }}>
                  <Cpu size={12} aria-hidden="true" style={{ verticalAlign: '-2px' }} /> {t('create.model')}
                  {modelState.status === 'loading' && t('create.modelLoading')}
                  {modelState.status === 'ready' && t('create.modelReady')}
                </div>
              </div>
              {modelNotice && <div className="mt-16">{modelNotice}</div>}
              {pending > 0 && <p className="row muted mt-16" style={{ gap: 6 }}><Loader2 size={16} className="spin" aria-hidden="true" /> {t('create.analysing', { n: pending })}</p>}
              {ranked.length > 0 && (
                <div className="photo-grid" role="list" aria-label={t('create.rankedLabel')}>
                  {ranked.map((p, i) => {
                    const dup = p.dupMatched || (p.hamming !== null && p.hamming <= PHASH_MAX_HAMMING)
                    const isCover = cover === p.file
                    const species = p.p_cat === null ? null : p.p_cat >= 0.5 ? 'cat' : 'dog'
                    return (
                      <div key={p.file} role="listitem" className={`tile ${isCover ? 'cover-pick' : ''}`}>
                        <div className="img">
                          <img src={p.file} alt={`${p.name}${isCover ? t('create.suggestedCover') : ''}`} />
                          <span className="rank" aria-label={t('create.rank', { n: i + 1 })}>{i + 1}</span>
                          <button type="button" className="remove" aria-label={t('create.remove', { name: p.name })} onClick={() => removePhoto(p.file)}><X size={14} aria-hidden="true" /></button>
                          {p.uploading && <div className="skeleton" role="status">{t('create.checkingServer')}</div>}
                          {dup && <div className="dup" role="alert"><AlertTriangle size={14} aria-hidden="true" /> {t('create.dup')}</div>}
                        </div>
                        <div className="tb">
                          <div className="score">
                            {p.coach !== null ? <Ring value={p.coach} label={t('create.coachScore')} /> : <span className="faint">{t('create.notScored')}</span>}
                            {species ? <Badge tone="neutral" size="micro">{t(`species.${species}`)} {Math.round(100 * Math.max(p.p_cat, 1 - p.p_cat))}%</Badge> : <Badge tone="outline" size="micro">{t('create.speciesUnread')}</Badge>}
                          </div>
                          {!dup && <span className="faint">{t('create.noReuse')}{p.hamming !== null ? t('create.distance', { d: p.hamming }) : ''}</span>}
                          {p.uploadError && <span style={{ color: 'var(--red)' }}>{t('create.uploadFailed', { error: p.uploadError })}</span>}
                          {p.photoId && !p.uploadError && <span className="faint row" style={{ gap: 4 }}><CloudUpload size={12} aria-hidden="true" /> {t('create.checkedServer')}</span>}
                          <Button variant="ghost" size="sm" icon={<Star size={13} aria-hidden="true" />} onClick={() => { setCover(p.file); setCoverManual(true) }} aria-pressed={isCover}>{isCover ? t('create.cover') : t('create.useCover')}</Button>
                        </div>
                      </div>
                    )
                  })}
                </div>
              )}

              <hr className="divider" />
              <h2 style={{ fontSize: '1.5rem' }}>{t('create.animal')}</h2>
              <div className="grid" style={{ gap: 16 }}>
                <Field id="f-name" label={t('create.name')} error={fieldError('name', !form.name.trim(), t('create.nameErr'))}>
                  {(p) => <input {...p} type="text" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} onBlur={() => setTouched({ ...touched, name: true })} placeholder={t('create.namePh')} autoComplete="off" />}
                </Field>
                <div className="field">
                  <span className="label-text" id="f-species-l">{t('create.species')}</span>
                  <div className="row" role="radiogroup" aria-labelledby="f-species-l">
                    {['cat', 'dog'].map((s) => (
                      <label key={s} className="check" htmlFor={`sp-${s}`}><input id={`sp-${s}`} type="radio" name="species" value={s} checked={form.species === s} onChange={() => { setSpeciesManual(true); setForm({ ...form, species: s }) }} onBlur={() => setTouched({ ...touched, species: true })} aria-describedby="f-species-h" /> {cap(t(`species.${s}`))}</label>
                    ))}
                  </div>
                  <span className="help" id="f-species-h">{speciesAuto ? t('create.speciesAuto') : t('create.speciesHelp')}</span>
                  {fieldError('species', !form.species, t('create.speciesErr')) && <span className="error" role="alert">{t('create.speciesErr')}</span>}
                </div>
                <Field id="f-loc" label={t('create.location')} error={fieldError('location', !form.location.trim(), t('create.locationErr'))}>
                  {(p) => <input {...p} type="text" value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} onBlur={() => setTouched({ ...touched, location: true })} placeholder={t('create.locationPh')} />}
                </Field>
                <Field
                  id="f-desc"
                  label={t('create.desc')}
                  help={descLen < 40 ? t('create.descMin', { n: descLen }) : t('create.descScore', { score: ev.signals.text_score.toFixed(3) })}
                  error={fieldError('description', descLen < 40, t('create.descErr'))}
                >
                  {(p) => <textarea {...p} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} onBlur={() => setTouched({ ...touched, description: true })} placeholder={t('create.descPh')} />}
                </Field>
                <Field id="f-age" label={t('create.age')} help={t('create.ageHelp', { d: me?.accountAgeDays ?? 0, mode: isRemote ? t('create.ageRemote') : t('create.ageMock'), min: NEW_ACCOUNT_DAYS, cap: money(NEW_ACCOUNT_LIMITS.max_goal_myr) })}>
                  {(p) => <input {...p} type="range" min={0} max={400} value={me?.accountAgeDays ?? 0} onChange={async (e) => {
                    try {
                      setMe(await api.setAccountAgeDays(e.target.value))
                    } catch (err) {
                      setError(isAuthError(err) ? t('create.sessionExpired') : t('create.ageErr', { error: err.message }))
                    }
                  }} />}
                </Field>
              </div>
            </section>
          )}

          {step === 1 && (
            <section aria-labelledby="s-costs">
              <h2 id="s-costs" style={{ fontSize: '1.5rem' }}>{t('create.costs')}</h2>
              <p className="muted sec">{t('create.costsHelp', { n: reference.sources ? Object.keys(reference.sources).length : 5, date: reference.accessed })}</p>
              <datalist id="proc-list">
                {procedures.filter((p) => p.species === 'any' || p.species === form.species).map((p) => <option key={p.key} value={p.label} />)}
              </datalist>
              <table className="items-table">
                <thead><tr><th style={{ width: '60%' }}>{t('create.item')}</th><th>{t('common.amount')}</th><th><span className="sr-only">{t('create.removeCol')}</span></th></tr></thead>
                <tbody>
                  {items.map((it, idx) => {
                    const check = it.procedure ? costCheck([{ name: it.name, procedure: it.procedure, amount_myr: Number(it.amount_myr) || 0 }], form.species, reference)[0] : null
                    const range = check ? { low: money(check.low), high: money(check.high) } : null
                    const hint = check && check.status !== 'no_reference'
                      ? check.status === 'above_range' ? t('create.hintAbove', { ...range, tol: COST_TOLERANCE }) : check.status === 'below_range' ? t('create.hintLow', range) : t('create.hintWithin', range)
                      : it.name ? t('create.hintNoRef') : ''
                    const cls = check?.status === 'above_range' ? 'above' : check?.status === 'ok' ? 'ok' : ''
                    return [
                      <tr key={it.key} className="item-row">
                        <td>
                          <Field id={`name-${it.key}`} label={t('create.itemN', { n: idx + 1 })} hideLabel>
                            {(p) => <input {...p} type="text" list="proc-list" value={it.name} onChange={(e) => typeItem(it.key, e.target.value)} placeholder={t('create.itemPh')} autoComplete="off" />}
                          </Field>
                        </td>
                        <td style={{ minWidth: 150 }}>
                          <Field id={`amt-${it.key}`} label={t('create.amountN', { n: idx + 1 })} hideLabel prefix="RM">
                            {(p) => <input {...p} type="number" inputMode="decimal" min={0} step={1} value={it.amount_myr} onChange={(e) => setItem(it.key, { amount_myr: e.target.value })} placeholder="0" />}
                          </Field>
                        </td>
                        <td><Button variant="ghost" size="sm" className="btn-icon" onClick={() => setItems((xs) => (xs.length > 1 ? xs.filter((x) => x.key !== it.key) : xs))} aria-label={t('create.removeN', { n: idx + 1 })} disabled={items.length === 1} icon={<Trash2 size={16} aria-hidden="true" />} /></td>
                      </tr>,
                      hint ? <tr key={`${it.key}-h`} className={`hint-row ${cls}`}><td colSpan={3}>{hint}</td></tr> : null,
                    ]
                  })}
                </tbody>
              </table>
              <div className="row between mt-16">
                <Button variant="secondary" size="sm" icon={<Plus size={16} aria-hidden="true" />} onClick={() => setItems((xs) => [...xs, newItem()])}>{t('create.addItem')}</Button>
                <span>{t('common.goal')} <b><Money value={goal} /></b></span>
              </div>
              {overCap && <Notice kind="warn" style={{ marginTop: 12 }}>{t('create.overCap', { cap: money(NEW_ACCOUNT_LIMITS.max_goal_myr), min: NEW_ACCOUNT_DAYS })}</Notice>}

              <hr className="divider" />
              <h2 style={{ fontSize: '1.5rem' }}>{t('create.clinic')}</h2>
              <p className="muted sec">{t('create.clinicHelp')}</p>
              <Field id="f-clinic" label={t('create.clinic')} help={clinic ? t('create.clinicMeta', { city: clinic.city, state: clinic.state, reg: clinic.registration }) : t('create.pickClinic')}>
                {(p) => (
                  <select {...p} value={clinicId} onChange={(e) => setClinicId(e.target.value)}>
                    <option value="">{t('create.chooseClinic')}</option>
                    {clinics.map((k) => <option key={k.id} value={k.id}>{k.name}{k.verified ? '' : t('create.notVerifiedOpt')}</option>)}
                  </select>
                )}
              </Field>
              {clinic && <div className="row mt-8"><ClinicChip verified={clinic.verified} /></div>}
              {overCampaigns && <Notice kind="warn" style={{ marginTop: 12 }}>{t('create.overCampaigns', { min: NEW_ACCOUNT_DAYS })}</Notice>}
            </section>
          )}

          {step === 2 && (
            <section aria-labelledby="s-review">
              <h2 id="s-review" style={{ fontSize: '1.5rem' }}>{t('create.review')}</h2>
              <p className="muted sec">{t('create.reviewHelp')}</p>
              <div className="preview-card">
                <AppealCard campaign={{ ...draft, id: 'preview' }} status={ev.result.status} clinic={clinic} preview coverUrl={cover || photos[0]?.file} />
              </div>
              <hr className="divider" />
              <div className="receipt-lines">
                {draft.items.map((i) => <div key={i.id} className="summary-line"><span>{i.name}</span><Money value={i.amount_myr} /></div>)}
                <div className="summary-line total"><span>{t('common.goal')}</span><Money value={goal} /></div>
              </div>
              <div className="row mt-16">
                {isRemote
                  ? <span className="tag"><CloudUpload size={12} aria-hidden="true" /> {t('create.publishRemote')}</span>
                  : <SimulatedChip size="micro">{t('create.publishMock')}</SimulatedChip>}
              </div>
            </section>
          )}

          <hr className="divider" />
          <div className="row between">
            <Button variant="secondary" icon={<ArrowLeft size={16} aria-hidden="true" />} onClick={() => setStep((s) => Math.max(0, s - 1))} disabled={step === 0}>{t('create.back')}</Button>
            {step < STEPS.length - 1 ? (
              <Button onClick={() => { setTouched({ name: true, species: true, location: true, description: true }); if (valid[step]) setStep((s) => s + 1) }} disabled={!valid[step] && step !== 0}>{t('create.next')} <ArrowRight size={16} aria-hidden="true" /></Button>
            ) : (
              <Button onClick={submit} disabled={!allValid} loading={submitting}>{ev.result.status === 'blocked' ? t('create.publishBlocked') : ev.result.status === 'review' ? t('create.publishReview') : t('create.publish')}</Button>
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
