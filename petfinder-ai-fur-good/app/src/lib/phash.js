// 64-bit perceptual hash, same recipe as the v2 notebook: grey (PIL 'L'), 32x32 LANCZOS,
// 2-D orthonormal DCT, top-left 8x8, bit = coefficient > median (DC excluded).
// The published-photo index is server-side in S4; here it is matched against the
// demo fixtures' hashes only.
import { resamplePlane, rgbaToGray } from './resample.js'

const N = 32
const K = 8
// first K rows of the orthonormal DCT-II matrix (scipy.fftpack.dct norm='ortho')
const M = (() => {
  const m = new Float64Array(K * N)
  for (let k = 0; k < K; k++) {
    for (let i = 0; i < N; i++) {
      m[k * N + i] = Math.cos((Math.PI * (2 * i + 1) * k) / (2 * N)) * Math.sqrt(2 / N) * (k === 0 ? Math.SQRT1_2 : 1)
    }
  }
  return m
})()

/** imageData: {data: RGBA, width, height} at native size. Returns a 64-char bit string. */
export function phashFromImageData(imageData) {
  const gray = rgbaToGray(imageData)
  const g = resamplePlane(gray, imageData.width, imageData.height, N, N, 'lanczos')
  // D = M · G · Mᵀ  (K x K)
  const t = new Float64Array(K * N) // M · G
  for (let k = 0; k < K; k++) {
    for (let j = 0; j < N; j++) {
      let s = 0
      for (let i = 0; i < N; i++) s += M[k * N + i] * g[i * N + j]
      t[k * N + j] = s
    }
  }
  const d = new Float64Array(K * K)
  for (let k1 = 0; k1 < K; k1++) {
    for (let k2 = 0; k2 < K; k2++) {
      let s = 0
      for (let j = 0; j < N; j++) s += t[k1 * N + j] * M[k2 * N + j]
      d[k1 * K + k2] = s
    }
  }
  const rest = Array.from(d.subarray(1)).sort((a, b) => a - b)
  const med = rest[(rest.length - 1) >> 1] // numpy median of 63 values = middle element
  let bits = ''
  for (let i = 0; i < K * K; i++) bits += d[i] > med ? '1' : '0'
  return bits
}

/** Mirror an RGBA image horizontally (the index is queried as uploaded and mirrored). */
export function mirrorImageData({ data, width, height }) {
  const out = new Uint8ClampedArray(data.length)
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const s = (y * width + x) * 4
      const t = (y * width + (width - 1 - x)) * 4
      out[t] = data[s]
      out[t + 1] = data[s + 1]
      out[t + 2] = data[s + 2]
      out[t + 3] = data[s + 3]
    }
  }
  return { data: out, width, height }
}

export function hamming(a, b) {
  let d = 0
  for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) d++
  return d
}

export const bitsToHex = (bits) => BigInt('0b' + bits).toString(16).padStart(16, '0')
export const hexToBits = (hex) => BigInt('0x' + hex).toString(2).padStart(64, '0')

/** Nearest entry of an index [{hash(hex), file, campaignId}] for an image (as uploaded and mirrored). */
export function nearestInIndex(imageData, index) {
  const h1 = phashFromImageData(imageData)
  const h2 = phashFromImageData(mirrorImageData(imageData))
  let best = { hamming: null, matched: null, campaignId: null }
  for (const e of index) {
    const hb = hexToBits(e.hash)
    const d = Math.min(hamming(h1, hb), hamming(h2, hb))
    if (best.hamming === null || d < best.hamming) best = { hamming: d, matched: e.file, campaignId: e.campaignId }
  }
  return { hash: bitsToHex(h1), ...best }
}
