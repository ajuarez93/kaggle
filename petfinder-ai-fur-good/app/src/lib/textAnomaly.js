// Port of `score_text_compact` in artifacts/trust_rules.py.
// Same maths as sklearn TfidfVectorizer(analyzer="char_wb", sublinear_tf=True, norm="l2")
// restricted to the exported vocabulary, followed by logistic regression.
// Numerics are kept identical to the Python scorer (see scripts/check-text-scorer.mjs).

const WS = /\s\s+/g

export function* charWbNgrams(text, lo, hi) {
  // Python str.lower() + str.split() semantics: split() splits on any Unicode whitespace
  // and drops empty strings; JS /\s+/ behaves the same for the characters that matter here.
  const t = text.toLowerCase().replace(WS, ' ')
  for (const word of t.split(/\s+/)) {
    if (!word) continue
    const w = ' ' + word + ' '
    const nW = w.length
    for (let n = lo; n <= hi; n++) {
      let off = 0
      yield w.slice(off, off + n)
      while (off + n < nW) {
        off += 1
        yield w.slice(off, off + n)
      }
      if (off === 0) break
    }
  }
}

export function scoreTextCompact(text, compact) {
  const [lo, hi] = compact.ngram_range
  const vocab = compact.vocab // ngram -> [idf, coef]
  const tf = new Map()
  for (const g of charWbNgrams(text, lo, hi)) {
    if (Object.prototype.hasOwnProperty.call(vocab, g)) tf.set(g, (tf.get(g) || 0) + 1)
  }
  let z = compact.intercept
  if (tf.size) {
    const vals = new Map()
    let sq = 0
    for (const [g, c] of tf) {
      const v = (1 + Math.log(c)) * vocab[g][0]
      vals.set(g, v)
      sq += v * v
    }
    const norm = Math.sqrt(sq)
    let dot = 0
    for (const [g, v] of vals) dot += (v / norm) * vocab[g][1]
    z += dot
  }
  return 1 / (1 + Math.exp(-z))
}

// Top contributing n-grams, for the plain-English explanation ("why" list).
export function topTextContributions(text, compact, k = 5) {
  const [lo, hi] = compact.ngram_range
  const vocab = compact.vocab
  const tf = new Map()
  for (const g of charWbNgrams(text, lo, hi)) {
    if (Object.prototype.hasOwnProperty.call(vocab, g)) tf.set(g, (tf.get(g) || 0) + 1)
  }
  if (!tf.size) return []
  const vals = [...tf].map(([g, c]) => [g, (1 + Math.log(c)) * vocab[g][0]])
  const norm = Math.sqrt(vals.reduce((s, [, v]) => s + v * v, 0))
  return vals
    .map(([g, v]) => ({ ngram: g, contribution: (v / norm) * vocab[g][1] }))
    .sort((a, b) => b.contribution - a.contribution)
    .slice(0, k)
}
