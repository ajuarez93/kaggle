// Turns a campaign (fixture or draft) into the signals dict the rules expect and evaluates it.
// Text score and cost check are computed live here; species probability (mean over photos) and
// the published-photo match come from the photo analysis (browser at upload time; server in S4).
import compact from '../data/text_anomaly_compact.json'
import reference from '../data/vet_price_reference.json'
import { scoreTextCompact } from './textAnomaly.js'
import { costCheck, trustStatus, RULES, STATUSES, NEW_ACCOUNT_LIMITS } from './trustRules.js'

export function meanPCat(photos) {
  const ps = (photos || []).map((p) => p.p_cat).filter((p) => p !== null && p !== undefined && !Number.isNaN(p))
  return ps.length ? ps.reduce((a, b) => a + b, 0) / ps.length : null
}

export function buildSignals(campaign, clinics) {
  const clinic = clinics.find((c) => c.id === campaign.clinicId)
  return {
    photos: (campaign.photos || []).map((p) => ({ file: p.file, hamming: p.hamming ?? null, matched: p.matched ?? null })),
    species: { p_cat: meanPCat(campaign.photos), simulated: false },
    text_score: scoreTextCompact(campaign.description || '', compact),
    text_chars: (campaign.description || '').trim().length, // UI hint only; ignored by the rules
    cost: costCheck(campaign.items || [], campaign.species, reference),
    clinic_verified: Boolean(clinic?.verified),
  }
}

/** `t` (optional) picks the language of `result.reasons`; English by default. */
export function evaluateCampaign(campaign, clinics, t) {
  const signals = buildSignals(campaign, clinics)
  const scenario = { species_declared: campaign.species, account_age_days: campaign.accountAgeDays ?? 0 }
  return { signals, scenario, result: trustStatus(scenario, signals, t), source: 'browser' }
}

/**
 * Same shape as evaluateCampaign(), built from the `trust` the S4 API stores on each campaign
 * ({status, rules: {<rule>: {fired, detail}}, signals}). Server values win; anything the server
 * did not send falls back to the browser computation so every rule still has an explanation.
 * `details[rule]` carries the server's own one-line detail for the trust panel.
 */
export function fromServerTrust(campaign, clinics) {
  const trust = campaign.trust || {}
  const rules = {}
  const details = {}
  const reasons = []
  for (const rule of RULES) {
    const v = trust.rules?.[rule]
    const fired = v && typeof v === 'object' ? Boolean(v.fired) : Boolean(v)
    rules[rule] = fired
    if (v && typeof v === 'object' && v.detail) {
      details[rule] = String(v.detail)
      if (fired) reasons.push(details[rule])
    }
  }
  const s = trust.signals && typeof trust.signals === 'object' ? trust.signals : {}
  const species = typeof s.species === 'number' ? { p_cat: s.species, simulated: false } : s.species
  const signals = { ...buildSignals(campaign, clinics), ...s, ...(species ? { species } : {}) }
  const scenario = { species_declared: campaign.species, account_age_days: campaign.accountAgeDays ?? 0 }
  const status = STATUSES.includes(trust.status) ? trust.status : 'review'
  const result = {
    status,
    payout_blocked: status === 'blocked' || rules.clinic_unverified,
    limits: rules.new_account ? { ...NEW_ACCOUNT_LIMITS } : null,
    rules,
    reasons,
  }
  return { signals, scenario, result, details, source: 'server' }
}

/** What the pages display: the server's stored trust when the campaign carries one, else the browser evaluation. */
export const trustFor = (campaign, clinics, t) => (campaign?.trust ? fromServerTrust(campaign, clinics) : evaluateCampaign(campaign, clinics, t))

export { reference, compact }
