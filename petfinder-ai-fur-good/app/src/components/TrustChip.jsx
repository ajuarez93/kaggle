import { ShieldCheck, ShieldAlert, ShieldX, Shield } from 'lucide-react'

const META = {
  verified: { Icon: ShieldCheck, label: 'Verified' },
  review: { Icon: ShieldAlert, label: 'Under review' },
  blocked: { Icon: ShieldX, label: 'Blocked' },
}
export default function TrustChip({ status, size = 14 }) {
  const m = META[status]
  if (!m) return <span className="chip neutral"><Shield size={size} aria-hidden="true" />Pending</span>
  return (
    <span className={`chip ${status}`}>
      <m.Icon size={size} aria-hidden="true" />
      {m.label}
    </span>
  )
}
