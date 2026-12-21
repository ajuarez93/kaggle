// Builds src/data/demoCampaigns.json from the v3 scenarios (photos and cost items from the
// competition data; the appeal texts come from scripts/demo-copy.json, hand-written per fixture,
// applied over the scenario descriptions by campaign id), the per-photo reference numbers (pHash, coach score, species
// probability computed with the fp32 ONNX model) and the v3 scenario signals (pHash distance to the
// 68k-photo index). Deterministic; the output is committed so the app runs without these inputs.
// Usage: node scripts/build-fixtures.mjs <scenarios.json> <ref.json> <scenario_signals.json>
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const here = path.dirname(fileURLToPath(import.meta.url))
const read = (p) => JSON.parse(fs.readFileSync(p, 'utf8'))
const [scenPath, refPath, sigPath] = process.argv.slice(2)
const scen = read(scenPath)
const ref = Object.fromEntries(read(refPath).rows.map((r) => [r.file, r]))
const sig = read(sigPath).signals
const copy = read(path.join(here, 'demo-copy.json')) // { 'pt-0001': { description, location?, clinic_id? }, ... }
const have = new Set(fs.readdirSync(path.join(here, '../public/demo')).filter((f) => f.endsWith('.jpg')))

// tiny deterministic PRNG so the ledger is stable between runs
let seed = 20261221
const rnd = () => ((seed = (seed * 1103515245 + 12345) & 0x7fffffff) / 0x7fffffff)
const hex = (n) => Array.from({ length: n }, () => Math.floor(rnd() * 16).toString(16)).join('')

const clinics = [
  { id: 'VC-100', name: 'Klinik Veterinar Taman Desa', city: 'Kuala Lumpur', state: 'W.P. Kuala Lumpur', verified: true },
  { id: 'VC-101', name: 'Puchong Companion Animal Clinic', city: 'Puchong', state: 'Selangor', verified: true },
  { id: 'VC-102', name: 'Bangsar South Vet Centre', city: 'Kuala Lumpur', state: 'W.P. Kuala Lumpur', verified: true },
  { id: 'VC-103', name: 'Klinik Haiwan Seri Kembangan', city: 'Seri Kembangan', state: 'Selangor', verified: true },
  { id: 'VC-104', name: 'Georgetown Animal Hospital', city: 'George Town', state: 'Pulau Pinang', verified: true },
  { id: 'VC-105', name: 'Johor Bahru Pet Clinic', city: 'Johor Bahru', state: 'Johor', verified: true },
  { id: 'VC-106', name: 'Klinik Veterinar Shah Alam Seksyen 7', city: 'Shah Alam', state: 'Selangor', verified: true },
  { id: 'VC-107', name: 'Ipoh Garden Vet Clinic', city: 'Ipoh', state: 'Perak', verified: true },
  { id: 'VC-108', name: 'Cheras Pet Care', city: 'Cheras', state: 'W.P. Kuala Lumpur', verified: false },
  { id: 'VC-109', name: 'Klinik Haiwan Subang Mewah', city: 'Subang Jaya', state: 'Selangor', verified: false },
  { id: 'VC-110', name: 'Kuching Animal Clinic', city: 'Kuching', state: 'Sarawak', verified: false },
  { id: 'VC-111', name: 'Klinik Veterinar Kota Bharu', city: 'Kota Bharu', state: 'Kelantan', verified: false },
].map((c) => ({ ...c, fictional: true, registration: `VC/${c.id.slice(3)}/2026` }))

const sponsor = { id: 'SP-01', name: 'Harimau Pet Supplies', fictional: true, matchRate: 0.5, capPerCampaignMyr: 1000, note: 'Matches 50% of each donation to verified appeals, up to RM 1,000 per appeal. Simulated in this build.' }

const names = ['Bandit', 'Mochi', 'Kopi', 'Teh Tarik', 'Oyen', 'Simba', 'Latte', 'Pudding', 'Biskut', 'Milo', 'Sayang', 'Nala']
const places = ['Puchong, Selangor', 'Cheras, Kuala Lumpur', 'Petaling Jaya, Selangor', 'Shah Alam, Selangor', 'George Town, Pulau Pinang', 'Johor Bahru, Johor', 'Ipoh, Perak', 'Subang Jaya, Selangor', 'Klang, Selangor', 'Seremban, Negeri Sembilan', 'Kajang, Selangor', 'Ampang, Selangor']
const usable = scen.scenarios.filter((s) => s.photos.every((f) => have.has(f)))
const legitAll = usable.filter((s) => s.category === 'legitimate')
// interleave species so the feed shows cats and dogs
const cats = legitAll.filter((s) => s.species_declared === 'cat')
const dogs = legitAll.filter((s) => s.species_declared === 'dog')
const legit = []
while (cats.length || dogs.length) { if (dogs.length) legit.push(dogs.shift()); if (cats.length) legit.push(cats.shift()) }

