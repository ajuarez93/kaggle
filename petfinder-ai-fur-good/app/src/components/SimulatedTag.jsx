import { FlaskConical } from 'lucide-react'
export default function SimulatedTag({ children = 'Simulated' }) {
  return (
    <span className="tag sim">
      <FlaskConical size={12} aria-hidden="true" />
      {children}
    </span>
  )
}
