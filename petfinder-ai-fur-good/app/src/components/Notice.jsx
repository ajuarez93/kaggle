import { Info, AlertTriangle, OctagonAlert, Lock } from 'lucide-react'
const ICON = { info: Info, warn: AlertTriangle, bad: OctagonAlert, held: Lock }
export default function Notice({ kind = 'info', children, style, className = '' }) {
  const Icon = ICON[kind] || Info
  return (
    <div className={`notice ${kind} ${className}`} role={kind === 'bad' ? 'alert' : 'note'} style={style}>
      <Icon size={18} aria-hidden="true" />
      <div>{children}</div>
    </div>
  )
}
