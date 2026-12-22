import { ShieldCheck, ShieldAlert, ShieldX, Shield, FlaskConical, Lock, BadgeCheck } from 'lucide-react'
import { useT } from '../../i18n/index.js'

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
  verified: { Icon: ShieldCheck, key: 'chip.verified' },
  review: { Icon: ShieldAlert, key: 'chip.review' },
  blocked: { Icon: ShieldX, key: 'chip.blocked' },
}
/** Trust status chip: verified (green) | review (amber) | blocked (red); anything else renders "Pending". */
export function TrustChip({ status, size = 'md', label }) {
  const { t } = useT()
  const m = TRUST[status]
  if (!m) return <Badge tone="neutral" size={size} icon={<Shield aria-hidden="true" />}>{label || t('chip.pending')}</Badge>
  return <Badge tone={status} size={size} icon={<m.Icon aria-hidden="true" />}>{label || t(m.key)}</Badge>
}

/** Escrow chip (blue). */
export function HeldChip({ size = 'md', children }) {
  const { t } = useT()
  return <Badge tone="held" size={size} icon={<Lock aria-hidden="true" />} title={t('chip.heldTitle')}>{children ?? t('chip.held')}</Badge>
}

/** Simulated chip (amber outline, flask). */
export function SimulatedChip({ size = 'md', children }) {
  const { t } = useT()
  return <Badge tone="simulated" size={size} icon={<FlaskConical aria-hidden="true" />}>{children ?? t('chip.simulated')}</Badge>
}

/** Clinic verification chip. */
export function ClinicChip({ verified, size = 'md' }) {
  const { t } = useT()
  return verified
    ? <Badge tone="green" size={size} icon={<BadgeCheck aria-hidden="true" />}>{t('chip.clinicVerified')}</Badge>
    : <Badge tone="amber" size={size} icon={<ShieldAlert aria-hidden="true" />}>{t('chip.clinicUnverified')}</Badge>
}

export default Badge
