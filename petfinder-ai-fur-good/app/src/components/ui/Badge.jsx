import { ShieldCheck, ShieldAlert, ShieldX, Shield, FlaskConical, Lock, BadgeCheck } from 'lucide-react'

/** Generic chip. tone: green | amber | red | blue | neutral | outline | simulated. size: micro | md | lg. */
export function Badge({ tone = 'neutral', size = 'md', icon = null, children, className = '', ...rest }) {
  return (
    <span className={['chip', tone, size !== 'md' ? size : '', className].filter(Boolean).join(' ')} {...rest}>
      {icon}
      {children}
    </span>
  )
}

const TRUST = {
  verified: { Icon: ShieldCheck, label: 'Verified' },
  review: { Icon: ShieldAlert, label: 'Under review' },
  blocked: { Icon: ShieldX, label: 'Blocked' },
}
/** Trust status chip: verified (green) | review (amber) | blocked (red); anything else renders "Pending". */
export function TrustChip({ status, size = 'md', label }) {
  const m = TRUST[status]
  if (!m) return <Badge tone="neutral" size={size} icon={<Shield aria-hidden="true" />}>{label || 'Pending'}</Badge>
  return <Badge tone={status} size={size} icon={<m.Icon aria-hidden="true" />}>{label || m.label}</Badge>
}

/** Escrow chip (blue). */
export function HeldChip({ size = 'md', children = 'Held' }) {
  return <Badge tone="held" size={size} icon={<Lock aria-hidden="true" />} title="Held in escrow until the clinic is verified">{children}</Badge>
}

/** Simulated chip (amber outline, flask). */
export function SimulatedChip({ size = 'md', children = 'Simulated' }) {
  return <Badge tone="simulated" size={size} icon={<FlaskConical aria-hidden="true" />}>{children}</Badge>
}

/** Clinic verification chip. */
export function ClinicChip({ verified, size = 'md' }) {
  return verified
    ? <Badge tone="green" size={size} icon={<BadgeCheck aria-hidden="true" />}>Verified clinic</Badge>
    : <Badge tone="amber" size={size} icon={<ShieldAlert aria-hidden="true" />}>Not verified</Badge>
}

export default Badge
