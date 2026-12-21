import { Inbox } from 'lucide-react'

/** EmptyState: icon, one sentence, one action. */
export default function EmptyState({ icon = <Inbox size={22} aria-hidden="true" />, children, action = null }) {
  return (
    <div className="empty">
      <span className="icon">{icon}</span>
      <p>{children}</p>
      {action}
    </div>
  )
}
