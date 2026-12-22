// Faithful port of artifacts/trust_rules.py (hand-weighted rules, not a trained score).
// Status order: verified < review < blocked.
// Reasons and explanations come from the i18n dictionaries; `t` defaults to English so the Node check
// script and any caller outside React get the same strings as before.
import { tEn } from '../i18n/core.js'

export const TEXT_THRESHOLD = 0.099721 // logistic regression, 90% recall on unseen templates (v3 CV)
export const SPECIES_MIN_CONFIDENCE = 0.8
export const PHASH_MAX_HAMMING = 9 // FP <= 1% on fold 1-3 calibration photos (v3)
export const COST_TOLERANCE = 1.2 // 20% above the highest published price before a review is raised
export const NEW_ACCOUNT_DAYS = 30
export const NEW_ACCOUNT_LIMITS = { max_active_campaigns: 1, max_goal_myr: 2000 }
export const STATUSES = ['verified', 'review', 'blocked']
export const RULES = ['reused_photo', 'species_mismatch', 'text_anomalous', 'cost_out_of_range', 'clinic_unverified', 'new_account']

/** Compare each cost item with the published Malaysian range for its procedure and species. */
export function costCheck(items, species, reference) {
  const procs = reference.procedures || {}
  return items.map((it) => {
    const ref = procs[it.procedure]
    const amount = Number(it.amount_myr || 0)
    const row = { name: it.name, procedure: it.procedure, amount_myr: amount }
    if (!ref || !['any', species].includes(ref.species || 'any')) {
      return { ...row, status: 'no_reference', low: null, high: null }
    }
    const lo = Number(ref.low)
    const hi = Number(ref.high)
    const status = amount > hi * COST_TOLERANCE ? 'above_range' : amount < lo * 0.5 ? 'below_range' : 'ok'
    return { ...row, status, low: lo, high: hi }
  })
}

const pct = (x) => Math.round(100 * x)
const rm = (x) => String(Math.round(x)) // Python '%.0f'

/**
 * scenario: { species_declared: 'cat'|'dog', account_age_days: number }
 * signals: {
 *   photos: [{ file, hamming: number|null, matched: string|null }],
 *   species: { p_cat: number|null, simulated: boolean },
 *   text_score: number,
 *   cost: costCheck(...) output,
 *   clinic_verified: boolean,
 * }
 */
export function trustStatus(scenario, signals, t = tEn) {
  const rules = {}
  const reasons = []

  const ham = (signals.photos || []).map((p) => p.hamming).filter((h) => h !== null && h !== undefined)
  rules.reused_photo = ham.length > 0 && Math.min(...ham) <= PHASH_MAX_HAMMING
  if (rules.reused_photo) reasons.push(t('reasons.reused', { m: Math.min(...ham) }))

  const pCat = signals.species?.p_cat
  if (pCat === null || pCat === undefined || !scenario.species_declared) {
    rules.species_mismatch = false // no reading, or no species chosen yet (the form blocks publishing without one)
  } else {
    const pred = pCat >= 0.5 ? 'cat' : 'dog'
    const conf = Math.max(pCat, 1 - pCat)
    rules.species_mismatch = pred !== scenario.species_declared && conf >= SPECIES_MIN_CONFIDENCE
    if (rules.species_mismatch) {
      reasons.push(t('reasons.species', { pred: t(`species.${pred}`), conf: pct(conf), declared: t(`species.${scenario.species_declared}`) }))
    }
  }

  const score = Number(signals.text_score || 0)
  rules.text_anomalous = score > TEXT_THRESHOLD
  if (rules.text_anomalous) reasons.push(t('reasons.text', { score: score.toFixed(2) }))

  const high = (signals.cost || []).filter((c) => c.status === 'above_range')
  rules.cost_out_of_range = high.length > 0
  for (const c of high) {
    reasons.push(t('reasons.cost', { name: c.name, amount: rm(c.amount_myr), low: rm(c.low), high: rm(c.high) }))
  }

  rules.clinic_unverified = !signals.clinic_verified
  if (rules.clinic_unverified) reasons.push(t('reasons.clinic'))

  rules.new_account = Number(scenario.account_age_days || 0) < NEW_ACCOUNT_DAYS
  if (rules.new_account) reasons.push(t('reasons.newAccount'))

  let status
  if (rules.reused_photo || rules.species_mismatch) status = 'blocked'
  else if (rules.text_anomalous || rules.cost_out_of_range || rules.clinic_unverified) status = 'review'
  else status = 'verified'

  return {
    status,
    payout_blocked: status === 'blocked' || rules.clinic_unverified,
    limits: rules.new_account ? { ...NEW_ACCOUNT_LIMITS } : null,
    rules,
    reasons,
  }
}