function photosOf(scenario) {
  return scenario.photos.map((f) => {
    const r = ref[f]
    const sg = sig[scenario.id].photos.find((p) => p.file === f)
    return { file: f, width: r.w, height: r.h, coach: +r.coach.toFixed(2), p_cat: +r.p_cat.toFixed(5), phash: r.phash, hamming: sg?.hamming ?? null, matched: sg?.matched ?? null }
  })
}
const dayMs = 86400000
const base = Date.parse('2026-12-20T09:00:00+08:00')
const campaigns = []
let n = 0
const make = (s, overrides = {}) => {
  const i = n++
  const id = `pt-${String(i + 1).padStart(4, '0')}`
  const hw = copy[id] || {}
  const photos = overrides.photos || photosOf(s)
  const cover = photos.slice().sort((a, b) => b.coach - a.coach)[0].file
  const createdAt = new Date(base - (i * 1.7 + 0.5) * dayMs).toISOString()
  const items = s.cost_items.map((it, k) => ({ id: `it-${k + 1}`, name: it.name, procedure: it.procedure, amount_myr: it.amount_myr, raised_myr: 0 }))
  campaigns.push({
    id, scenarioId: s.id, demoVariant: overrides.demoVariant || null,
    name: names[i], species: s.species_declared, location: hw.location || places[i],
    rescuerAlias: `Rescuer ${hex(4).toUpperCase()}`, accountAgeDays: s.account_age_days, createdAt,
    description: hw.description || s.description, descriptionSource: hw.description ? 'handwritten' : s.description_source,
    items, clinicId: hw.clinic_id || s.clinic_id, status: 'open',
    ...overrides, photos, cover: overrides.cover || cover,
  })
}
// 8 legitimate appeals, then 4 demo variants that exercise each rule (status is computed live by the app)
legit.slice(0, 8).forEach((s) => make(s))
const v1 = { ...legit[8], cost_items: legit[8].cost_items.map((it, k) => (k === 0 ? { ...it, amount_myr: Math.round(it.amount_myr * 3.1) } : it)) }
make(v1, { demoVariant: 'inflated_cost' })
make({ ...legit[9], clinic_id: 'VC-109' }, { demoVariant: 'clinic_unverified' })
const scam = scen.scenarios.find((s) => s.category === 'scam_text' && s.species_declared === campaigns[2].species) || scen.scenarios.find((s) => s.category === 'scam_text')
const reused = campaigns[2].photos.slice(0, 1).map((p) => ({ ...p, hamming: 0, matched: p.file, matchedCampaignId: campaigns[2].id }))
make({ ...scam, photos: campaigns[2].photos.slice(0, 1).map((p) => p.file), account_age_days: 6 }, { demoVariant: 'reused_photo+scam_text', photos: reused, species: campaigns[2].species })
const dogS = legit.slice(10).find((s) => s.species_declared === 'dog') || legit[10]
make({ ...dogS, species_declared: dogS.species_declared === 'dog' ? 'cat' : 'dog' }, { demoVariant: 'species_mismatch' })

// ledger: simulated donations on the first 7 appeals (verified ones), item by item
const ledger = []
let ln = 0
for (const c of campaigns.slice(0, 7)) {
  const nDon = 2 + Math.floor(rnd() * 4)
  for (let d = 0; d < nDon; d++) {
    const item = c.items[Math.floor(rnd() * c.items.length)]
    const remaining = item.amount_myr - item.raised_myr
    if (remaining <= 0) continue
    const amount = Math.max(5, Math.min(remaining, Math.round((remaining * (0.2 + rnd() * 0.6)) / 5) * 5))
    const date = new Date(Date.parse(c.createdAt) + rnd() * (base - Date.parse(c.createdAt))).toISOString()
    const receiptHash = hex(16)
    ledger.push({ id: `lg-${String(++ln).padStart(4, '0')}`, campaignId: c.id, itemId: item.id, kind: 'donation', amount_myr: amount, date, clinicId: c.clinicId, receiptHash, method: ['FPX', 'DuitNow', 'e-wallet'][Math.floor(rnd() * 3)] })
    item.raised_myr += amount
    const matchRoom = Math.min(remaining - amount, Math.round(amount * sponsor.matchRate))
    if (matchRoom > 0) {
      ledger.push({ id: `lg-${String(++ln).padStart(4, '0')}`, campaignId: c.id, itemId: item.id, kind: 'sponsor_match', amount_myr: matchRoom, date, clinicId: c.clinicId, receiptHash: hex(16), method: 'sponsor' })
      item.raised_myr += matchRoom
    }
  }
}
ledger.sort((a, b) => a.date.localeCompare(b.date))
const photoIndex = campaigns.flatMap((c) => c.photos.filter((p) => !p.matchedCampaignId).map((p) => ({ hash: BigInt('0b' + p.phash).toString(16).padStart(16, '0'), file: p.file, campaignId: c.id })))
for (const c of campaigns) for (const p of c.photos) delete p.phash
const out = { generated: '2026-12-21.2', note: 'Synthetic appeals: photos and cost items from the competition data (v3 scenarios), hand-written texts (scripts/demo-copy.json), fictional clinics, sponsor, names, aliases and ledger. Trust status is computed live by the app from these signals.', clinics, sponsor, photoIndex, campaigns, ledger }
fs.writeFileSync(path.join(here, '../src/data/demoCampaigns.json'), JSON.stringify(out, null, 1))
console.log(campaigns.length, 'campaigns,', ledger.length, 'ledger rows,', photoIndex.length, 'indexed photos; variants:', campaigns.filter((c) => c.demoVariant).map((c) => `${c.id}=${c.demoVariant}`).join(' '))
