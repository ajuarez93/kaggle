// torchvision ImageClassification transform used by the notebooks
// (MobileNet_V3_Small_Weights.IMAGENET1K_V1.transforms()): resize shorter side to 256
// (bilinear, PIL semantics), centre crop 224, scale to [0,1], ImageNet normalisation,
// CHW float32.
import { resamplePlane, rgbaToPlanes } from './resample.js'

export const RESIZE = 256
export const CROP = 224
const MEAN = [0.485, 0.456, 0.406]
const STD = [0.229, 0.224, 0.225]

/** Python round(): half to even. */
const pyRound = (x) => {
  const f = Math.floor(x)
  const diff = x - f
  if (diff > 0.5) return f + 1
  if (diff < 0.5) return f
  return f % 2 === 0 ? f : f + 1
}

/** torchvision F.resize size rule for size=[256]. */
export function resizedSize(w, h) {
  const [short, long] = w <= h ? [w, h] : [h, w]
  const newShort = RESIZE
  const newLong = Math.trunc((RESIZE * long) / short)
  return w <= h ? [newShort, newLong] : [newLong, newShort]
}

/** imageData: {data: RGBA, width, height}. Returns Float32Array(3*224*224) CHW. */
export function preprocess(imageData) {
  const { width, height } = imageData
  const [ow, oh] = resizedSize(width, height)
  const planes = rgbaToPlanes(imageData)
  const top = pyRound((oh - CROP) / 2)
  const left = pyRound((ow - CROP) / 2)
  const out = new Float32Array(3 * CROP * CROP)
  ;['r', 'g', 'b'].forEach((ch, c) => {
    const p = resamplePlane(planes[ch], width, height, ow, oh, 'bilinear')
    for (let y = 0; y < CROP; y++) {
      for (let x = 0; x < CROP; x++) {
        out[c * CROP * CROP + y * CROP + x] = (p[(top + y) * ow + (left + x)] / 255 - MEAN[c]) / STD[c]
      }
    }
  })
  return out
}
