// In-browser EfficientNet-B0 feature extractor through onnxruntime-web (WASM).
// The model (fp16 weights, fp32 inputs/outputs, 8 MB) is fetched lazily from
// public/models/ (see scripts/fetch-models.sh); the WASM runtime comes through Vite (see vite.config.js). If it cannot be loaded, callers
// get `null` and show a visible notice instead of failing.
import * as ort from 'onnxruntime-web/wasm'
// relative paths bypass the package's `exports` map, which hides dist/; Vite serves these in dev
// and emits them as hashed assets in build
import ortMjsUrl from '../../node_modules/onnxruntime-web/dist/ort-wasm-simd-threaded.mjs?url'
import ortWasmUrl from '../../node_modules/onnxruntime-web/dist/ort-wasm-simd-threaded.wasm?url'
import { preprocess, CROP } from './preprocess.js'

export const MODEL_URL = `${import.meta.env.BASE_URL}models/effb0_features_fp16.onnx`

let sessionPromise = null
export const modelState = { status: 'idle', error: null } // idle | loading | ready | failed

export function getSession() {
  if (!sessionPromise) {
    modelState.status = 'loading'
    ort.env.wasm.wasmPaths = { mjs: ortMjsUrl, wasm: ortWasmUrl }
    ort.env.wasm.numThreads = 1 // no SharedArrayBuffer requirement (no COOP/COEP headers on a plain static host)
    sessionPromise = (async () => {
      const head = await fetch(MODEL_URL, { method: 'HEAD' })
      if (!head.ok) throw new Error(`model not found at ${MODEL_URL} (HTTP ${head.status}); run npm run fetch-models`)
      const s = await ort.InferenceSession.create(MODEL_URL, { executionProviders: ['wasm'], graphOptimizationLevel: 'all' })
      modelState.status = 'ready'
      return s
    })().catch((e) => {
      modelState.status = 'failed'
      modelState.error = e?.message || String(e)
      return null
    })
  }
  return sessionPromise
}

/** Decode a File/Blob to RGBA ImageData at native size (EXIF orientation applied by the browser). */
export async function fileToImageData(file, maxSide = 1600) {
  const bitmap = await createImageBitmap(file)
  const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height))
  const w = Math.max(1, Math.round(bitmap.width * scale))
  const h = Math.max(1, Math.round(bitmap.height * scale))
  const canvas = typeof OffscreenCanvas !== 'undefined' ? new OffscreenCanvas(w, h) : Object.assign(document.createElement('canvas'), { width: w, height: h })
  const ctx = canvas.getContext('2d', { willReadFrequently: true })
  ctx.drawImage(bitmap, 0, 0, w, h)
  bitmap.close?.()
  return ctx.getImageData(0, 0, w, h)
}

/** Returns Float32Array(1280) or null when the model is unavailable. */
export async function embedImageData(imageData) {
  const session = await getSession()
  if (!session) return null
  const input = new ort.Tensor('float32', preprocess(imageData), [1, 3, CROP, CROP])
  const out = await session.run({ image: input })
  return out.embedding.data
}
