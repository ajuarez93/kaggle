// Linear heads trained in the v1 notebook on the EfficientNet-B0 embedding (1,280-d):
// StandardScaler then Ridge (photo coach, Pawpularity 0-100) or logistic regression (species).
export function linearHead(embedding, head) {
  const { mean, scale, coef, intercept } = head
  let z = intercept
  for (let i = 0; i < coef.length; i++) z += ((embedding[i] - mean[i]) / scale[i]) * coef[i]
  return z
}

export const coachScore = (embedding, head) => linearHead(embedding, head)
export const speciesPCat = (embedding, head) => 1 / (1 + Math.exp(-linearHead(embedding, head)))
