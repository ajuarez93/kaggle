// Proves the JS text scorer and trust rules match the Python reference on the 60 scenarios.
// Usage: node scripts/check-text-scorer.mjs <expected.json produced by the Python reference>
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { scoreTextCompact } from '../src/lib/textAnomaly.js'
import { costCheck, trustStatus } from '../src/lib/trustRules.js'

const here = path.dirname(fileURLToPath(import.meta.url))
const read = (p) => JSON.parse(fs.readFileSync(p, 'utf8'))
const compact = read(path.join(here, '../src/data/text_anomaly_compact.json'))
const ref = read(path.join(here, '../src/data/vet_price_reference.json'))
const scen = read(path.join(here, '../../artifacts/scenarios.json'))
const expected = read(process.argv[2])
const signals = read('/Volumes/PortableSSD/dev/kaggle-data/petfinder-ai-fur-good/v3_out/scenario_signals.json').signals

let maxDiff = 0
let statusMismatch = 0
for (const s of scen.scenarios) {
  const exp = expected.rows.find((r) => r.id === s.id)
  const js = scoreTextCompact(s.description, compact)
  maxDiff = Math.max(maxDiff, Math.abs(js - exp.text_compact))
  const g = { ...signals[s.id], cost: costCheck(s.cost_items, s.species_declared, ref), clinic_verified: scen.clinic_registry[s.clinic_id].verified }
  const st = trustStatus(s, g)
  if (JSON.stringify(st) !== JSON.stringify(exp.status)) {
    statusMismatch++
    console.log('MISMATCH', s.id, JSON.stringify(st), JSON.stringify(exp.status))
  }
}
for (const e of expected.extra) maxDiff = Math.max(maxDiff, Math.abs(scoreTextCompact(e.text, compact) - e.score))
console.log(`text scorer: ${scen.scenarios.length + expected.extra.length} strings, max |js - py| = ${maxDiff.toExponential(2)}`)
console.log(`trust rules: ${statusMismatch} status mismatches on ${scen.scenarios.length} scenarios`)
for (const id of ['S01', 'S26', 'S41', 'S51', 'S58']) {
  const s = scen.scenarios.find((x) => x.id === id)
  console.log(`  ${id} ${s.category.padEnd(16)} py=${expected.rows.find((r) => r.id === id).text_compact.toFixed(6)} js=${scoreTextCompact(s.description, compact).toFixed(6)}`)
}
process.exit(maxDiff < 1e-9 && statusMismatch === 0 ? 0 : 1)
