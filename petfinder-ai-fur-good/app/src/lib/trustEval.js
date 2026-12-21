// Turns a campaign (fixture or draft) into the signals dict the rules expect and evaluates it.
// Text score and cost check are computed live here; species probability (mean over photos) and
// the published-photo match come from the photo analysis (browser at upload time; server in S4).
import compact from '../data/text_anomaly_compact.json'
import reference from '../data/vet_price_reference.json'
import { scoreTextCompact } from './textAnomaly.js'
import { costCheck, trustStatus } from './trustRules.js'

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

export function evaluateCampaign(campaign, clinics) {
  const signals = buildSignals(campaign, clinics)
  const scenario = { species_declared: campaign.species, account_age_days: campaign.accountAgeDays ?? 0 }
  return { signals, scenario, result: trustStatus(scenario, signals) }
}

export { reference, compact }
