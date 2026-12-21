/** Skeleton block(s): paper-3 with a slow shimmer. Use for lists and page bodies while loading. */
export default function Skeleton({ width = '100%', height = 16, radius, style, className = '', count = 1, gap = 8 }) {
  const blocks = Array.from({ length: count }, (_, i) => (
    <span key={i} className={`skeleton ${className}`} aria-hidden="true" style={{ display: 'block', width: Array.isArray(width) ? width[i % width.length] : width, height, borderRadius: radius, ...style }} />
  ))
  if (count === 1) return blocks[0]
  return <div style={{ display: 'grid', gap }} aria-busy="true">{blocks}</div>
}

/** Skeleton shaped like an appeal card. */
export function CardSkeleton() {
  return (
    <div className="card" style={{ overflow: 'hidden' }} aria-hidden="true">
      <span className="skeleton" style={{ display: 'block', aspectRatio: '4 / 3', borderRadius: 0 }} />
      <div style={{ padding: 16, display: 'grid', gap: 10 }}>
        <Skeleton width="60%" height={22} />
        <Skeleton width="80%" height={12} />
        <Skeleton width="70%" height={12} />
        <Skeleton height={6} />
        <Skeleton width="90%" height={12} />
      </div>
    </div>
  )
}
