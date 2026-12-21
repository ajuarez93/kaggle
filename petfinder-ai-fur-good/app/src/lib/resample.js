// Separable resampling with the same semantics as Pillow's ImagingResample
// (libImaging/Resample.c): scale-aware filter support, truncated window bounds,
// normalised weights, horizontal pass then vertical pass with 8-bit rounding in
// between. This is what makes the browser preprocessing match torchvision
// (which resizes PIL images) and the v2 pHash (PIL LANCZOS).

const FILTERS = {
  bilinear: { support: 1, fn: (x) => ((x = Math.abs(x)) < 1 ? 1 - x : 0) },
  lanczos: {
    support: 3,
    fn: (x) => {
      if (x < -3 || x >= 3) return 0
      if (x === 0) return 1
      const a = Math.PI * x
      const b = a / 3
      return (Math.sin(a) / a) * (Math.sin(b) / b)
    },
  },
}

function coeffs(inSize, outSize, filter) {
  const scale = inSize / outSize
  const filterscale = Math.max(scale, 1)
  const support = filter.support * filterscale
  const ss = 1 / filterscale
  const bounds = new Int32Array(outSize * 2) // xmin, count
  const ksize = Math.ceil(support) * 2 + 1
  const kk = new Float64Array(outSize * ksize)
  for (let xx = 0; xx < outSize; xx++) {
    const center = (xx + 0.5) * scale
    let xmin = Math.trunc(center - support + 0.5)
    if (xmin < 0) xmin = 0
    let xmax = Math.trunc(center + support + 0.5)
    if (xmax > inSize) xmax = inSize
    const n = xmax - xmin
    let ww = 0
    for (let x = 0; x < n; x++) {
      const w = filter.fn((x + xmin - center + 0.5) * ss)
      kk[xx * ksize + x] = w
      ww += w
    }
    if (ww !== 0) for (let x = 0; x < n; x++) kk[xx * ksize + x] /= ww
    bounds[xx * 2] = xmin
    bounds[xx * 2 + 1] = n
  }
  return { bounds, kk, ksize }
}

const clip8 = (v) => (v < 0 ? 0 : v > 255 ? 255 : Math.round(v))

/**
 * Resample one 8-bit plane (Uint8Array/Uint8ClampedArray, row-major) to outW x outH.
 * Returns a Uint8ClampedArray. filterName: 'bilinear' | 'lanczos'.
 */
export function resamplePlane(src, inW, inH, outW, outH, filterName) {
  const filter = FILTERS[filterName]
  // horizontal pass: inW x inH -> outW x inH
  let tmp = src
  let tmpW = inW
  if (outW !== inW) {
    const { bounds, kk, ksize } = coeffs(inW, outW, filter)
    tmp = new Uint8ClampedArray(outW * inH)
    for (let y = 0; y < inH; y++) {
      const row = y * inW
      for (let xx = 0; xx < outW; xx++) {
        const xmin = bounds[xx * 2]
        const n = bounds[xx * 2 + 1]
        let ss = 0
        for (let x = 0; x < n; x++) ss += src[row + xmin + x] * kk[xx * ksize + x]
        tmp[y * outW + xx] = clip8(ss)
      }
    }
    tmpW = outW
  }
  if (outH === inH) return tmp instanceof Uint8ClampedArray ? tmp : new Uint8ClampedArray(tmp)
  // vertical pass: tmpW x inH -> tmpW x outH
  const { bounds, kk, ksize } = coeffs(inH, outH, filter)
  const out = new Uint8ClampedArray(tmpW * outH)
  for (let yy = 0; yy < outH; yy++) {
    const ymin = bounds[yy * 2]
    const n = bounds[yy * 2 + 1]
    for (let x = 0; x < tmpW; x++) {
      let ss = 0
      for (let y = 0; y < n; y++) ss += tmp[(ymin + y) * tmpW + x] * kk[yy * ksize + y]
      out[yy * tmpW + x] = clip8(ss)
    }
  }
  return out
}

/** Split RGBA ImageData-like {data,width,height} into three 8-bit planes. */
export function rgbaToPlanes({ data, width, height }) {
  const n = width * height
  const r = new Uint8ClampedArray(n)
  const g = new Uint8ClampedArray(n)
  const b = new Uint8ClampedArray(n)
  for (let i = 0, j = 0; i < n; i++, j += 4) {
    r[i] = data[j]
    g[i] = data[j + 1]
    b[i] = data[j + 2]
  }
  return { r, g, b }
}

/** Pillow RGB -> L: (R*19595 + G*38470 + B*7471 + 0x8000) >> 16 */
export function rgbaToGray({ data, width, height }) {
  const n = width * height
  const out = new Uint8ClampedArray(n)
  for (let i = 0, j = 0; i < n; i++, j += 4) {
    out[i] = (data[j] * 19595 + data[j + 1] * 38470 + data[j + 2] * 7471 + 0x8000) >> 16
  }
  return out
}
