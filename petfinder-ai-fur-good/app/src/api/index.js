// Thin API module with two modes (README.md, "API modes"):
//  - mock (default): in-memory + localStorage, seeded from src/data/demoCampaigns.json;
//  - remote: when VITE_API_BASE is set, every call goes to the S4/S5 API through ./remote.js
//    (contract in ../../backend/API.md). Pages only ever import `api` from here.
import seed from '../data/demoCampaigns.json'
import reference from '../data/vet_price_reference.json'
import { createRemoteApi, ApiError } from './remote.js'

const REMOTE_BASE = (import.meta.env.VITE_API_BASE || '').trim()
export const API_MODE = REMOTE_BASE ? 'remote' : 'mock'
export const isRemote = API_MODE === 'remote'
/** DemoMode: always in the mock; in remote mode when VITE_DEMO_MODE=true (the API's DEMO_MODE flag is not exposed). */
export const isDemo = !isRemote || import.meta.env.VITE_DEMO_MODE === 'true'

/** Demo clinic for judges (unverified seed clinic) and the registry number that verifies it. */
export const DEMO_CLINIC = { id: 'VC-109', registration: 'VC/109/2026' }
export const DEMO_REGISTRY_NUMBER = import.meta.env.VITE_DEMO_REGISTRY || 'VC/201/2026'
// Mock copy of the demo registry: verified seed clinics plus a few extra fictional numbers (MVC format).
const REGISTRY = new Set([...seed.clinics.filter((c) => c.verified).map((c) => c.registration), 'VC/200/2026', 'VC/201/2026', 'VC/202/2026'])

const KEY = 'pawtrust.db.v1'
const latency = (ms = 120) => new Promise((r) => setTimeout(r, ms))
const clone = (x) => JSON.parse(JSON.stringify(x))
const fail = (status, code, detail) => new ApiError(status, detail || code.replace(/_/g, ' '), { error: code, detail })

let db = null
function load() {
  if (db) return db
  try {
    const raw = localStorage.getItem(KEY)
    if (raw) {
      const parsed = JSON.parse(raw)
      if (parsed?.seedVersion === seed.generated) {
        db = parsed
        return migrate(db)
      }
    }
  } catch {
    /* storage unavailable: fall through to the seed */
  }
  db = { seedVersion: seed.generated, campaigns: clone(seed.campaigns), ledger: clone(seed.ledger), photoIndex: clone(seed.photoIndex), rescuer: { alias: 'You (demo rescuer)', accountAgeDays: 12 } }
  migrate(db)
  save()
  return db
}
function migrate(d) {
  d.clinics ||= clone(seed.clinics)
  d.payouts ||= []
  d.clinicLink ??= null // clinic id claimed by the demo clinic user
  for (const c of d.campaigns) for (const it of c.items) it.paid_out_myr ??= 0
  return d
}
function save() {
  try {
    localStorage.setItem(KEY, JSON.stringify(db))
  } catch {
    /* quota or private mode: keep in memory only */
  }
}
const hex = (bytes) => Array.from(crypto.getRandomValues(new Uint8Array(bytes)), (b) => b.toString(16).padStart(2, '0')).join('')
const hex64 = () => hex(32)
const sum = (arr, f) => arr.reduce((s, x) => s + (Number(f(x)) || 0), 0)

// Per-campaign money view used by the clinic panel and the sponsor page.
function campaignMoney(d, c) {
  const mine = d.ledger.filter((e) => e.campaignId === c.id)
  const goal = sum(c.items, (i) => i.amount_myr)
  const raised = sum(c.items, (i) => i.raised_myr)
  const paidOut = sum(c.items, (i) => i.paid_out_myr || 0)
  const held = sum(mine.filter((e) => e.held && e.kind !== 'tip'), (e) => e.amount_myr)
  return { goal_myr: goal, raised_myr: raised, paidOut_myr: paidOut, held_myr: held, available_myr: Math.max(0, raised - paidOut - held) }
}
const heldByItem = (d, c) => {
  const m = {}
  for (const e of d.ledger) if (e.campaignId === c.id && e.held && e.itemId) m[e.itemId] = (m[e.itemId] || 0) + e.amount_myr
  return m
}

