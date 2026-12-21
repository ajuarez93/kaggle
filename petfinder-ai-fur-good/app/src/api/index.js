// Thin API module with two modes (README.md, "API modes"):
//  - mock (default): in-memory + localStorage, seeded from src/data/demoCampaigns.json;
//  - remote: when VITE_API_BASE is set, every call goes to the S4 API through ./remote.js
//    (contract in ../../backend/API.md). Pages only ever import `api` from here.
import seed from '../data/demoCampaigns.json'
import reference from '../data/vet_price_reference.json'
import { createRemoteApi } from './remote.js'

const REMOTE_BASE = (import.meta.env.VITE_API_BASE || '').trim()
export const API_MODE = REMOTE_BASE ? 'remote' : 'mock'
export const isRemote = API_MODE === 'remote'

const KEY = 'pawtrust.db.v1'
const latency = (ms = 120) => new Promise((r) => setTimeout(r, ms))
const clone = (x) => JSON.parse(JSON.stringify(x))

let db = null
function load() {
  if (db) return db
  try {
    const raw = localStorage.getItem(KEY)
    if (raw) {
      const parsed = JSON.parse(raw)
      if (parsed?.seedVersion === seed.generated) {
        db = parsed
        return db
      }
    }
  } catch {
    /* storage unavailable: fall through to the seed */
  }
  db = { seedVersion: seed.generated, campaigns: clone(seed.campaigns), ledger: clone(seed.ledger), photoIndex: clone(seed.photoIndex), rescuer: { alias: 'You (demo rescuer)', accountAgeDays: 12 } }
  save()
  return db
}
function save() {
  try {
    localStorage.setItem(KEY, JSON.stringify(db))
  } catch {
    /* quota or private mode: keep in memory only */
  }
}
const hex16 = () => Array.from(crypto.getRandomValues(new Uint8Array(8)), (b) => b.toString(16).padStart(2, '0')).join('')

const mock = {
  mode: 'mock',
  /** GET /clinics -> [{id, name, city, state, verified, registration, fictional}] */
  async listClinics() {
    await latency(40)
    return clone(seed.clinics)
  },
  /** GET /sponsor -> {id, name, matchRate, capPerCampaignMyr, note, fictional} */
  async getSponsor() {
    return clone(seed.sponsor)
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
  /** GET /photo-index -> [{hash, file, campaignId}] (S4: POST /photos/check with the hash instead) */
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
  /**
   * POST /campaigns  body: {name, species, location, description, items:[{name, procedure, amount_myr}],
   *   clinicId, photos:[{file(dataUrl), width, height, coach, p_cat, hamming, matched}], cover}
   * -> Campaign (server recomputes the signals in S4; the mock trusts the browser values)
   */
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
      items: payload.items.map((it, k) => ({ id: `it-${k + 1}`, name: it.name, procedure: it.procedure || null, amount_myr: Number(it.amount_myr), raised_myr: 0 })),
      clinicId: payload.clinicId, status: 'open',
    }
    d.campaigns.push(campaign)
    for (const p of payload.photos) if (p.hash && (p.hamming === null || p.hamming > 9)) d.photoIndex.push({ hash: p.hash, file: p.file.slice(0, 40) + '…', campaignId: id })
    save()
    return clone(campaign)
  },
  /**
   * POST /donations  body: {campaignId, allocations:[{itemId, amount_myr}], tipMyr, method, sponsorMatch}
   * -> {receiptHash, entries: LedgerEntry[]}  (payment is SIMULATED in this build; Stripe test mode in S4)
   */
  async donate({ campaignId, allocations, tipMyr = 0, method, sponsorMatch = false, sponsor }) {
    await latency(500)
    const d = load()
    const c = d.campaigns.find((x) => x.id === campaignId)
    if (!c) throw new Error('campaign not found')
    const date = new Date().toISOString()
    const receiptHash = hex16()
    const entries = []
    let ln = d.ledger.length
    const matchedSoFar = d.ledger.filter((e) => e.campaignId === campaignId && e.kind === 'sponsor_match').reduce((s, e) => s + e.amount_myr, 0)
    let matchRoom = sponsorMatch && sponsor ? Math.max(0, sponsor.capPerCampaignMyr - matchedSoFar) : 0
    for (const a of allocations) {
      const item = c.items.find((i) => i.id === a.itemId)
      const amount = Math.max(0, Math.round(Number(a.amount_myr)))
      if (!item || !amount) continue
      entries.push({ id: `lg-${String(++ln).padStart(4, '0')}`, campaignId, itemId: item.id, kind: 'donation', amount_myr: amount, date, clinicId: c.clinicId, receiptHash, method, simulated: true })
      item.raised_myr += amount
      if (matchRoom > 0) {
        const m = Math.min(matchRoom, Math.round(amount * sponsor.matchRate), Math.max(0, item.amount_myr - item.raised_myr))
        if (m > 0) {
          entries.push({ id: `lg-${String(++ln).padStart(4, '0')}`, campaignId, itemId: item.id, kind: 'sponsor_match', amount_myr: m, date, clinicId: c.clinicId, receiptHash: hex16(), method: 'sponsor', simulated: true })
          item.raised_myr += m
          matchRoom -= m
        }
      }
    }
    if (tipMyr > 0) entries.push({ id: `lg-${String(++ln).padStart(4, '0')}`, campaignId, itemId: null, kind: 'tip', amount_myr: Math.round(tipMyr), date, clinicId: null, receiptHash, method, simulated: true })
    d.ledger.push(...entries)
    save()
    return { receiptHash, entries: clone(entries) }
  },
  /** GET /ledger -> LedgerEntry[] (already redacted: no donor or rescuer identity is ever stored here) */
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
}

export const api = isRemote ? createRemoteApi(REMOTE_BASE) : mock
export default api
