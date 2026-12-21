// Per-photo analysis in the browser: embedding (onnxruntime-web) -> coach score + species
// probability; pHash -> nearest published photo. Degrades to hash-only when the model is missing.
import { coachScore, speciesPCat } from './heads.js'
import { nearestInIndex } from './phash.js'

// onnxruntime-web (~400 KB) is loaded only when the first photo is analysed.
let embedderPromise = null
const loadEmbedder = () => (embedderPromise ||= import('./embedder.js'))
export const modelState = { status: 'idle', error: null }

let heads = null
async function loadHeads() {
  if (!heads) {
    const [coach, species] = await Promise.all([import('../data/coach_ridge.json'), import('../data/species_logreg.json')])
    heads = { coach: coach.default, species: species.default }
  }
  return heads
}

/** Downscaled JPEG data URL for persistence in the mock store (S4 uploads the original to S3). */
function toDataUrl(imageData, maxSide = 640) {
  const scale = Math.min(1, maxSide / Math.max(imageData.width, imageData.height))
  const w = Math.round(imageData.width * scale)
  const h = Math.round(imageData.height * scale)
  const src = document.createElement('canvas')
  src.width = imageData.width
  src.height = imageData.height
  src.getContext('2d').putImageData(imageData, 0, 0)
  const dst = document.createElement('canvas')
  dst.width = w
  dst.height = h
  dst.getContext('2d').drawImage(src, 0, 0, w, h)
  return dst.toDataURL('image/jpeg', 0.82)
}

export async function analysePhoto(file, photoIndex) {
  const emb = await loadEmbedder()
  const imageData = await emb.fileToImageData(file)
  const match = nearestInIndex(imageData, photoIndex)
  const dataUrl = toDataUrl(imageData)
  let coach = null
  let p_cat = null
  const embedding = await emb.embedImageData(imageData)
  Object.assign(modelState, emb.modelState)
  if (embedding) {
    const h = await loadHeads()
    coach = coachScore(embedding, h.coach)
    p_cat = speciesPCat(embedding, h.species)
  }
  return {
    file: dataUrl,
    name: file.name,
    width: imageData.width,
    height: imageData.height,
    coach: coach === null ? null : +coach.toFixed(2),
    p_cat: p_cat === null ? null : +p_cat.toFixed(5),
    hash: match.hash,
    hamming: match.hamming,
    matched: match.matched,
    matchedCampaignId: match.campaignId,
    modelUsed: embedding !== null,
  }
}