const mock = {
  mode: 'mock',
  /** GET /clinics -> [{id, name, city, state, verified, verifiedAt, registration, fictional}] */
  async listClinics() {
    await latency(40)
    return clone(load().clinics)
  },
  /** GET /sponsor -> {id, name, matchRate, capPerCampaignMyr, note, fictional, matchedTotal_myr, appealsMatched, matches[]} */
  async getSponsor() {
    const d = load()
    const byC = {}
    for (const e of d.ledger) if (e.kind === 'sponsor_match') byC[e.campaignId] = (byC[e.campaignId] || 0) + e.amount_myr
    const matches = Object.entries(byC).map(([campaignId, matched_myr]) => ({ campaignId, name: d.campaigns.find((c) => c.id === campaignId)?.name || campaignId, matched_myr, cap_myr: seed.sponsor.capPerCampaignMyr }))
    return { ...clone(seed.sponsor), matchedTotal_myr: sum(matches, (m) => m.matched_myr), appealsMatched: matches.length, matches }
  },
  /** GET /procedures -> [{key, label, species, low, high, unit}] (from the vet price reference) */
  async listProcedures() {
    return Object.entries(reference.procedures).map(([key, p]) => ({ key, ...p }))
  },
  /** GET /campaigns -> Campaign[] (newest first) */
  async listCampaigns() {
    await latency()
    return clone(load().campaigns).sort((a, b) => b.createdAt.localeCompare(a.createdAt))
  },
  /** GET /campaigns/:id -> Campaign | null */
  async getCampaign(id) {
    await latency(60)
    const c = load().campaigns.find((x) => x.id === id)
    return c ? clone(c) : null
  },
  /** Fixture pHash index for the instant browser preview. */
  async getPhotoIndex() {
    return clone(load().photoIndex)
  },
  /** GET /me -> {alias, accountAgeDays, activeCampaigns} ; PATCH /me (demo only: account age) */
  async getMe() {
    const d = load()
    return { ...d.rescuer, activeCampaigns: d.campaigns.filter((c) => c.rescuerAlias === d.rescuer.alias && c.status === 'open').length }
  },
  async setAccountAgeDays(days) {
    const d = load()
    d.rescuer.accountAgeDays = Number(days)
    save()
    return this.getMe()
  },
  /** POST /campaigns (mock trusts the browser values; the server recomputes them in remote mode) */
  async createCampaign(payload) {
    await latency(200)
    const d = load()
    const id = `pt-${String(d.campaigns.length + 1).padStart(4, '0')}`
    const campaign = {
      id, scenarioId: null, demoVariant: null,
      name: payload.name, species: payload.species, location: payload.location,
      rescuerAlias: d.rescuer.alias, accountAgeDays: d.rescuer.accountAgeDays, createdAt: new Date().toISOString(),
      description: payload.description, descriptionSource: 'user',
      photos: payload.photos, cover: payload.cover,
      items: payload.items.map((it, k) => ({ id: `it-${k + 1}`, name: it.name, procedure: it.procedure || null, amount_myr: Number(it.amount_myr), raised_myr: 0, paid_out_myr: 0 })),
      clinicId: payload.clinicId, status: 'open',
    }
    d.campaigns.push(campaign)
    for (const p of payload.photos) if (p.hash && (p.hamming === null || p.hamming > 9)) d.photoIndex.push({ hash: p.hash, file: p.file.slice(0, 40) + '…', campaignId: id })
    save()
    return clone(campaign)
  },
  /** POST /donations -> {receiptHash, entries, simulated: true}. Entries are `held` when the clinic is unverified. */
  async donate({ campaignId, allocations, tipMyr = 0, method, sponsorMatch = false, sponsor }) {
    await latency(500)
    const d = load()
    const c = d.campaigns.find((x) => x.id === campaignId)
    if (!c) throw fail(404, 'campaign_not_found')
    if (c.status !== 'open') throw fail(409, 'campaign_closed')
    const clinic = d.clinics.find((k) => k.id === c.clinicId)
    const held = !clinic?.verified
    const date = new Date().toISOString()
    const receiptHash = hex64()
    const entries = []
    let ln = d.ledger.length
    const matchedSoFar = sum(d.ledger.filter((e) => e.campaignId === campaignId && e.kind === 'sponsor_match'), (e) => e.amount_myr)
    let matchRoom = sponsorMatch && sponsor ? Math.max(0, sponsor.capPerCampaignMyr - matchedSoFar) : 0
    for (const a of allocations) {
      const item = c.items.find((i) => i.id === a.itemId)
      const amount = Math.max(0, Math.round(Number(a.amount_myr)))
      if (!item || !amount) continue
      entries.push({ id: `lg-${String(++ln).padStart(4, '0')}`, campaignId, itemId: item.id, kind: 'donation', amount_myr: amount, date, clinicId: c.clinicId, receiptHash, method, simulated: true, held })
      item.raised_myr += amount
      if (matchRoom > 0) {
        const m = Math.min(matchRoom, Math.round(amount * sponsor.matchRate), Math.max(0, item.amount_myr - item.raised_myr))
        if (m > 0) {
          entries.push({ id: `lg-${String(++ln).padStart(4, '0')}`, campaignId, itemId: item.id, kind: 'sponsor_match', amount_myr: m, date, clinicId: c.clinicId, receiptHash: hex64(), method: 'sponsor', simulated: true, held })
          item.raised_myr += m
          matchRoom -= m
        }
      }
    }
    if (tipMyr > 0) entries.push({ id: `lg-${String(++ln).padStart(4, '0')}`, campaignId, itemId: null, kind: 'tip', amount_myr: Math.round(tipMyr), date, clinicId: null, receiptHash, method, simulated: true, held: false })
    d.ledger.push(...entries)
    save()
    return { receiptHash, entries: clone(entries), simulated: true }
  },
  /** GET /ledger -> LedgerEntry[] (already redacted) */
  async getLedger() {
    await latency(80)
    return clone(load().ledger).sort((a, b) => b.date.localeCompare(a.date))
  },
  /** POST /admin/reset (demo only) */
  async resetDemo() {
    db = null
    try {
      localStorage.removeItem(KEY)
    } catch {
      /* ignore */
    }
    return load() && true
  },
  /** GET /admin/alerts -> [{...campaign summary, trust}] for review + blocked appeals (mock: trust is computed by the page). */
  async adminAlerts() {
    await latency(80)
    return this.listCampaigns()
  },

  // ---- S5: clinic panel, payouts ----
  /** POST /clinic/claim {registration} -> {clinic, verified}; 404 registration_unknown */
  async clinicClaim({ registration }) {
    await latency(200)
    const d = load()
    const reg = String(registration || '').trim().toUpperCase()
    const clinic = d.clinics.find((k) => k.registration.toUpperCase() === reg)
    if (!clinic) throw fail(404, 'registration_unknown', 'No seed clinic has that registration number.')
    d.clinicLink = clinic.id
    save()
    return { clinic: clone(clinic), verified: clinic.verified }
  },
  /** POST /clinic/verify {registration} -> {clinic, released, reevaluated}; 422 registration_not_in_registry (+ hint in DemoMode) */
  async clinicVerify({ registration }) {
    await latency(400)
    const d = load()
    const clinic = d.clinics.find((k) => k.id === d.clinicLink)
    if (!clinic) throw fail(403, 'clinic_not_claimed', 'No clinic is linked to this account.')
    const reg = String(registration || '').trim().toUpperCase()
    if (!REGISTRY.has(reg)) {
      const e = fail(422, 'registration_not_in_registry', `${reg || 'That number'} is not in the registry.`)
      e.body.hint = DEMO_REGISTRY_NUMBER
      throw e
    }
    const now = new Date().toISOString()
    clinic.verified = true
    clinic.verifiedAt ||= now
    clinic.registration = reg
    const mine = d.campaigns.filter((c) => c.clinicId === clinic.id)
    const ids = new Set(mine.map((c) => c.id))
    let released = 0
    for (const e of d.ledger) if (e.held && ids.has(e.campaignId)) { e.held = false; e.releasedAt = now; released++ }
    // Trust is computed live by the pages from the clinic flag, so every open appeal of the clinic is re-evaluated.
    const reevaluated = mine.filter((c) => c.status === 'open').length
    save()
    return { clinic: clone(clinic), released, reevaluated }
  },
  /** GET /clinic/me -> {clinic, appeals, payouts, registryHint}; null when no clinic is linked (the API answers 403 clinic_not_claimed). */
  async clinicMe() {
    await latency(120)
    const d = load()
    const clinic = d.clinics.find((k) => k.id === d.clinicLink)
    if (!clinic) return null
    const appeals = d.campaigns
      .filter((c) => c.clinicId === clinic.id)
      .sort((a, b) => b.createdAt.localeCompare(a.createdAt))
      .map((c) => ({ id: c.id, name: c.name, species: c.species, cover: c.cover, coverUrl: null, photos: c.photos, createdAt: c.createdAt, status: c.status, trust: c.trust, items: c.items, clinicId: c.clinicId, description: c.description, accountAgeDays: c.accountAgeDays, ...campaignMoney(d, c) }))
    const payouts = d.payouts.filter((p) => p.clinicId === clinic.id).sort((a, b) => b.date.localeCompare(a.date))
    return { clinic: clone(clinic), appeals: clone(appeals), payouts: clone(payouts), registryHint: DEMO_REGISTRY_NUMBER }
  },
  /** POST /clinic/payouts {campaignId} -> 201 Payout; 409 clinic_unverified | campaign_blocked | nothing_to_pay_out */
  async clinicPayout({ campaignId, blocked = false }) {
    await latency(600)
    const d = load()
    const clinic = d.clinics.find((k) => k.id === d.clinicLink)
    if (!clinic) throw fail(403, 'clinic_not_claimed')
    if (!clinic.verified) throw fail(409, 'clinic_unverified', 'Verify the clinic before paying out.')
    const c = d.campaigns.find((x) => x.id === campaignId)
    if (!c) throw fail(404, 'campaign_not_found')
    if (c.clinicId !== clinic.id) throw fail(403, 'forbidden', 'This appeal belongs to another clinic.')
    if (blocked) throw fail(409, 'campaign_blocked', 'Blocked appeals cannot be paid out.')
    const held = heldByItem(d, c)
    const lines = c.items.map((it) => ({ itemId: it.id, name: it.name, amount_myr: Math.max(0, it.raised_myr - (it.paid_out_myr || 0) - (held[it.id] || 0)) })).filter((l) => l.amount_myr > 0)
    const amount = sum(lines, (l) => l.amount_myr)
    if (amount <= 0) throw fail(409, 'nothing_to_pay_out', 'Nothing is available to pay out on this appeal.')
    for (const l of lines) c.items.find((i) => i.id === l.itemId).paid_out_myr += l.amount_myr
    const date = new Date().toISOString()
    const id = `po-${hex(4)}`
    const payout = { id, campaignId, clinicId: clinic.id, amount_myr: amount, lines, date, receiptHash: hex64(), simulated: true }
    d.payouts.push(payout)
    // The payout ledger entry's id IS the payout id (API.md), so GET /payouts/{entry.id} is the receipt.
    d.ledger.push({ id, campaignId, itemId: null, kind: 'payout', amount_myr: amount, date, clinicId: clinic.id, receiptHash: payout.receiptHash, method: 'payout', simulated: true, held: false })
    save()
    return clone(payout)
  },
  /** GET /payouts/{id} -> Payout | null */
  async getPayout(id) {
    const p = load().payouts.find((x) => x.id === id)
    return p ? clone(p) : null
  },
}

export const api = isRemote ? createRemoteApi(REMOTE_BASE) : mock
export default api
