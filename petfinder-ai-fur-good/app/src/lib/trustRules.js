// Faithful port of artifacts/trust_rules.py (hand-weighted rules, not a trained score).
// Status order: verified < review < blocked.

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
export function trustStatus(scenario, signals) {
  const rules = {}
  const reasons = []

  const ham = (signals.photos || []).map((p) => p.hamming).filter((h) => h !== null && h !== undefined)
  rules.reused_photo = ham.length > 0 && Math.min(...ham) <= PHASH_MAX_HAMMING
  if (rules.reused_photo) reasons.push(`Photo already published elsewhere (pHash distance ${Math.min(...ham)}).`)

  const pCat = signals.species?.p_cat
  if (pCat === null || pCat === undefined || !scenario.species_declared) {
    rules.species_mismatch = false // no reading, or no species chosen yet (the form blocks publishing without one)
  } else {
    const pred = pCat >= 0.5 ? 'cat' : 'dog'
    const conf = Math.max(pCat, 1 - pCat)
    rules.species_mismatch = pred !== scenario.species_declared && conf >= SPECIES_MIN_CONFIDENCE
    if (rules.species_mismatch) {
      reasons.push(`Photos look like a ${pred} (${pct(conf)}%), the appeal says ${scenario.species_declared}.`)
    }
  }

  const score = Number(signals.text_score || 0)
  rules.text_anomalous = score > TEXT_THRESHOLD
  if (rules.text_anomalous) reasons.push(`Description resembles known scam patterns (score ${score.toFixed(2)}).`)

  const high = (signals.cost || []).filter((c) => c.status === 'above_range')
  rules.cost_out_of_range = high.length > 0
  for (const c of high) {
    reasons.push(`${c.name}: RM ${rm(c.amount_myr)} is above the published range RM ${rm(c.low)}-${rm(c.high)}.`)
  }

  rules.clinic_unverified = !signals.clinic_verified
  if (rules.clinic_unverified) reasons.push('Clinic is not verified: payout blocked until it is.')

  rules.new_account = Number(scenario.account_age_days || 0) < NEW_ACCOUNT_DAYS
  if (rules.new_account) reasons.push('New account: 1 active campaign, goal capped at RM 2,000.')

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

/** One-line plain-English explanation per rule, for the trust panel. */
export const RULE_META = {
  reused_photo: {
    label: 'Reused photo',
    effect: 'blocked',
    explain: (s) => {
      const ham = (s.photos || []).map((p) => p.hamming).filter((h) => h !== null && h !== undefined)
      if (!ham.length) return 'No photo could be checked against the published-photo index yet.'
      const m = Math.min(...ham)
      return m <= PHASH_MAX_HAMMING
        ? `A photo matches one already published (perceptual-hash distance ${m}, limit ${PHASH_MAX_HAMMING}).`
        : `No photo matches a published one (closest perceptual-hash distance ${m}, limit ${PHASH_MAX_HAMMING}).`
    },
  },
  species_mismatch: {
    label: 'Species check',
    effect: 'blocked',
    explain: (s, sc) => {
      const p = s.species?.p_cat
      if (!sc.species_declared) return 'Choose the species.'
      if (!(s.photos || []).length) return 'No photos yet.'
      if (p === null || p === undefined) return 'Species could not be read from the photos (model unavailable).'
      const pred = p >= 0.5 ? 'cat' : 'dog'
      const conf = Math.max(p, 1 - p)
      return `Photos look like a ${pred} (${pct(conf)}% confidence); the appeal says ${sc.species_declared}. Blocks at ${pct(SPECIES_MIN_CONFIDENCE)}%+ disagreement.`
    },
  },
  text_anomalous: {
    label: 'Description text',
    effect: 'review',
    explain: (s) =>
      s.text_chars === 0
        ? `No description yet (an empty text scores the model prior, ${Number(s.text_score || 0).toFixed(3)}).`
        : `Scam-pattern score ${Number(s.text_score || 0).toFixed(3)}; review above ${TEXT_THRESHOLD.toFixed(3)} (90% recall on unseen templates).`,
  },
  cost_out_of_range: {
    label: 'Cost plausibility',
    effect: 'review',
    explain: (s) => {
      const cost = s.cost || []
      const high = cost.filter((c) => c.status === 'above_range').length
      const noref = cost.filter((c) => c.status === 'no_reference').length
      if (!cost.length) return 'No cost items yet.'
      if (high) return `${high} item${high > 1 ? 's' : ''} above the published Malaysian range x ${COST_TOLERANCE}.`
      return `All items within published Malaysian ranges${noref ? ` (${noref} without a reference, not penalised)` : ''}.`
    },
  },
  clinic_unverified: {
    label: 'Clinic verified',
    effect: 'review',
    explain: (s) =>
      s.clinic_verified
        ? 'Funds go to a verified clinic; the rescuer never receives money directly.'
        : 'Clinic is not verified yet; the appeal can collect but funds stay in escrow.',
  },
  new_account: {
    label: 'Account age',
    effect: 'limits',
    explain: (s, sc) =>
      Number(sc.account_age_days || 0) < NEW_ACCOUNT_DAYS
        ? `Account is ${sc.account_age_days} days old (under ${NEW_ACCOUNT_DAYS}): 1 active appeal, goal capped at RM ${rm(NEW_ACCOUNT_LIMITS.max_goal_myr)}.`
        : `Account is ${sc.account_age_days} days old; no limits apply.`,
  },
}