/**
 * Per rule: `label` (English, kept for callers outside React; the panel uses `rules.<rule>.label`), `effect`, and
 * `explain(signals, scenario, t)`: a one-line explanation in the language of `t` (English by default).
 */
export const RULE_META = {
  reused_photo: {
    label: 'Reused photo',
    effect: 'blocked',
    explain: (s, _sc, t = tEn) => {
      const ham = (s.photos || []).map((p) => p.hamming).filter((h) => h !== null && h !== undefined)
      if (!ham.length) return t('rules.reused_photo.none')
      const m = Math.min(...ham)
      return t(m <= PHASH_MAX_HAMMING ? 'rules.reused_photo.match' : 'rules.reused_photo.noMatch', { m, limit: PHASH_MAX_HAMMING })
    },
  },
  species_mismatch: {
    label: 'Species check',
    effect: 'blocked',
    explain: (s, sc, t = tEn) => {
      const p = s.species?.p_cat
      if (!sc.species_declared) return t('rules.species_mismatch.choose')
      if (!(s.photos || []).length) return t('rules.species_mismatch.noPhotos')
      if (p === null || p === undefined) return t('rules.species_mismatch.unread')
      const pred = p >= 0.5 ? 'cat' : 'dog'
      const conf = Math.max(p, 1 - p)
      return t('rules.species_mismatch.explain', { pred: t(`species.${pred}`), conf: pct(conf), declared: t(`species.${sc.species_declared}`), min: pct(SPECIES_MIN_CONFIDENCE) })
    },
  },
  text_anomalous: {
    label: 'Description text',
    effect: 'review',
    explain: (s, _sc, t = tEn) =>
      s.text_chars === 0
        ? t('rules.text_anomalous.empty', { score: Number(s.text_score || 0).toFixed(3) })
        : t('rules.text_anomalous.explain', { score: Number(s.text_score || 0).toFixed(3), threshold: TEXT_THRESHOLD.toFixed(3) }),
  },
  cost_out_of_range: {
    label: 'Cost plausibility',
    effect: 'review',
    explain: (s, _sc, t = tEn) => {
      const cost = s.cost || []
      const high = cost.filter((c) => c.status === 'above_range').length
      const noref = cost.filter((c) => c.status === 'no_reference').length
      if (!cost.length) return t('rules.cost_out_of_range.none')
      if (high) return t('rules.cost_out_of_range.above', { n: high, tol: COST_TOLERANCE })
      return t('rules.cost_out_of_range.within', { noref: noref ? t('rules.cost_out_of_range.noref', { n: noref }) : '' })
    },
  },
  clinic_unverified: {
    label: 'Clinic verified',
    effect: 'review',
    explain: (s, _sc, t = tEn) => t(s.clinic_verified ? 'rules.clinic_unverified.ok' : 'rules.clinic_unverified.hit'),
  },
  new_account: {
    label: 'Account age',
    effect: 'limits',
    explain: (s, sc, t = tEn) =>
      Number(sc.account_age_days || 0) < NEW_ACCOUNT_DAYS
        ? t('rules.new_account.hit', { d: sc.account_age_days, min: NEW_ACCOUNT_DAYS, cap: rm(NEW_ACCOUNT_LIMITS.max_goal_myr) })
        : t('rules.new_account.ok', { d: sc.account_age_days }),
  },
}
