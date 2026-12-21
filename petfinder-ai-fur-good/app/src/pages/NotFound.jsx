import { SearchX } from 'lucide-react'
import Button from '../components/ui/Button.jsx'

export default function NotFound() {
  return (
    <div className="card pad gate">
      <span className="eyebrow">404</span>
      <h1 style={{ fontSize: '2rem' }}>Page not found</h1>
      <p className="muted row" style={{ gap: 8 }}><SearchX size={18} aria-hidden="true" /> <span>That appeal or page does not exist in this demo.</span></p>
      <Button to="/">Back to appeals</Button>
    </div>
  )
}
