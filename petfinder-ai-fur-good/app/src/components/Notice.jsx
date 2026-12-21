import { Info, AlertTriangle, OctagonAlert } from 'lucide-react'
const ICON = { info: Info, warn: AlertTriangle, bad: OctagonAlert }
export default function Notice({ kind = 'info', children, style }) {
  const Icon = ICON[kind]
  return (
    <div className={`notice ${kind}`} role={kind === 'info' ? 'note' : 'alert'} style={style}>
      <Icon size={18} aria-hidden="true" />
      <div>{children}</div>
    </div>
  )
}
